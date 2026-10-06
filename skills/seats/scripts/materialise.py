#!/usr/bin/env python3
"""Cut a copy from an object id (d-ah-20261006-110728).

Two profiles, both the runner's own and neither a git porcelain:

`tree-v1`: the revision resolved to a tree id, enumerated with `git ls-tree
-r -z`, each blob written from `git cat-file --batch` as the regular file,
executable file or symlink its mode says, every mtime set by the named policy,
no `.git`, no submodule contents (a gitlink stays a gitlink: an empty directory
in the copy and a row in the manifest), nothing ignored, untracked or generated.
`git archive` is not used: export-ignore drops tracked paths, export-subst
rewrites bytes and the archive carries the commit time as mtime.

`git-v1`: a fresh repository from an empty template into which the runner
imports exactly the object closure it means to expose, detached HEAD, no
remote, no tag or extra ref, `core.hooksPath` pinned to an empty runner-owned
directory. Without `--ancestry` the closure is the commit and its tree, and the
repository is marked shallow at that commit; with it, every ancestor.

A committed symlink whose target leaves the copy is recorded with
`escapes: true`, and the cut refuses unless the caller says the boundary has
been checked (`allow_escaping_symlinks`), because the OS boundary is what
makes such a link harmless and the materialiser cannot see the boundary.

Every cut returns a manifest: profile, commit, tree, file count, symlinks,
gitlinks, mtime policy, destination. The tree id is the copy's identity; no
tarball is hashed.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PROFILES = ("tree-v1", "git-v1")
MTIME_POLICY = "mtime-fixed-v1"   # every file and link set to one fixed instant
MTIME_FIXED = 946684800           # 2000-01-01T00:00:00Z

MODE_FILE = "100644"
MODE_EXEC = "100755"
MODE_LINK = "120000"
MODE_GITLINK = "160000"


class MaterialiseError(RuntimeError):
    pass


def _git(repo, *args, input_bytes=None, check=True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", "-C", str(repo), *args], input=input_bytes,
                          capture_output=True, check=False)
    if check and proc.returncode != 0:
        raise MaterialiseError(
            f"git {' '.join(args[:2])} failed in {repo}: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc


def resolve(repo, rev: str) -> dict:
    """{"commit": id, "tree": id} for rev, or MaterialiseError."""
    commit = _git(repo, "rev-parse", "--verify", "-q", f"{rev}^{{commit}}").stdout.decode().strip()
    tree = _git(repo, "rev-parse", "--verify", "-q", f"{rev}^{{tree}}").stdout.decode().strip()
    if not commit or not tree:
        raise MaterialiseError(f"{rev!r} does not resolve to a commit in {repo}")
    return {"commit": commit, "tree": tree}


def ls_tree(repo, tree: str) -> list[tuple[str, str, str, str]]:
    """(mode, type, object id, path) for every entry under tree, recursively."""
    out = _git(repo, "ls-tree", "-r", "-z", tree).stdout
    entries = []
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, typ, oid = meta.decode().split(" ")
        entries.append((mode, typ, oid, path.decode("utf-8", "surrogateescape")))
    return entries


def _safe_join(root: Path, rel: str) -> Path:
    parts = Path(rel).parts
    if not parts or rel.startswith("/") or ".." in parts:
        raise MaterialiseError(f"tree path {rel!r} is not a relative path inside the copy")
    return root.joinpath(*parts)


def _link_escapes(root: Path, rel: str, target: str) -> bool:
    if target.startswith("/"):
        return True
    resolved = os.path.normpath(os.path.join(os.path.dirname(rel), target))
    return resolved.startswith("..") or resolved == ".." or os.path.isabs(resolved)


def _blobs(repo, oids: list[str]) -> dict[str, bytes]:
    """Every blob's bytes, through one `git cat-file --batch`."""
    if not oids:
        return {}
    proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdin = "\n".join(oids).encode() + b"\n"
    out, err = proc.communicate(stdin)
    if proc.returncode != 0:
        raise MaterialiseError(f"git cat-file --batch failed: {err.decode('utf-8', 'replace').strip()}")
    blobs: dict[str, bytes] = {}
    pos = 0
    while pos < len(out):
        nl = out.index(b"\n", pos)
        header = out[pos:nl].decode()
        pos = nl + 1
        parts = header.split(" ")
        if len(parts) == 2 and parts[1] == "missing":
            raise MaterialiseError(f"object {parts[0]} is missing from {repo}")
        oid, _typ, size = parts
        size = int(size)
        blobs[oid] = out[pos:pos + size]
        pos += size + 1  # trailing newline
    return blobs


def _set_mtime(path: Path, is_link: bool) -> None:
    try:
        if is_link:
            os.utime(path, (MTIME_FIXED, MTIME_FIXED), follow_symlinks=False)
        else:
            os.utime(path, (MTIME_FIXED, MTIME_FIXED))
    except NotImplementedError:
        pass


def tree_v1(repo, rev: str, dest, *, allow_escaping_symlinks: bool = False) -> dict:
    repo, dest = Path(repo), Path(dest)
    ids = resolve(repo, rev)
    if dest.exists() and any(dest.iterdir()):
        raise MaterialiseError(f"destination {dest} is not empty")
    dest.mkdir(parents=True, exist_ok=True)
    entries = ls_tree(repo, ids["tree"])
    links, gitlinks = [], []
    blob_oids = [oid for mode, typ, oid, _ in entries if typ == "blob"]
    blobs = _blobs(repo, sorted(set(blob_oids)))
    for mode, typ, oid, rel in entries:
        target_path = _safe_join(dest, rel)
        if typ == "commit" or mode == MODE_GITLINK:
            target_path.mkdir(parents=True, exist_ok=True)
            gitlinks.append({"path": rel, "commit": oid})
            continue
        target_path.parent.mkdir(parents=True, exist_ok=True)
        data = blobs[oid]
        if mode == MODE_LINK:
            target = data.decode("utf-8", "surrogateescape")
            escapes = _link_escapes(dest, rel, target)
            links.append({"path": rel, "target": target, "escapes": escapes})
            if escapes and not allow_escaping_symlinks:
                raise MaterialiseError(
                    f"symlink {rel!r} -> {target!r} leaves the copy; check the boundary first")
            os.symlink(target, target_path)
            _set_mtime(target_path, True)
            continue
        with open(target_path, "wb") as fh:
            fh.write(data)
        os.chmod(target_path, 0o755 if mode == MODE_EXEC else 0o644)
        _set_mtime(target_path, False)
    for d in sorted({p.parent for p in (dest / e[3] for e in entries)}, key=lambda p: -len(p.parts)):
        _set_mtime(d, False)
    return {"profile": "tree-v1", "commit": ids["commit"], "tree": ids["tree"],
            "files": sum(1 for e in entries if e[1] == "blob"), "symlinks": links,
            "gitlinks": gitlinks, "mtime_policy": MTIME_POLICY, "dest": str(dest),
            "ancestry": False}


def git_v1(repo, rev: str, dest, *, hooks_dir, ancestry: bool = False,
           allow_escaping_symlinks: bool = False) -> dict:
    repo, dest, hooks_dir = Path(repo), Path(dest), Path(hooks_dir)
    ids = resolve(repo, rev)
    if dest.exists() and any(dest.iterdir()):
        raise MaterialiseError(f"destination {dest} is not empty")
    dest.mkdir(parents=True, exist_ok=True)
    hooks_dir.mkdir(parents=True, exist_ok=True)
    if any(hooks_dir.iterdir()):
        raise MaterialiseError(f"hooks directory {hooks_dir} is not empty; the runner's is")
    template = dest.parent / f".{dest.name}-template"
    template.mkdir(exist_ok=True)
    _git(dest, "init", "-q", f"--template={template}", ".")
    template.rmdir()
    # Import the closure: every object of the commit's tree, and with ancestry
    # every ancestor's. pack-objects reads the object list on stdin.
    # `rev-list --objects X^!` prunes every object the excluded parents reach,
    # so a commit's own tree comes back incomplete; the closure of one commit
    # is its commit object plus every tree and blob `ls-tree -r -t` names.
    if ancestry:
        objects = _git(repo, "rev-list", "--objects", ids["commit"]).stdout
    else:
        listing = _git(repo, "ls-tree", "-r", "-t", "-z", ids["tree"]).stdout
        oids = [rec.split(b"\t", 1)[0].split(b" ")[2] for rec in listing.split(b"\0") if rec]
        objects = b"\n".join([ids["commit"].encode(), ids["tree"].encode(), *oids]) + b"\n"
    packed = _git(repo, "pack-objects", "--stdout", "-q", input_bytes=objects).stdout
    _git(dest, "unpack-objects", "-q", input_bytes=packed)
    if not ancestry:
        (dest / ".git" / "shallow").write_text(ids["commit"] + "\n", encoding="utf-8")
    _git(dest, "update-ref", "--no-deref", "HEAD", ids["commit"])
    _git(dest, "config", "core.hooksPath", str(hooks_dir))
    _git(dest, "config", "gc.auto", "0")
    _git(dest, "config", "core.logAllRefUpdates", "false")
    _git(dest, "read-tree", "HEAD")
    _git(dest, "checkout-index", "-a", "-f")
    entries = ls_tree(dest, ids["tree"])
    links, gitlinks = [], []
    for mode, typ, oid, rel in entries:
        p = _safe_join(dest, rel)
        if typ == "commit" or mode == MODE_GITLINK:
            p.mkdir(parents=True, exist_ok=True)
            gitlinks.append({"path": rel, "commit": oid})
        elif mode == MODE_LINK:
            target = os.readlink(p)
            escapes = _link_escapes(dest, rel, target)
            links.append({"path": rel, "target": target, "escapes": escapes})
            if escapes and not allow_escaping_symlinks:
                raise MaterialiseError(
                    f"symlink {rel!r} -> {target!r} leaves the copy; check the boundary first")
            _set_mtime(p, True)
        else:
            _set_mtime(p, False)
    return {"profile": "git-v1", "commit": ids["commit"], "tree": ids["tree"],
            "files": sum(1 for e in entries if e[1] == "blob"), "symlinks": links,
            "gitlinks": gitlinks, "mtime_policy": MTIME_POLICY, "dest": str(dest),
            "ancestry": ancestry, "hooks_dir": str(hooks_dir)}


def cut(profile: str, repo, rev: str, dest, *, hooks_dir=None, ancestry=False,
        allow_escaping_symlinks=False) -> dict:
    if profile == "tree-v1":
        return tree_v1(repo, rev, dest, allow_escaping_symlinks=allow_escaping_symlinks)
    if profile == "git-v1":
        if hooks_dir is None:
            raise MaterialiseError("git-v1 needs hooks_dir, an empty runner-owned directory")
        return git_v1(repo, rev, dest, hooks_dir=hooks_dir, ancestry=ancestry,
                      allow_escaping_symlinks=allow_escaping_symlinks)
    raise MaterialiseError(f"profile must be one of {PROFILES}; got {profile!r}")


def tree_paths(manifest_or_repo, tree: str | None = None) -> set[str]:
    """Every blob path of a tree, for validators that must know what the tree holds."""
    repo = manifest_or_repo["dest"] if isinstance(manifest_or_repo, dict) else manifest_or_repo
    tree = tree or (manifest_or_repo["tree"] if isinstance(manifest_or_repo, dict) else None)
    if tree is None:
        raise MaterialiseError("tree_paths needs a tree id")
    return {rel for _m, typ, _o, rel in ls_tree(repo, tree) if typ == "blob"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--rev", required=True)
    ap.add_argument("--profile", required=True, choices=PROFILES)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--hooks-dir")
    ap.add_argument("--ancestry", action="store_true")
    ap.add_argument("--allow-escaping-symlinks", action="store_true")
    a = ap.parse_args(argv)
    try:
        m = cut(a.profile, a.repo, a.rev, a.dest, hooks_dir=a.hooks_dir, ancestry=a.ancestry,
                allow_escaping_symlinks=a.allow_escaping_symlinks)
    except MaterialiseError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        print("NEXT: fix the argument the line names; a copy is never cut over a non-empty"
              " destination, and a symlink that leaves the copy needs the boundary checked first",
              file=sys.stderr)
        return 1
    print(json.dumps(m, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
