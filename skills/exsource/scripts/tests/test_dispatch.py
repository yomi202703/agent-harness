#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]

import sys

sys.path.insert(0, str(SCRIPTS))

import dispatch  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ENVELOPES = FIXTURES / "envelopes"


def _payload(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "source": "literature",
        "question": "q",
        "sent": [],
        "docs": [],
        "rejected": [],
        "skip-reason": None,
        "tools_count": 9,
        "tools_list": ["web_search"],
    }
    data.update(over)
    return data


def _doc(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "url": "https://example.com/a",
        "title": "t",
        "class": "literature",
        "grade": "B",
        "fetched": True,
        "master": {"who": "x", "shipped": "y"},
        "why": "because",
        "terminal-url": None,
        "needs-chase": False,
        "lang": "en",
        "api": None,
        "published": None,
        "updated": None,
    }
    data.update(over)
    return data


def _envelope(payload: dict[str, Any] | None = None, **over: Any) -> dict[str, Any]:
    body = payload if payload is not None else _payload()
    data: dict[str, Any] = {
        "stopReason": "end_turn",
        "num_turns": 1,
        "total_cost_usd": 0.01,
        "sessionId": "sess-1",
        "text": json.dumps(body, ensure_ascii=False),
    }
    data.update(over)
    return data


class Proc:
    def __init__(self, code: int, stdout: str, stderr: str = "") -> None:
        self.returncode = code
        self.stdout = stdout
        self.stderr = stderr


def _run(argv: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    old = os.environ.copy()
    try:
        for key in ("EXSOURCE_SHOW_DISPATCH", "EXSOURCE_FAKE_ENVELOPE"):
            os.environ.pop(key, None)
        if env:
            os.environ.update(env)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dispatch.main(argv)
        return code, out.getvalue(), err.getvalue()
    finally:
        os.environ.clear()
        os.environ.update(old)


class ExtractPayloadTests(unittest.TestCase):
    def test_structured_output(self) -> None:
        payload = _payload()
        raw = json.dumps({"structuredOutput": payload, "stopReason": "end_turn"})
        self.assertEqual(dispatch.extract_payload(raw), payload)

    def test_last_balanced_object_in_text(self) -> None:
        first = _payload(source="first")
        last = _payload(source="last")
        text = "note " + json.dumps(first) + " trailing " + json.dumps(last)
        raw = json.dumps(
            {
                "stopReason": "end_turn",
                "text": text,
            }
        )
        self.assertEqual(dispatch.extract_payload(raw)["source"], "last")

    def test_bare_object(self) -> None:
        payload = _payload()
        self.assertEqual(dispatch.extract_payload(json.dumps(payload)), payload)

    def test_missing_url_key(self) -> None:
        doc = _doc()
        del doc["url"]
        payload = _payload(docs=[doc])
        missing = dispatch.missing_required(payload)
        self.assertTrue(any("url" in m for m in missing))

    def test_optional_keys_are_not_required(self) -> None:
        doc = _doc()
        for key in ("title", "class", "fetched", "lang", "api"):
            del doc[key]
        payload = _payload(docs=[doc])
        for key in ("question", "sent", "rejected", "skip-reason"):
            del payload[key]
        self.assertEqual(dispatch.missing_required(payload), [])
        out = dispatch.result_obj("s", "grok", [], "t", 1.0, 0, True, None, None, None, payload, None)
        self.assertEqual(out["payload"]["sent"], [])
        self.assertEqual(out["payload"]["rejected"], [])
        self.assertIsNone(out["payload"]["skip-reason"])
        self.assertIsNone(out["payload"]["docs"][0]["api"])

    def test_missing_published_key(self) -> None:
        doc = _doc()
        del doc["published"]
        payload = _payload(docs=[doc])
        missing = dispatch.missing_required(payload)
        self.assertTrue(any("published" in m for m in missing))

    def test_missing_updated_key(self) -> None:
        doc = _doc()
        del doc["updated"]
        payload = _payload(docs=[doc])
        missing = dispatch.missing_required(payload)
        self.assertTrue(any("updated" in m for m in missing))


class WorkerEnvTests(unittest.TestCase):
    def test_worker_env_sets_compaction_threshold(self) -> None:
        env = dispatch.worker_env()
        self.assertEqual(env.get("GROK_AUTO_COMPACT_THRESHOLD_PERCENT"), "35")
        for key in dispatch.STRIP_ENV:
            self.assertEqual(env.get(key), "false")


class ShowDispatchTests(unittest.TestCase):
    def test_community_x_argv_shape(self) -> None:
        code, out, err = _run(
            [
                "--source",
                "community-x",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
            ],
            env={"EXSOURCE_SHOW_DISPATCH": "1"},
        )
        self.assertEqual(code, 0, err)
        lines = [ln for ln in out.splitlines() if ln]
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("argv: "))
        self.assertTrue(lines[1].startswith("env: "))
        self.assertIn("GROK_AUTO_COMPACT_THRESHOLD_PERCENT=35", lines[1])
        self.assertTrue(lines[2].startswith("prompt-bytes: "))
        argv_line = lines[0]
        self.assertIn("--tools x_search", argv_line)
        self.assertIn("--output-format json", argv_line)
        self.assertIn("-m grok-4.7", argv_line)
        self.assertIn("--effort high", argv_line)
        self.assertIn("--disallowed-tools Agent", argv_line)
        self.assertNotIn("--json-schema", argv_line)
        self.assertNotIn("--permission-mode", argv_line)
        self.assertIn("GROK_CLAUDE_SKILLS_ENABLED=false", lines[1])
        parts = shlex.split(argv_line[len("argv: ") :])
        cwd = parts[parts.index("--cwd") + 1]
        self.assertFalse(Path(cwd).exists())

    def test_code_github_deny_includes_gh_delete(self) -> None:
        code, out, err = _run(
            [
                "--source",
                "code-github",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
            ],
            env={"EXSOURCE_SHOW_DISPATCH": "1"},
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Bash(gh api -X DELETE *)", out)
        self.assertIn(
            "--tools read_file,grep,list_dir,run_terminal_cmd",
            out,
        )

    def test_web_chase_tools_are_web(self) -> None:
        code, out, err = _run(
            [
                "--source",
                "web-chase",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
            ],
            env={"EXSOURCE_SHOW_DISPATCH": "1"},
        )
        self.assertEqual(code, 0, err)
        self.assertIn(
            "--tools web_search,web_fetch,read_file,grep,list_dir",
            out,
        )


class ArgvInspectTests(unittest.TestCase):
    def test_stub_exit_3(self) -> None:
        code, _out, err = _run(
            ["--source", "wikis", "--brief", "/dev/null", "--out", "/dev/null"]
        )
        self.assertEqual(code, 3)
        self.assertIn("STUB", err)

    def test_no_substitute_route_writes_hole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "literature",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--substitute-runtime",
                    "codex",
                ]
            )
            self.assertEqual(code, 4)
            self.assertIn("NO-SUBSTITUTE-ROUTE", err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["hole"], "NO-SUBSTITUTE-ROUTE")
            self.assertFalse(data["ok"])

    def test_shelf_required_before_classes(self) -> None:
        code, _out, err = _run(
            ["--source", "shelf", "--brief", "/dev/null", "--out", "/dev/null"]
        )
        self.assertEqual(code, 2)
        self.assertIn("SHELF-REQUIRED", err)
        self.assertNotIn("CLASSES-REQUIRED", err)

    def test_classes_required_before_question(self) -> None:
        code, _out, err = _run(
            [
                "--source",
                "shelf",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
                "--shelf",
                "/tmp",
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("CLASSES-REQUIRED", err)
        self.assertNotIn("QUESTION-REQUIRED", err)

    def test_question_required(self) -> None:
        code, _out, err = _run(
            [
                "--source",
                "shelf",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
                "--shelf",
                "/tmp",
                "--classes",
                "shelf",
            ]
        )
        self.assertEqual(code, 2)
        self.assertIn("QUESTION-REQUIRED", err)


class FakeEnvelopeTests(unittest.TestCase):
    def test_reads_fixture_skips_canary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            inspect = Path(tmp) / "inspect.json"
            cwd = Path(tmp) / "scratch"
            code, _stdout, err = _run(
                [
                    "--source",
                    "literature",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(cwd),
                    "--inspect-out",
                    str(inspect),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(ENVELOPES)},
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["argv"][0], "fake")
            self.assertTrue(data["ok"])
            self.assertIsNone(data["canary-filled"])
            self.assertIsNone(data["canary-degraded"])
            self.assertEqual(data["payload"]["tools_count"], 9)
            self.assertEqual(json.loads(inspect.read_text(encoding="utf-8")), {"fake": True})
            # --cwd was given as an absolute path under the temp dir; argv[1] is
            # the fixture path. Home paths are stored as ~; a copy outside $HOME
            # (intake work tree) stays absolute.
            self.assertNotIn(str(Path.home()), out.read_text(encoding="utf-8"))
            fake_path = str(ENVELOPES / "literature.json")
            if fake_path.startswith(str(Path.home())):
                self.assertTrue(data["argv"][1].startswith("~/"), data["argv"])
            else:
                self.assertEqual(data["argv"][1], fake_path)

    def test_tildify(self) -> None:
        home = str(Path.home())
        self.assertEqual(dispatch.tildify_text(f"{home}/a b/c"), "~/a b/c")
        self.assertEqual(dispatch.tildify(["--cwd", f"{home}/s", {"k": home}]), ["--cwd", "~/s", {"k": "~"}])
        self.assertEqual(dispatch.tildify("/tmp/x"), "/tmp/x")

    def test_api_probe_doc_has_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "api-probe",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(ENVELOPES)},
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["payload"]["docs"][0]["api"], "https://example.org/api")

    def test_fake_envelope_prefers_out_basename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            envdir = Path(tmp) / "env"
            envdir.mkdir()
            fallback = _envelope(_payload(source="web-chase", docs=[_doc(title="fallback")]))
            preferred = _envelope(
                _payload(source="web-chase", docs=[_doc(title="per-source")])
            )
            (envdir / "web-chase.json").write_text(
                json.dumps(fallback, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            (envdir / "web-chase.hf.json").write_text(
                json.dumps(preferred, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            out = Path(tmp) / "web-chase.hf.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "web-chase",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(envdir)},
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["payload"]["docs"][0]["title"], "per-source")
            self.assertTrue(data["argv"][1].endswith("web-chase.hf.json"))

    def test_fake_envelope_falls_back_to_source_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            envdir = Path(tmp) / "env"
            envdir.mkdir()
            fallback = _envelope(_payload(source="web-chase", docs=[_doc(title="fallback")]))
            (envdir / "web-chase.json").write_text(
                json.dumps(fallback, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            out = Path(tmp) / "web-chase.hf.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "web-chase",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(envdir)},
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["payload"]["docs"][0]["title"], "fallback")
            self.assertTrue(data["argv"][1].endswith("web-chase.json"))

    def test_missing_fake_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "literature",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(empty)},
            )
            self.assertEqual(code, 1)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("fake envelope missing literature", data["hole"])


class MockGrokTests(unittest.TestCase):
    def _dispatch_with_run(self, run_impl, source: str = "literature", **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            cwd = Path(tmp) / "scratch"
            argv = [
                "--source",
                source,
                "--brief",
                "/dev/null",
                "--out",
                str(out),
                "--cwd",
                str(cwd),
            ]
            with patch.object(dispatch, "grok_bin", return_value="grok"), patch.object(
                dispatch.subprocess, "run", side_effect=run_impl
            ):
                code, _stdout, err = _run(argv)
            data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
            return code, data, err

    def test_canary_filled_when_expected_null(self) -> None:
        env = _envelope(_payload(tools_count=9, tools_list=["web_search"]))
        row = dispatch.find_source("literature")
        assert row is not None
        patched = dict(row)
        patched["canary"] = None

        def run_impl(cmd, **kwargs):
            return Proc(0, json.dumps(env), "")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with patch.object(dispatch, "find_source", return_value=patched), patch.object(
                dispatch, "grok_bin", return_value="grok"
            ), patch.object(dispatch.subprocess, "run", side_effect=run_impl):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(Path(tmp) / "scratch"),
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0, err)
        self.assertTrue(data["ok"])
        self.assertEqual(data["canary-filled"], 9)
        self.assertIsNone(data["canary-degraded"])

    def test_canary_22_is_hole(self) -> None:
        env = _envelope(_payload(tools_count=22, tools_list=["a"] * 22))
        row = dispatch.find_source("literature")
        assert row is not None
        patched = dict(row)
        patched["canary"] = 9

        def run_impl(cmd, **kwargs):
            return Proc(0, json.dumps(env), "")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with patch.object(dispatch, "find_source", return_value=patched), patch.object(
                dispatch, "grok_bin", return_value="grok"
            ), patch.object(dispatch.subprocess, "run", side_effect=run_impl):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(Path(tmp) / "scratch"),
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertIn("canary 22 != expected 9", data["hole"])
        self.assertIsNotNone(data["payload"])

    def test_canary_degraded_stays_ok(self) -> None:
        env = _envelope(_payload(tools_count=2, tools_list=["web_search", "web_fetch"]))
        row = dispatch.find_source("literature")
        assert row is not None
        patched = dict(row)
        patched["canary"] = 9

        def run_impl(cmd, **kwargs):
            return Proc(0, json.dumps(env), "")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with patch.object(dispatch, "find_source", return_value=patched), patch.object(
                dispatch, "grok_bin", return_value="grok"
            ), patch.object(dispatch.subprocess, "run", side_effect=run_impl):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(Path(tmp) / "scratch"),
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0, err)
        self.assertTrue(data["ok"])
        self.assertEqual(data["canary-degraded"], 2)
        self.assertIsNone(data["canary-filled"])

    def test_timeout_hole(self) -> None:
        def run_impl(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, 12)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with patch.object(dispatch, "grok_bin", return_value="grok"), patch.object(
                dispatch.subprocess, "run", side_effect=run_impl
            ):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(Path(tmp) / "scratch"),
                        "--timeout",
                        "12",
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "timeout 12s")
        self.assertEqual(data["seconds"], 12)

    def test_nonzero_exit_uses_stderr(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(1, "", "boom-stderr")

        code, data, _err = self._dispatch_with_run(run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "boom-stderr")

    def test_stdout_not_json(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(0, "not-json", "")

        code, data, _err = self._dispatch_with_run(run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "stdout is not JSON")

    def test_envelope_error(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(0, json.dumps({"error": "quota exceeded"}), "")

        code, data, _err = self._dispatch_with_run(run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "quota exceeded")

    def test_binary_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with patch.object(dispatch, "grok_bin", return_value=None):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(Path(tmp) / "scratch"),
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "binary missing grok")


class IsolatedHomeTests(unittest.TestCase):
    def test_symlinks_grok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real-home"
            grok = real / ".grok"
            grok.mkdir(parents=True)
            dest_parent = Path(tmp) / "wrap"
            dest_parent.mkdir()
            home = dispatch.isolated_home(dest_parent, real_home=real)
            self.assertTrue((home / ".grok").is_symlink())
            self.assertEqual((home / ".grok").resolve(), grok.resolve())


class WorkerEnvTests(unittest.TestCase):
    def _fake_gh(self, tmp: str, body: str) -> str:
        bindir = Path(tmp) / "bin"
        bindir.mkdir()
        gh = bindir / "gh"
        gh.write_text("#!/bin/sh\n" + body)
        gh.chmod(0o755)
        return str(bindir)

    def test_gh_token_injected_when_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bindir = self._fake_gh(tmp, 'echo "fake-gh-token"\n')
            env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
            env["PATH"] = bindir
            with patch.dict(os.environ, env, clear=True):
                out = dispatch.worker_env()
            self.assertEqual(out["GH_TOKEN"], "fake-gh-token")
            self.assertEqual(out["GROK_CLAUDE_HOOKS_ENABLED"], "false")

    def test_gh_token_caller_value_kept(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bindir = self._fake_gh(tmp, 'echo "fake-gh-token"\n')
            with patch.dict(os.environ, {"PATH": bindir, "GH_TOKEN": "mine"}, clear=True):
                out = dispatch.worker_env()
            self.assertEqual(out["GH_TOKEN"], "mine")

    def test_gh_logged_out_leaves_env_alone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bindir = self._fake_gh(tmp, "exit 1\n")
            with patch.dict(os.environ, {"PATH": bindir}, clear=True):
                out = dispatch.worker_env()
            self.assertNotIn("GH_TOKEN", out)

    def test_gh_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"PATH": tmp}, clear=True):
                self.assertIsNone(dispatch.gh_token())


class LocalSubstituteTests(unittest.TestCase):
    def test_local_ignores_codex_flag(self) -> None:
        code, out, err = _run(
            [
                "--source",
                "shelf",
                "--brief",
                "/dev/null",
                "--out",
                "/dev/null",
                "--shelf",
                "/tmp",
                "--classes",
                "shelf",
                "--question",
                "q",
                "--substitute-runtime",
                "codex",
            ],
            env={"EXSOURCE_SHOW_DISPATCH": "1"},
        )
        self.assertEqual(code, 0, err)
        self.assertIn("shelf.py", out)
        self.assertIn("search", out)
        self.assertNotIn("codex exec", out)

    def test_local_shelf_docs_include_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shelf = Path(tmp) / "shelf"
            rows = shelf / "rows"
            rows.mkdir(parents=True)
            row = {
                "id": "fleet-ex-01",
                "shelf": "knowledge",
                "target": "ex-source-fleet",
                "genre": ["horror"],
                "class": "literature",
                "grade": "B",
                "claim": "A documented silhouette pipeline for horror creatures.",
                "master": {"who": "Example Studio", "shipped": "Example title"},
                "source-urls": ["https://example.com/a"],
                "source-grades": ["B"],
                "run": "import",
                "wave": None,
                "path": None,
                "claimed-output": None,
                "smoke": None,
                "skip-reason": None,
                "added": "2026-09-03",
                "rank-at-adoption": None,
                "explanation": None,
                "candidate-api": None,
            }
            (rows / f"{row['id']}.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "shelf",
                    "--brief",
                    "/dev/null",
                    "--shelf",
                    str(shelf),
                    "--classes",
                    "literature",
                    "--question",
                    "silhouette pipeline",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ]
            )
            self.assertEqual(code, 0, err)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(data["ok"], data)
            self.assertIsNone(data["hole"])
            docs = (data.get("payload") or {}).get("docs") or []
            self.assertTrue(docs, data)
            for doc in docs:
                self.assertIn("published", doc)
                self.assertIn("updated", doc)


class AuthHoleTests(unittest.TestCase):
    def test_auth_skip_reason_zero_docs_is_hole(self) -> None:
        payload = _payload(
            docs=[],
            **{"skip-reason": "GitHub code search is auth-gated; GH_TOKEN absent; gh search code exits 4"},
        )
        rec = {
            "ok": True,
            "hole": None,
            "payload": payload,
        }
        out = dispatch.apply_auth_hole(rec)
        self.assertFalse(out["ok"])
        self.assertTrue(str(out["hole"]).startswith("auth:"))

    def test_empty_docs_without_auth_stays_ok(self) -> None:
        rec = {"ok": True, "hole": None, "payload": _payload(docs=[], **{"skip-reason": None})}
        out = dispatch.apply_auth_hole(rec)
        self.assertTrue(out["ok"])
        self.assertIsNone(out["hole"])

    def test_fake_envelope_auth_skip_writes_hole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            envdir = Path(tmp) / "env"
            envdir.mkdir()
            payload = _payload(
                docs=[],
                **{"skip-reason": "auth-gated GH_TOKEN absent; gh search code exits 4 with 401"},
            )
            (envdir / "literature.json").write_text(
                json.dumps(_envelope(payload)), encoding="utf-8"
            )
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source",
                    "literature",
                    "--brief",
                    "/dev/null",
                    "--out",
                    str(out),
                    "--cwd",
                    str(Path(tmp) / "scratch"),
                ],
                env={"EXSOURCE_FAKE_ENVELOPE": str(envdir)},
            )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 1, err)
        self.assertFalse(data["ok"])
        self.assertTrue(str(data["hole"]).startswith("auth:"), data["hole"])


class TimeoutAndSignalTests(unittest.TestCase):
    def test_signal_exit_names_signal(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(-15, "", "")

        code, data, _err = MockGrokTests()._dispatch_with_run(run_impl)
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["hole"], "signal 15")

    def test_stub_worker_timeout_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "grok"
            stub.write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
            stub.chmod(0o755)
            out = Path(tmp) / "out.json"
            cwd = Path(tmp) / "scratch"
            with patch.object(dispatch, "grok_bin", return_value=str(stub)):
                code, _stdout, err = _run(
                    [
                        "--source",
                        "literature",
                        "--brief",
                        "/dev/null",
                        "--out",
                        str(out),
                        "--cwd",
                        str(cwd),
                        "--timeout",
                        "1",
                    ]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 1, err)
        self.assertEqual(data["hole"], "timeout 1s")
        self.assertFalse(data["ok"])
        self.assertEqual(data["seconds"], 1)


if __name__ == "__main__":
    unittest.main()


FAKE_ASK = """\
import json, sys
args = sys.argv[1:]
meta = None
while args and args[0].startswith("--"):
    flag = args.pop(0)
    if flag in ("--timeout", "--meta"):
        val = args.pop(0)
        if flag == "--meta":
            meta = val
prompt = args[0]
if meta:
    with open(meta, "w") as fh:
        json.dump({"model": "5.6 High", "temporary": True}, fh)
mode = MODE
if mode == "exit5":
    print("partial reply")
    sys.exit(5)
if mode == "nojson":
    print("I could not find anything.")
    sys.exit(0)
payload = {
    "source": "web-chatgpt", "question": "q", "sent": [{"kind": "query", "text": "q"}],
    "docs": [{"url": "https://example.com/answer", "title": "t", "class": "web-chatgpt",
              "grade": "B", "fetched": False, "master": {"who": "x", "shipped": "y"},
              "why": "because", "terminal-url": "https://github.com/ex/repo", "needs-chase": True,
              "lang": "en", "api": None, "published": None, "updated": None}],
    "rejected": [], "skip-reason": None,
}
if mode == "missing":
    del payload["docs"]
print("Here is what I found, as requested:")
if mode == "broken":
    text = json.dumps(payload)
    text = text.replace('"url": "https://example.com/answer"', '"url": "\\nhttps://example.com/answer\\n"')
    text = text.replace('"why": "because"', '"why": "because \\nReddit\\n as seen"')
    print(text)
else:
    print(json.dumps(payload))
"""


class ChatgptRuntimeTests(unittest.TestCase):
    def _fake_ask(self, tmp: str, mode: str) -> Path:
        path = Path(tmp) / "fake-ask.py"
        path.write_text(FAKE_ASK.replace("MODE", repr(mode)), encoding="utf-8")
        return path

    def _dispatch(self, tmp: str, mode: str) -> dict[str, Any]:
        brief = Path(tmp) / "brief.md"
        brief.write_text("# Source brief: web-chatgpt\n", encoding="utf-8")
        out = Path(tmp) / "out.json"
        with patch.object(dispatch, "CHATGPT_ASK", self._fake_ask(tmp, mode)):
            code, _stdout, err = _run(
                [
                    "--source", "web-chatgpt", "--brief", str(brief), "--out", str(out),
                    "--cwd", str(Path(tmp) / "scratch"), "--timeout", "30",
                ]
            )
        data = json.loads(out.read_text(encoding="utf-8"))
        data["_code"] = code
        data["_err"] = err
        return data

    def test_show_mode_names_ask_py(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brief = Path(tmp) / "brief.md"
            brief.write_text("prompt", encoding="utf-8")
            code, out, err = _run(
                ["--source", "web-chatgpt", "--brief", str(brief), "--out", "/dev/null"],
                env={"EXSOURCE_SHOW_DISPATCH": "1"},
            )
            self.assertEqual(code, 0, err)
            lines = [ln for ln in out.splitlines() if ln]
            self.assertEqual(len(lines), 3)
            self.assertIn("ask.py", lines[0])
            self.assertNotIn("--temporary", lines[0])
            self.assertIn("--new", lines[0])
            self.assertNotIn("--tools", lines[0])

    def test_no_substitute_route(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            code, _stdout, err = _run(
                [
                    "--source", "web-chatgpt", "--brief", "/dev/null", "--out", str(out),
                    "--substitute-runtime", "codex",
                ]
            )
            self.assertEqual(code, 4)
            self.assertIn("NO-SUBSTITUTE-ROUTE", err)

    def test_reply_with_trailing_json_lands(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = self._dispatch(tmp, "ok")
            self.assertEqual(data["_code"], 0, data["_err"])
            self.assertTrue(data["ok"], data)
            self.assertEqual(data["runtime"], "chatgpt")
            self.assertIsNone(data["hole"])
            self.assertEqual(data["payload"]["tools_count"], 0)
            self.assertEqual(data["payload"]["tools_list"], [])
            self.assertEqual(data["envelope"]["meta"]["model"], "5.6 High")
            self.assertIsNone(data["canary-filled"])
            self.assertTrue((Path(tmp) / "scratch" / "chatgpt-meta.json").is_file())

    def test_exit_5_is_a_hole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = self._dispatch(tmp, "exit5")
            self.assertFalse(data["ok"])
            self.assertTrue(str(data["hole"]).startswith("chatgpt exit 5"), data["hole"])
            self.assertIsNone(data["payload"])

    def test_prose_without_json_is_a_hole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = self._dispatch(tmp, "nojson")
            self.assertFalse(data["ok"])
            self.assertEqual(data["hole"], "no balanced JSON object in reply")

    def test_missing_keys_is_a_hole(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = self._dispatch(tmp, "missing")
            self.assertFalse(data["ok"])
            self.assertTrue(str(data["hole"]).startswith("missing required keys"), data["hole"])


class RepairReplyTextTests(unittest.TestCase):
    def test_url_and_chip_breaks_are_repaired(self) -> None:
        broken = (
            '{"url": "\nhttps://example.com/a\n", "why": "text \nReddit\n more",'
            ' "n": 1, "esc": "a\\"b"}'
        )
        fixed = dispatch.chatgpt_client.collapse_controls(broken)
        data = json.loads(fixed)
        self.assertEqual(data["url"], "https://example.com/a")
        self.assertEqual(data["why"], "text Reddit more")
        self.assertEqual(data["n"], 1)
        self.assertEqual(data["esc"], 'a"b')

    def test_clean_text_is_unchanged(self) -> None:
        clean = json.dumps({"url": "https://example.com/a", "why": "b"})
        self.assertEqual(dispatch.chatgpt_client.collapse_controls(clean), clean)


class ChatgptBrokenReplyTests(ChatgptRuntimeTests):
    def test_broken_urls_are_repaired_and_land(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = self._dispatch(tmp, "broken")
            self.assertTrue(data["ok"], data)
            self.assertEqual(data["payload"]["docs"][0]["url"], "https://example.com/answer")


def _codex_stream(payload: dict[str, Any] | None = None, *, failed: str | None = None) -> str:
    events: list[dict[str, Any]] = [
        {"type": "thread.started", "thread_id": "thread-codex-1"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "command_execution", "command": "ls"}},
    ]
    if payload is not None:
        text = "Done.\n" + json.dumps(payload, ensure_ascii=False)
        events.append({"type": "item.completed", "item": {"type": "agent_message", "text": text}})
    if failed:
        events.append({"type": "turn.failed", "error": {"message": failed}})
    else:
        events.append({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 2}})
    return "\n".join(json.dumps(e) for e in events) + "\n"


class CodexSubstituteTests(unittest.TestCase):
    """The codex substitute goes through codex-ops (codex_client); no live codex."""

    SOURCE = "code-github"

    def _dispatch(self, tmp: str, run_impl, catalog=None) -> tuple[int, dict[str, Any], list]:
        out = Path(tmp) / "out.json"
        calls: list = []

        def recording(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return run_impl(cmd, **kwargs)

        cat = catalog if catalog is not None else (lambda **kw: Path(tmp) / "catalog-depth0.json")
        with patch.object(dispatch, "codex_bin", return_value="codex"), patch.object(
            dispatch, "gh_token", return_value=None
        ), patch.object(
            dispatch.codex_client, "depth0_catalog", side_effect=cat
        ), patch.object(dispatch.subprocess, "run", side_effect=recording):
            code, _stdout, err = _run(
                [
                    "--source", self.SOURCE, "--brief", "/dev/null", "--out", str(out),
                    "--cwd", str(Path(tmp) / "scratch"), "--substitute-runtime", "codex",
                ]
            )
        data = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
        data["_err"] = err
        return code, data, calls

    def test_local_pins_are_gone(self) -> None:
        self.assertFalse(hasattr(dispatch, "CODEX_MODEL"))
        self.assertFalse(hasattr(dispatch, "CODEX_EFFORT"))

    def test_codex_argv_carries_client_pins_and_depth0(self) -> None:
        cx = dispatch.codex_client
        argv = dispatch.codex_argv("codex", "prompt", "/work", Path("/tmp/cat.json"))
        line = shlex.join(argv)
        self.assertEqual(argv[:2], ["codex", "exec"])
        self.assertIn("--sandbox read-only", line)
        self.assertIn(f"-m {cx.MODEL}", line)
        self.assertIn(f"model_reasoning_effort={cx.EFFORT}", line)
        self.assertEqual(cx.MODEL, "gpt-6.1-sol")
        self.assertEqual(cx.EFFORT, "medium")
        self.assertIn('model_catalog_json="/tmp/cat.json"', line)
        self.assertIn("--disable multi_agent", line)
        self.assertIn("-C /work", line)
        self.assertEqual(argv[-1], "prompt")
        self.assertNotIn("--output-schema", argv)

    def test_show_mode_needs_no_live_codex(self) -> None:
        def refuse(**kwargs):
            raise AssertionError("show mode must not build the catalogue")

        with patch.object(dispatch.codex_client, "depth0_catalog", side_effect=refuse), patch.object(
            dispatch.subprocess, "run", side_effect=AssertionError("no subprocess in show mode")
        ):
            code, out, err = _run(
                [
                    "--source", self.SOURCE, "--brief", "/dev/null", "--out", "/dev/null",
                    "--substitute-runtime", "codex",
                ],
                env={"EXSOURCE_SHOW_DISPATCH": "1"},
            )
        self.assertEqual(code, 0, err)
        lines = [ln for ln in out.splitlines() if ln]
        self.assertEqual(len(lines), 3)
        self.assertIn(" exec --sandbox read-only ", lines[0])
        self.assertIn("-m gpt-6.1-sol", lines[0])
        self.assertIn("model_reasoning_effort=medium", lines[0])
        self.assertIn(dispatch.CODEX_CATALOG_PLACEHOLDER, lines[0])
        self.assertIn("--disable multi_agent", lines[0])
        self.assertIn("CODEX_HOME=", lines[1])

    def test_stream_payload_lands_with_pins_recorded(self) -> None:
        payload = _payload(source=self.SOURCE, docs=[_doc(url="https://github.com/a/b")])

        def run_impl(cmd, **kwargs):
            return Proc(0, _codex_stream(payload), "Reading additional input from stdin...\n")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, calls = self._dispatch(tmp, run_impl)
            cat_path = str(Path(tmp) / "catalog-depth0.json")
        self.assertEqual(code, 0, data)
        self.assertTrue(data["ok"], data)
        self.assertIsNone(data["hole"])
        self.assertEqual(data["runtime"], "codex")
        self.assertEqual(data["payload"]["docs"][0]["url"], "https://github.com/a/b")
        self.assertEqual(data["envelope"]["sessionId"], "thread-codex-1")
        self.assertEqual(data["envelope"]["model"], "gpt-6.1-sol")
        self.assertEqual(data["envelope"]["effort"], "medium")
        self.assertEqual(len(calls), 1)
        argv = calls[0][0]
        self.assertIn(f"model_catalog_json={json.dumps(cat_path)}", argv)
        self.assertEqual(calls[0][1]["stdin"], subprocess.DEVNULL)

    def test_run_env_pins_codex_home_and_keeps_home_isolated(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(0, _codex_stream(_payload(source=self.SOURCE)), "")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, calls = self._dispatch(tmp, run_impl)
        self.assertEqual(code, 0, data)
        env = calls[0][1]["env"]
        self.assertEqual(env["CODEX_HOME"], str(dispatch.codex_client.codex_home()))
        self.assertNotEqual(env["HOME"], str(Path.home()))
        self.assertIn("exsource-home-", env["HOME"])
        self.assertEqual(env["GROK_CLAUDE_SKILLS_ENABLED"], "false")

    def test_depth0_catalog_gets_the_codex_env(self) -> None:
        seen: dict[str, Any] = {}

        def cat(**kwargs):
            seen.update(kwargs)
            return Path("/tmp/cat.json")

        with tempfile.TemporaryDirectory() as tmp:
            self._dispatch(tmp, lambda cmd, **kw: Proc(0, _codex_stream(_payload()), ""), catalog=cat)
        self.assertEqual(seen["bin"], "codex")
        self.assertIn("CODEX_HOME", seen["env"])

    def test_depth0_refusal_is_a_named_hole(self) -> None:
        def cat(**kwargs):
            raise dispatch.codex_client.CodexOpsError("model 'gpt-6.1-sol' is not in the catalogue")

        def run_impl(cmd, **kwargs):
            raise AssertionError("codex must not run without depth 0")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, calls = self._dispatch(tmp, run_impl, catalog=cat)
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(
            data["hole"], "codex-ops refused: model 'gpt-6.1-sol' is not in the catalogue"
        )
        self.assertIsNone(data["payload"])
        self.assertEqual(calls, [])

    def test_turn_failed_on_exit_0_is_a_hole(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(0, _codex_stream(_payload(), failed="stream disconnected"), "")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, _calls = self._dispatch(tmp, run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "turn failed: stream disconnected")
        self.assertIsNone(data["payload"])
        self.assertEqual(data["envelope"]["sessionId"], "thread-codex-1")

    def test_not_logged_in_exit_is_a_hole(self) -> None:
        def run_impl(cmd, **kwargs):
            return Proc(1, "", "Reading additional input from stdin...\nNot logged in\n")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, _calls = self._dispatch(tmp, run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "exit 1: Not logged in")
        self.assertIsNone(data["envelope"])

    def test_prose_without_json_is_a_hole(self) -> None:
        def run_impl(cmd, **kwargs):
            stream = "\n".join(json.dumps(e) for e in [
                {"type": "thread.started", "thread_id": "t"},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "no json"}},
                {"type": "turn.completed", "usage": {}},
            ])
            return Proc(0, stream, "")

        with tempfile.TemporaryDirectory() as tmp:
            code, data, _calls = self._dispatch(tmp, run_impl)
        self.assertEqual(code, 1)
        self.assertEqual(data["hole"], "no balanced JSON object in text")

    def test_grok_env_gets_no_codex_home(self) -> None:
        seen: list[dict[str, str]] = []

        def run_impl(cmd, **kwargs):
            seen.append(kwargs["env"])
            return Proc(0, json.dumps(_envelope()), "")

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            env = {k: v for k, v in os.environ.items() if k != "CODEX_HOME"}
            with patch.dict(os.environ, env, clear=True), patch.object(
                dispatch, "grok_bin", return_value="grok"
            ), patch.object(dispatch, "gh_token", return_value=None), patch.object(
                dispatch.subprocess, "run", side_effect=run_impl
            ):
                _run(["--source", "literature", "--brief", "/dev/null", "--out", str(out),
                      "--cwd", str(Path(tmp) / "scratch")])
        self.assertTrue(seen)
        self.assertNotIn("CODEX_HOME", seen[-1])
        self.assertIn("exsource-home-", seen[-1]["HOME"])
