import ctypes
import ctypes.util
import os
import subprocess

UTF8 = 0x08000100
NUMBER_SINT64 = 4
KEYS = ("AXRole", "AXIdentifier", "AXDescription", "AXTitle", "AXValue", "AXSelected",
        "AXEnabled")
MESSAGING_TIMEOUT_S = 5.0

_AS = ctypes.CDLL(ctypes.util.find_library("ApplicationServices"))
_CF = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
_P = ctypes.c_void_p

_CF.CFStringCreateWithBytes.restype = _P
_CF.CFStringCreateWithBytes.argtypes = [_P, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32,
                                        ctypes.c_bool]
_CF.CFStringGetLength.restype = ctypes.c_long
_CF.CFStringGetLength.argtypes = [_P]
_CF.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
_CF.CFStringGetMaximumSizeForEncoding.argtypes = [ctypes.c_long, ctypes.c_uint32]
_CF.CFStringGetCString.restype = ctypes.c_bool
_CF.CFStringGetCString.argtypes = [_P, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
_CF.CFGetTypeID.restype = ctypes.c_ulong
_CF.CFGetTypeID.argtypes = [_P]
_CF.CFRelease.argtypes = [_P]
_CF.CFRetain.restype = _P
_CF.CFRetain.argtypes = [_P]
_CF.CFArrayGetCount.restype = ctypes.c_long
_CF.CFArrayGetCount.argtypes = [_P]
_CF.CFArrayGetValueAtIndex.restype = _P
_CF.CFArrayGetValueAtIndex.argtypes = [_P, ctypes.c_long]
_CF.CFBooleanGetValue.restype = ctypes.c_bool
_CF.CFBooleanGetValue.argtypes = [_P]
_CF.CFNumberGetValue.restype = ctypes.c_bool
_CF.CFNumberGetValue.argtypes = [_P, ctypes.c_int, _P]
for _name in ("CFStringGetTypeID", "CFArrayGetTypeID", "CFBooleanGetTypeID",
              "CFNumberGetTypeID"):
    getattr(_CF, _name).restype = ctypes.c_ulong
_AS.AXUIElementGetTypeID.restype = ctypes.c_ulong
_AS.AXIsProcessTrusted.restype = ctypes.c_bool
_AS.AXUIElementCreateApplication.restype = _P
_AS.AXUIElementCreateApplication.argtypes = [ctypes.c_int]
_AS.AXUIElementCopyAttributeValue.restype = ctypes.c_int
_AS.AXUIElementCopyAttributeValue.argtypes = [_P, _P, ctypes.POINTER(_P)]
_AS.AXUIElementSetAttributeValue.restype = ctypes.c_int
_AS.AXUIElementSetAttributeValue.argtypes = [_P, _P, _P]
_AS.AXUIElementPerformAction.restype = ctypes.c_int
_AS.AXUIElementPerformAction.argtypes = [_P, _P]
_AS.AXUIElementSetMessagingTimeout.restype = ctypes.c_int
_AS.AXUIElementSetMessagingTimeout.argtypes = [_P, ctypes.c_float]

K_AX_SUCCESS = 0


def trusted():
    return bool(_AS.AXIsProcessTrusted())


def _string(text):
    data = text.encode("utf-8")
    return _CF.CFStringCreateWithBytes(None, data, len(data), UTF8, False)


def _text(ref):
    size = _CF.CFStringGetMaximumSizeForEncoding(_CF.CFStringGetLength(ref), UTF8) + 1
    buffer = ctypes.create_string_buffer(size)
    if not _CF.CFStringGetCString(ref, buffer, size, UTF8):
        return None
    return buffer.value.decode("utf-8")


def _python(ref):
    kind = _CF.CFGetTypeID(ref)
    if kind == _CF.CFStringGetTypeID():
        return _text(ref)
    if kind == _CF.CFBooleanGetTypeID():
        return bool(_CF.CFBooleanGetValue(ref))
    if kind == _CF.CFNumberGetTypeID():
        number = ctypes.c_int64()
        _CF.CFNumberGetValue(ref, NUMBER_SINT64, ctypes.byref(number))
        return number.value
    return None


class Element:

    def __init__(self, ref):
        self.ref = ref
        if ref:
            self._keep = _Release(ref)

    def attribute(self, name):
        key = _string(name)
        out = _P()
        try:
            error = _AS.AXUIElementCopyAttributeValue(self.ref, key, ctypes.byref(out))
        finally:
            _CF.CFRelease(key)
        if error != K_AX_SUCCESS or not out.value:
            return error, None
        ref = out.value
        kind = _CF.CFGetTypeID(ref)
        if kind == _AS.AXUIElementGetTypeID():
            return error, Element(ref)
        if kind == _CF.CFArrayGetTypeID():
            items = []
            for at in range(_CF.CFArrayGetCount(ref)):
                item = _CF.CFArrayGetValueAtIndex(ref, at)
                if item and _CF.CFGetTypeID(item) == _AS.AXUIElementGetTypeID():
                    items.append(Element(_CF.CFRetain(item)))
            _CF.CFRelease(ref)
            return error, items
        value = _python(ref)
        _CF.CFRelease(ref)
        return error, value

    def get(self, name):
        return self.attribute(name)[1]

    def set_value(self, text):
        key, value = _string("AXValue"), _string(text)
        try:
            return _AS.AXUIElementSetAttributeValue(self.ref, key, value)
        finally:
            _CF.CFRelease(key)
            _CF.CFRelease(value)

    def press(self, action="AXPress"):
        name = _string(action)
        try:
            return _AS.AXUIElementPerformAction(self.ref, name)
        finally:
            _CF.CFRelease(name)

    def children(self):
        return self.get("AXChildren") or []

    def node(self):
        record = {key[2:].lower(): self.get(key) for key in KEYS}
        record["children"] = []
        return record


class _Release:
    def __init__(self, ref):
        self.ref = ref

    def __del__(self):
        try:
            _CF.CFRelease(self.ref)
        except Exception:
            pass


def application(pid):
    ref = _AS.AXUIElementCreateApplication(pid)
    _AS.AXUIElementSetMessagingTimeout(ref, MESSAGING_TIMEOUT_S)
    return Element(ref)


def windows(app):
    return app.get("AXWindows") or []


def tree(element, depth=60, budget=None, keep=False, skip=("AXOutline",)):
    budget = [200000] if budget is None else budget
    budget[0] -= 1
    record = element.node()
    if keep:
        record["element"] = element
    if depth > 0 and budget[0] > 0 and record["role"] not in skip:
        record["children"] = [tree(child, depth - 1, budget, keep, skip)
                              for child in element.children()]
    return record


GEMINI_EXECUTABLE = "/Applications/Gemini.app/Contents/MacOS/Gemini"


def gemini_pid():
    done = subprocess.run(["/bin/ps", "-axo", "pid=,comm="], capture_output=True, text=True,
                          timeout=10)
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if command.strip() == GEMINI_EXECUTABLE and pid.isdigit():
            return int(pid)
    return None


_QUARANTINE = None


def responsible_process():
    global _QUARANTINE
    pid = os.getpid()
    try:
        if _QUARANTINE is None:
            _QUARANTINE = ctypes.CDLL("/usr/lib/system/libquarantine.dylib")
            _QUARANTINE.responsibility_get_pid_responsible_for_pid.argtypes = [ctypes.c_int]
            _QUARANTINE.responsibility_get_pid_responsible_for_pid.restype = ctypes.c_int
        owner = _QUARANTINE.responsibility_get_pid_responsible_for_pid(pid)
    except (OSError, AttributeError):
        owner = pid
    if owner <= 0:
        owner = pid
    return owner, _path_of(owner)


def _path_of(pid):
    buffer = ctypes.create_string_buffer(4096)
    libc = ctypes.CDLL(None)
    if libc.proc_pidpath(pid, buffer, len(buffer)) > 0:
        return buffer.value.decode("utf-8", "replace")
    return "an unreadable process"


CHAIN_LIMIT = 8


def process_chain():
    pid = os.getpid()
    names = []
    for _ in range(CHAIN_LIMIT):
        if pid <= 1:
            break
        done = subprocess.run(["/bin/ps", "-o", "ppid=,comm=", "-p", str(pid)],
                              capture_output=True, text=True, timeout=10)
        fields = done.stdout.strip().split(None, 1)
        if len(fields) != 2:
            break
        names.append(f"{os.path.basename(fields[1])} ({pid})")
        pid = int(fields[0])
    return " <- ".join(names) or "an unreadable chain"
