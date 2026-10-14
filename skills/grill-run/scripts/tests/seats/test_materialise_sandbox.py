import os
import subprocess

import pytest

import materialise
import sandbox


def _listing(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d != ".git"]
        for f in fn:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                out[rel] = ("link", os.readlink(p))
            else:
                with open(p, "rb") as fh:
                    out[rel] = ("file", fh.read(), os.access(p, os.X_OK))
    return out


def test_both_profiles_yield_the_same_tree(repo, tmp_path, hooks_dir):
    a = materialise.cut("tree-v1", repo, "HEAD", tmp_path / "a")
    b = materialise.cut("git-v1", repo, "HEAD", tmp_path / "b", hooks_dir=hooks_dir)
    assert a["tree"] == b["tree"] and a["commit"] == b["commit"]
    assert _listing(tmp_path / "a") == _listing(tmp_path / "b")
    assert (tmp_path / "a" / "run.sh").stat().st_mode & 0o111
    assert (tmp_path / "a" / "link.md").is_symlink()
    assert not (tmp_path / "a" / ".git").exists()


def test_mtime_is_fixed(repo, tmp_path):
    materialise.cut("tree-v1", repo, "HEAD", tmp_path / "a")
    for rel in ("README.md", "docs/notes.txt", "run.sh"):
        assert int((tmp_path / "a" / rel).stat().st_mtime) == materialise.MTIME_FIXED


def test_git_copy_has_no_hooks_no_history_and_its_own_head(repo, tmp_path, hooks_dir):
    materialise.cut("git-v1", repo, "HEAD", tmp_path / "b", hooks_dir=hooks_dir)
    g = lambda *a: subprocess.run(["git", "-C", str(tmp_path / "b"), *a], capture_output=True, text=True)
    assert g("config", "core.hooksPath").stdout.strip() == str(hooks_dir.resolve())
    assert g("rev-parse", "HEAD").stdout.strip() == materialise.resolve(repo, "HEAD")["commit"]
    assert g("status", "--porcelain").stdout == ""
    assert (tmp_path / "b" / ".git" / "shallow").exists()
    assert g("rev-parse", "HEAD~1").returncode != 0, "no ancestry without --ancestry"


def test_git_copy_with_ancestry_has_the_parent(repo, tmp_path, hooks_dir):
    materialise.cut("git-v1", repo, "HEAD", tmp_path / "c", hooks_dir=hooks_dir, ancestry=True)
    g = subprocess.run(["git", "-C", str(tmp_path / "c"), "log", "--format=%s"], capture_output=True, text=True)
    assert g.stdout.split() == ["second", "first"]


def test_an_older_object_id_is_cut_as_it_was(repo, tmp_path, hooks_dir):
    old = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD~1"], capture_output=True, text=True).stdout.strip()
    materialise.cut("git-v1", repo, old, tmp_path / "d", hooks_dir=hooks_dir)
    assert (tmp_path / "d" / "docs" / "notes.txt").read_text() == "one\ntwo\n"


def test_escaping_symlink_is_refused_unless_allowed(repo, tmp_path, hooks_dir):
    os.symlink("../../etc/passwd", repo / "escape")
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com",
                    "add", "escape"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com",
                    "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "esc"], check=True)
    with pytest.raises(materialise.MaterialiseError):
        materialise.cut("tree-v1", repo, "HEAD", tmp_path / "e")
    materialise.cut("tree-v1", repo, "HEAD", tmp_path / "f", allow_escaping_symlinks=True)
    assert (tmp_path / "f" / "escape").is_symlink()


def test_git_v1_needs_a_hooks_dir(repo, tmp_path):
    with pytest.raises(materialise.MaterialiseError):
        materialise.cut("git-v1", repo, "HEAD", tmp_path / "g")
    with pytest.raises(materialise.MaterialiseError):
        materialise.cut("zip-v9", repo, "HEAD", tmp_path / "h")


def test_tree_paths_lists_blobs_only(repo):
    ids = materialise.resolve(repo, "HEAD")
    paths = materialise.tree_paths(repo, ids["tree"])
    assert "scripts/check_lines.py" in paths and "link.md" in paths and "docs" not in paths


def test_profile_allows_only_copy_and_scratch_writes(tmp_path):
    copy, scratch = tmp_path / "c", tmp_path / "s"
    copy.mkdir(); scratch.mkdir()
    text = sandbox.profile_text(copy, scratch)
    assert text.startswith("(version 1)\n(deny default)")
    assert "(deny network*)" in text
    write_line = [l for l in text.splitlines() if l.startswith("(allow file-write*")][0]
    assert str(copy.resolve()) in write_line and str(scratch.resolve()) in write_line
    assert "/Users" not in write_line.replace(str(copy.resolve()), "").replace(str(scratch.resolve()), "")
    assert str(tmp_path) not in write_line.replace(str(copy.resolve()), "").replace(str(scratch.resolve()), "")
    for d in sandbox.SYSTEM_READ:
        assert d in text


def test_discard_never_follows_a_symlink(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "keep").write_text("x")
    link = tmp_path / "link"
    os.symlink(real, link)
    sandbox.discard(link)
    assert (real / "keep").exists()
