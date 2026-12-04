"""The files a conversation holds: which they are, and saving them.

docs/specs/chatgpt-images.md items 3 and 4. A file is described by a plain
dict (_ref) while the conversation graph is read; deliver() saves each one
through the app's own services and puts the entry a read prints in its place.
"""
import base64
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time
from urllib.parse import unquote

import cdp
import prompt_form

IMAGE_PART = "image_asset_pointer"
_POINTERS = ("sediment://", "file-service://")


def _ref(**fields):
    return {"id": None, "message_id": None, "sandbox_path": None, "url": None,
            "name": None, "mime_type": None, "size": None, **fields}


def _key(ref):
    """What makes two mentions one file: a file id wherever it stands; a
    sandbox link only with the same path in the same answer message."""
    if ref["id"]:
        return ("id", ref["id"])
    if ref["sandbox_path"] is not None:
        return ("sandbox", ref["message_id"], ref["sandbox_path"])
    return ("url", ref["url"])


def pointer_id(pointer):
    """The file id of an asset pointer, or None when it is not one."""
    if not isinstance(pointer, str):
        return None
    for scheme in _POINTERS:
        if pointer.startswith(scheme):
            found = pointer[len(scheme):].split("?", 1)[0]
            return found or None
    return None


def _string(value):
    return value if isinstance(value, str) and value else None


def _size(value):
    return value if type(value) is int and value >= 0 else None


def _metadata(msg):
    meta = msg.get("metadata")
    return meta if isinstance(meta, dict) else {}


def _image_parts(msg):
    parts = msg["content"].get("parts")
    return [p for p in parts if isinstance(p, dict)
            and p.get("content_type") == IMAGE_PART] \
        if isinstance(parts, list) else []


def _part_ref(part):
    pointer = _string(part.get("asset_pointer"))
    return _ref(id=pointer_id(pointer), url=pointer,
                mime_type=_string(part.get("mime_type")),
                size=_size(part.get("size_bytes")))


def merge(refs):
    """One ref per file, in order of first mention, each field the first one
    any mention states."""
    found = {}
    for ref in refs:
        kept = found.setdefault(_key(ref), dict(ref))
        for field, value in ref.items():
            if kept[field] is None:
                kept[field] = value
    return list(found.values())


def prompt_files(msg):
    """The files of a prompt: its metadata.attachments, and any image part
    they do not name."""
    refs = []
    attachments = _metadata(msg).get("attachments")
    for item in attachments if isinstance(attachments, list) else []:
        if isinstance(item, dict) and _string(item.get("id")):
            refs.append(_ref(id=item["id"], name=_string(item.get("name")),
                             mime_type=_string(item.get("mime_type")),
                             size=_size(item.get("size"))))
    refs += [_part_ref(part) for part in _image_parts(msg)
             if _string(part.get("asset_pointer"))]
    return merge(refs)


def generated_images(msg):
    """The images a tool message generated: image parts whose
    metadata.generation is not null."""
    if msg["author"]["role"] != "tool":
        return []
    return [_part_ref(part) for part in _image_parts(msg)
            if isinstance(part.get("metadata"), dict)
            and part["metadata"].get("generation") is not None
            and _string(part.get("asset_pointer"))]


def python_files(msg):
    """The images and sounds a Python tool message displayed."""
    if msg["author"]["role"] != "tool" or msg["author"].get("name") != "python":
        return []
    result = _metadata(msg).get("aggregate_result")
    entries = result.get("messages") if isinstance(result, dict) else None
    refs = []
    for entry in entries if isinstance(entries, list) else []:
        for field in ("image_url", "audio_url"):
            url = _string(entry.get(field)) if isinstance(entry, dict) else None
            if url:
                refs.append(_ref(id=pointer_id(url), url=url))
    return refs


def sandbox_paths(text):
    """The paths of the Markdown links to `sandbox:` in `text`, decoded as
    the app decodes them; code blocks and code spans hold no link."""
    paths = []
    for line, fenced, _nested in prompt_form.lines_of(text):
        if fenced:
            continue
        line = re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", "", line)
        for match in re.finditer(r"\]\([ \t]*(<?)(?=sandbox:)", line):
            start = match.end()
            if match.group(1):
                end = line.find(">", start)
                if end < 0:
                    continue
                target = line[start:end]
            else:
                depth, end = 0, start
                while end < len(line):
                    if line[end] == "(":
                        depth += 1
                    elif line[end] == ")":
                        if not depth:
                            break
                        depth -= 1
                    end += 1
                if end >= len(line):
                    continue
                target = re.sub(r"""[ \t]+(?:"[^"]*"|'[^']*')[ \t]*$""", "",
                                line[start:end]).strip()
            path = target[len("sandbox:"):]
            try:
                path = unquote(path, errors="strict")
            except UnicodeDecodeError:
                pass
            if path:
                paths.append(path)
    return paths


def answer_files(msg, text):
    """The sandbox links of an answer message."""
    return [_ref(message_id=msg["id"], sandbox_path=path,
                 name=path.rsplit("/", 1)[-1] or None)
            for path in sandbox_paths(text)]


# Saving. The files stand under one root, one directory per conversation and
# in it one per file; each file's directory holds a record of the name it is
# saved under. Record, partial and lock names begin with a dot, which no saved
# name does.
RECORD = ".saved"
PARTIAL = ".partial-"
STATE_TEMP = ".state-"
LOCK = ".lock"
NAME_MAX = 255
CHUNK = 4 * 1024 * 1024      # bytes of a file per DevTools message
LOCK_EVERY_S = 0.5
RETRY_EVERY_S = 2            # the service's "retry" answer
RETRIES = 5
OVER = "the read's time was over"


class NotSaved(Exception):
    """Why one file is not saved."""


def _component(value):
    """A directory name for `value`: itself when it is a plain id."""
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", value or ""):
        return value
    return "x-" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()


def _file_component(ref):
    if ref["id"]:
        return _component(ref["id"])
    key = "\0".join(str(part) for part in _key(ref))
    return "x-" + hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()


def _private_directory(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)


def saved_state(directory):
    """(name, size) when the file the directory's record names is there,
    else None."""
    try:
        with open(os.path.join(directory, RECORD), encoding="utf-8") as handle:
            record = json.load(handle)
        name, size = record["name"], record["size"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if (not isinstance(name, str) or not name or name.startswith(".")
            or "/" in name or "\0" in name
            or not os.path.isfile(os.path.join(directory, name))):
        return None
    return name, size


def clean_name(stated):
    """The last part of `stated`, without what a file name cannot hold and
    without dots at its start; "" when nothing is left."""
    name = stated.rsplit("/", 1)[-1].replace("\0", "")
    return name.encode("utf-8", "ignore").decode("utf-8").lstrip(".")


def ending_for(head):
    """The ending `head`, a file's first bytes, shows, or ""."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ".wav"
    return ""


def saved_name(stated, conversation_name, fallback, head):
    """The name a file is saved under; `stated` is the service's."""
    name = clean_name(stated or conversation_name or "") or clean_name(fallback)
    stem, ending = os.path.splitext(name)
    if not ending:
        stem, ending = name, ending_for(head)
    # A name too long for the file system keeps its ending.
    ending = ending.encode()[:NAME_MAX // 2].decode("utf-8", "ignore")
    stem = stem.encode()[:NAME_MAX - len(ending.encode())].decode("utf-8", "ignore")
    return stem + ending


LINK_JS = r"""(async () => {
  const ARGS = %s;
  let stated = {};
  const say = o => JSON.stringify(Object.assign({download: true}, stated, o));
  try {
    const pairs = await (APP_EXPORTS)(ARGS.urls);
    const Request = pairs.find(([key, value]) =>
      key === 'Request' && typeof value?.safeGet === 'function')?.[1];
    const services = new Set();
    for (const [, value] of pairs) {
      try {
        if (value && typeof value === 'object' && typeof value.httpFetch?.fetch === 'function'
            && typeof value.httpFetch?.cancel === 'function') services.add(value);
      } catch {}
    }
    if (!Request || services.size !== 1)
      return say({error: 'the app exports no request and download service'});
    const [service] = services;
    const body = await Request.safeGet(ARGS.route, {parameters: ARGS.parameters});
    if (typeof body?.file_name === 'string' && body.file_name) stated.name = body.file_name;
    if (Number.isInteger(body?.file_size_bytes) && body.file_size_bytes >= 0)
      stated.size = body.file_size_bytes;
    if (typeof body?.metadata?.file_id === 'string') stated.file_id = body.metadata.file_id;
    if (body?.status === 'retry') return say({retry: true});
    if (body?.status !== 'success' || typeof body.download_url !== 'string') {
      const code = typeof body?.error_code === 'string' && /^[A-Za-z0-9_.-]{1,64}$/.test(body.error_code)
        ? ' (' + body.error_code + ')' : '';
      return say({error: 'the service gave no download address' + code});
    }
    const id = crypto.randomUUID();
    const result = await service.httpFetch.fetch(id,
      {url: body.download_url, method: 'GET', headers: {}, retry: 'never'});
    const response = result?.response;
    if (!response || response.status !== 200 || !response.body) {
      try { service.httpFetch.cancel(id); } catch {}
      const status = response?.status ?? result?.responseStatus ?? result?.status;
      return say({error: 'the download failed'
        + (Number.isInteger(status) ? ' (HTTP ' + status + ')' : '')});
    }
    (globalThis.__chatgptAppDownloads ??= {})[ARGS.token] =
      {reader: response.body.getReader(), id, result, service};
    return say({ready: true});
  } catch (e) {
    const code = e && (e.responseStatus === undefined ? e.status : e.responseStatus);
    const name = e && typeof e.name === 'string' && /^[A-Za-z]{1,64}$/.test(e.name)
      ? e.name : 'Error';
    return say({error: 'the app request failed: ' + name
      + (Number.isInteger(code) ? ' (HTTP ' + code + ')' : '')});
  }
})()"""

CHUNK_JS = r"""(async () => {
  const ARGS = %s;
  const out = o => JSON.stringify(Object.assign({download: true}, o));
  const held = globalThis.__chatgptAppDownloads?.[ARGS.token];
  if (!held) return out({error: 'the page lost the download'});
  try {
    const parts = [];
    let size = 0, done = false;
    while (size < ARGS.limit) {
      const read = await held.reader.read();
      if (read.done) { done = true; break; }
      const part = ArrayBuffer.isView(read.value)
        ? new Uint8Array(read.value.buffer, read.value.byteOffset, read.value.byteLength)
        : new Uint8Array(read.value);
      parts.push(part);
      size += part.length;
    }
    const all = new Uint8Array(size);
    let at = 0;
    for (const part of parts) { all.set(part, at); at += part.length; }
    let binary = '';
    for (let i = 0; i < size; i += 0x8000)
      binary += String.fromCharCode.apply(null, all.subarray(i, i + 0x8000));
    return out({data: btoa(binary), done});
  } catch (e) {
    return out({error: 'the download broke off'});
  }
})()"""

DROP_JS = r"""(() => {
  const held = globalThis.__chatgptAppDownloads?.[%s];
  if (!held) return null;
  delete globalThis.__chatgptAppDownloads[%s];
  try { held.service.httpFetch.cancel(held.id); } catch {}
  try { held.result[Symbol.dispose]?.(); } catch {}
  return null;
})()"""


def _answer(ws, expression):
    raw = ws.evaluate(expression)
    try:
        got = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        got = None
    if not isinstance(got, dict) or got.get("download") is not True:
        raise NotSaved("the page gave no answer to the download")
    return got


def _route(conv, ref):
    if ref["sandbox_path"] is not None and not ref["id"]:
        return ("/conversation/{conversation_id}/interpreter/download",
                {"path": {"conversation_id": conv},
                 "query": {"message_id": ref["message_id"],
                           "sandbox_path": ref["sandbox_path"]}})
    if ref["id"]:
        # The app writes `#` in a file id as `*` in this route.
        return ("/files/download/{file_id}",
                {"path": {"file_id": ref["id"].replace("#", "*")}})
    raise NotSaved("the conversation gives no file id or sandbox path for it")


def download(ws, conv, ref, directory, deadline, urls, exports_js, stated):
    """Save `ref` in `directory`; (name, size). NotSaved says why not.
    `stated` is filled with the name and size the service states."""
    route, parameters = _route(conv, ref)
    token = secrets.token_hex(8)
    args = {"urls": urls, "route": route, "parameters": parameters, "token": token}
    expression = LINK_JS.replace("APP_EXPORTS", exports_js) % json.dumps(args)
    partial = os.path.join(directory, PARTIAL + token)
    try:
        for attempt in range(RETRIES):
            got = _answer(ws, expression)
            stated.update({k: got[k] for k in ("name", "size", "file_id") if k in got})
            if not got.get("retry"):
                break
            if time.monotonic() + RETRY_EVERY_S >= deadline:
                raise NotSaved(OVER)
            time.sleep(RETRY_EVERY_S)
        if not got.get("ready"):
            raise NotSaved(got.get("error") or "the service was not ready to give it")
        size, head = 0, b""
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            while True:
                if time.monotonic() >= deadline:
                    raise NotSaved(OVER)
                got = _answer(ws, CHUNK_JS % json.dumps(
                    {"token": token, "limit": CHUNK}))
                if "data" not in got:
                    raise NotSaved(got.get("error") or "the download broke off")
                data = base64.b64decode(got["data"])
                head = (head + data[:16])[:16]
                handle.write(data)
                size += len(data)
                if got.get("done"):
                    break
            handle.flush()
            os.fsync(handle.fileno())
        if "size" in stated and stated["size"] != size:
            raise NotSaved(f"{size} bytes arrived where the service states "
                           f"{stated['size']}")
        name = saved_name(stated.get("name"), ref["name"],
                          ref["id"] or stated.get("file_id") or "file", head)
        target = os.path.join(directory, name)
        if os.path.lexists(target):
            # Absent by its record, so this is no file of ours to replace.
            raise NotSaved("something of its name is already in its directory")
        _write_record(directory, {"name": name, "size": size})
        os.rename(partial, target)
        _sync(directory)
        return name, size
    finally:
        with contextlib.suppress(OSError):
            os.unlink(partial)
        if not getattr(ws, "timed_out", False):
            with contextlib.suppress(OSError, ValueError):
                ws.evaluate(DROP_JS % (json.dumps(token), json.dumps(token)))


def _sync(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_record(directory, value):
    fd, temporary = tempfile.mkstemp(prefix=STATE_TEMP, dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(value, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, os.path.join(directory, RECORD))
        _sync(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _remove_partials(directory):
    """What a killed read left in the conversation's file directories."""
    for name in os.listdir(directory):
        inner = os.path.join(directory, name)
        if os.path.isdir(inner) and not os.path.islink(inner):
            for left in os.listdir(inner):
                if left.startswith((PARTIAL, STATE_TEMP)):
                    with contextlib.suppress(OSError):
                        os.unlink(os.path.join(inner, left))


@contextlib.contextmanager
def _conversation_lock(directory, deadline):
    """Hold the conversation's lock; yields False when `deadline` passes
    first. flock releases it however the process ends."""
    path = os.path.join(directory, LOCK)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    held = False
                    break
                time.sleep(LOCK_EVERY_S)
        yield held
    finally:
        os.close(fd)


def deliver(ws, conv, turns, root, deadline, urls, exports_js):
    """Save every file of `turns` by `deadline` (monotonic) and put each
    one's entry in its place: name, mime_type, size and path or error.

    A file that cannot be saved does not fail the read; stderr names it.
    `urls` is a call that returns the app's script list.
    """
    lists = [turn[side] for turn in turns
             for side in ("user_files", "assistant_files")]
    refs = {_key(ref): ref for ref in merge([r for files in lists for r in files])}
    conversation = os.path.join(root, _component(conv))
    directories = {key: os.path.join(conversation, _file_component(ref))
                   for key, ref in refs.items()}
    saved, errors, stated = {}, {}, {key: {} for key in refs}

    def look():
        for key, directory in directories.items():
            state = saved_state(directory)
            if state:
                saved[key] = state

    def absent():
        return [key for key in refs if key not in saved]

    look()
    if absent():
        try:
            for path in (root, conversation):
                _private_directory(path)
            with _conversation_lock(conversation, deadline) as held:
                if held:
                    _remove_partials(conversation)
                saved.clear()
                look()
                for key in absent() if held else []:
                    try:
                        if time.monotonic() >= deadline or getattr(ws, "timed_out", False):
                            raise NotSaved(OVER)
                        _private_directory(directories[key])
                        with cdp.bounded(deadline):
                            saved[key] = download(
                                ws, conv, refs[key], directories[key], deadline,
                                urls(), exports_js, stated[key])
                    except NotSaved as exc:
                        errors[key] = str(exc)
                    except TimeoutError:
                        errors[key] = OVER
                    except (OSError, ValueError) as exc:
                        errors[key] = str(exc)[:200] or type(exc).__name__
                for key in absent() if not held else []:
                    errors[key] = ("another read held the conversation's files "
                                   "until " + OVER)
        except OSError as exc:
            for key in absent():
                errors.setdefault(key, str(exc)[:200])
    entries = {}
    for key, ref in refs.items():
        if key in saved:
            name, size = saved[key]
            entries[key] = {"name": name, "mime_type": ref["mime_type"],
                            "size": size,
                            "path": os.path.join(directories[key], name)}
            continue
        known = stated[key]
        entries[key] = {"name": known.get("name") or ref["name"],
                        "mime_type": ref["mime_type"],
                        "size": known.get("size", ref["size"]),
                        "error": errors.get(key, "it was not saved")}
        print(f"chatgpt-app: file not saved ({entries[key]['name'] or ref['id'] or 'unnamed'}): "
              f"{entries[key]['error']}", file=sys.stderr)
    for turn in turns:
        for side in ("user_files", "assistant_files"):
            turn[side] = [dict(entries[_key(ref)]) for ref in turn[side]]
