from __future__ import annotations

import ctypes
import errno
import functools
import os
import stat
import struct
from pathlib import PurePath

PIDTBSDINFO, PIDTASKINFO = 3, 4
FDVNODEPATHINFO = 2
NO_TERMINAL = 0xFFFFFFFF
CTL_KERN, KERN_PROCARGS2, KERN_ARGMAX = 1, 49, 8
SZOMB = 5
RUSAGE_INFO_V2 = 2
FIRST_LISTING = 4096


class BSDInfo(ctypes.Structure):
    _fields_ = [('flags', ctypes.c_uint32), ('status', ctypes.c_uint32), ('xstatus', ctypes.c_uint32),
                ('pid', ctypes.c_uint32), ('ppid', ctypes.c_uint32), ('ids', ctypes.c_uint32 * 7),
                ('comm', ctypes.c_char * 16), ('name', ctypes.c_char * 32), ('nfiles', ctypes.c_uint32),
                ('pgid', ctypes.c_uint32), ('pjobc', ctypes.c_uint32), ('tdev', ctypes.c_uint32),
                ('tpgid', ctypes.c_uint32), ('nice', ctypes.c_int32), ('seconds', ctypes.c_uint64),
                ('microseconds', ctypes.c_uint64)]


class TaskInfo(ctypes.Structure):
    _fields_ = [('virtual', ctypes.c_uint64), ('resident', ctypes.c_uint64), ('user', ctypes.c_uint64),
                ('system', ctypes.c_uint64), ('threads_user', ctypes.c_uint64),
                ('threads_system', ctypes.c_uint64), ('rest', ctypes.c_int32 * 12)]


class RusageInfo(ctypes.Structure):
    _fields_ = [('uuid', ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        'user_time', 'system_time', 'pkg_idle_wkups', 'interrupt_wkups', 'pageins', 'wired_size',
        'resident_size', 'phys_footprint', 'proc_start_abstime', 'proc_exit_abstime', 'child_user_time',
        'child_system_time', 'child_pkg_idle_wkups', 'child_interrupt_wkups', 'child_pageins',
        'child_elapsed_abstime', 'diskio_bytesread', 'diskio_byteswritten')]


class Timebase(ctypes.Structure):
    _fields_ = [('numer', ctypes.c_uint32), ('denom', ctypes.c_uint32)]


@functools.lru_cache(maxsize=1)
def library():
    found = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
    found.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
    found.proc_pidinfo.restype = ctypes.c_int
    found.proc_pidfdinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    found.proc_pidfdinfo.restype = ctypes.c_int
    found.proc_listallpids.argtypes = [ctypes.c_void_p, ctypes.c_int]
    found.proc_listallpids.restype = ctypes.c_int
    found.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    found.proc_pid_rusage.restype = ctypes.c_int
    return found


@functools.lru_cache(maxsize=1)
def system_library():
    return ctypes.CDLL('/usr/lib/libSystem.B.dylib', use_errno=True)


@functools.lru_cache(maxsize=1)
def timebase():
    found = Timebase()
    system_library().mach_timebase_info(ctypes.byref(found))
    return found.numer, found.denom


def pid_info(pid, flavor, structure):
    found = structure()
    size = ctypes.sizeof(found)
    if library().proc_pidinfo(pid, flavor, 0, ctypes.byref(found), size) != size:
        return None
    return found


def bsd_info(pid):
    found = pid_info(pid, PIDTBSDINFO, BSDInfo)
    if found is None:
        return None
    return dict(start=f'{found.seconds}.{found.microseconds:06d}',
                terminal=None if found.tdev == NO_TERMINAL else found.tdev)


def process_ids():
    capacity = FIRST_LISTING
    while True:
        buffer = (ctypes.c_int * capacity)()
        count = library().proc_listallpids(buffer, ctypes.sizeof(buffer))
        if count <= 0:
            code = ctypes.get_errno()
            raise OSError(code, f'proc_listallpids failed: {os.strerror(code) if code else "returned " + str(count)}')
        if count < capacity:
            return list(buffer[:count])
        capacity *= 2


def read_bsd_info(pid):
    found = BSDInfo()
    size = ctypes.sizeof(found)
    ctypes.set_errno(0)
    if library().proc_pidinfo(pid, PIDTBSDINFO, 1, ctypes.byref(found), size) != size:
        return None, ctypes.get_errno() or errno.EPERM
    return found, None


def text_of(raw):
    return raw.decode('utf-8', 'replace')


def process_table():
    table = {}
    for pid in process_ids():
        info, code = read_bsd_info(pid)
        if info is None:
            if code != errno.ESRCH:
                table[pid] = dict(pid=pid, parent=None, start=None, name=None)
            continue
        if info.status == SZOMB:
            continue
        words = arguments(pid)
        name = PurePath(words[0]).name if words and words[0] else f'({text_of(info.comm)})'
        table[pid] = dict(pid=pid, parent=info.ppid, start=f'{info.seconds}.{info.microseconds:06d}', name=name)
    return table


def command_table():
    table = {}
    for pid in process_ids():
        info, _ = read_bsd_info(pid)
        if info is None:
            continue
        name = text_of(info.name).strip() or text_of(info.comm)
        table[pid] = (info.ppid, info.pgid, info.status == SZOMB, name[:16].strip())
    return table


def processor_time(pid):
    found = pid_info(pid, PIDTASKINFO, TaskInfo)
    if found is None:
        return None
    numer, denom = timebase()
    return (found.user + found.system) * numer // denom


def processor_time_with_children(pid):
    found = RusageInfo()
    if library().proc_pid_rusage(pid, RUSAGE_INFO_V2, ctypes.byref(found)):
        return None
    numer, denom = timebase()
    used = found.user_time + found.system_time + found.child_user_time + found.child_system_time
    return used * numer // denom


def arguments(pid):
    system = system_library()
    maximum, size = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
    name = (ctypes.c_int * 2)(CTL_KERN, KERN_ARGMAX)
    if system.sysctl(name, 2, ctypes.byref(maximum), ctypes.byref(size), None, 0):
        return None
    buffer = ctypes.create_string_buffer(maximum.value)
    size = ctypes.c_size_t(maximum.value)
    name = (ctypes.c_int * 3)(CTL_KERN, KERN_PROCARGS2, pid)
    if system.sysctl(name, 3, buffer, ctypes.byref(size), None, 0) or size.value < 4:
        return None
    data = buffer.raw[:size.value]
    count = struct.unpack_from('i', data)[0]
    end = data.find(b'\0', 4)
    if end < 0:
        return None
    while end < len(data) and data[end] == 0:
        end += 1
    words = data[end:].split(b'\0')
    if len(words) <= count:
        return None
    return [word.decode('utf-8', 'surrogateescape') for word in words[:count]]


def file_of(pid, descriptor):
    buffer = ctypes.create_string_buffer(1200)
    if library().proc_pidfdinfo(pid, descriptor, FDVNODEPATHINFO, buffer, len(buffer)) != len(buffer):
        return None
    mode = struct.unpack_from('H', buffer.raw, 28)[0]
    path = buffer.raw[176:].split(b'\0', 1)[0]
    return os.fsdecode(path), mode


def standard_output(pid):
    found = file_of(pid, 1)
    return found[0] if found and stat.S_ISREG(found[1]) else None
