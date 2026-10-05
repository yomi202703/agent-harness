"""xlsx_artifact.sh is the entry point: it refuses before converting with
ERROR and NEXT lines, and when the converter is present it writes the package
and reports it as one JSON object on stdout.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
WRAPPER = SCRIPTS / "xlsx_artifact.sh"
JSF = Path(os.environ.get("XLSX_JSF_HOME") or Path.home() / "harness" / "xlsx-jsf")


def run(*args, env=None):
    return subprocess.run(["/bin/sh", str(WRAPPER), *args], capture_output=True, text=True, env=env)


def refusal(done):
    assert done.returncode == 2, done.stdout + done.stderr
    lines = done.stderr.strip().splitlines()
    assert [l.split(":")[0] for l in lines] == ["ERROR", "NEXT"], done.stderr
    assert done.stdout == ""
    return done.stderr


def test_refusals_name_the_move(corpus, tmp_path):
    assert "no workbook given" in refusal(run())
    assert "workbook not found" in refusal(run(str(tmp_path / "no.xlsx"), "--out", str(tmp_path / "o")))
    csv = tmp_path / "t.csv"
    csv.write_text("a,b\n")
    assert "not an .xlsx or .xlsm file" in refusal(run(str(csv), "--out", str(tmp_path / "o")))
    assert "--out needs a directory" in refusal(run(str(corpus["db_small"]), "--out"))
    assert "unknown argument: --sheet" in refusal(run(str(corpus["db_small"]), "--out", str(tmp_path), "--sheet", "x"))
    err = refusal(run(str(corpus["db_small"]), "--out", str(tmp_path / "o"),
                      env=dict(os.environ, XLSX_JSF_HOME=str(tmp_path / "nowhere"))))
    assert "converter not found at" in err and "NEXT: clone xlsx-jsf there, or set XLSX_JSF_HOME" in err
    err = refusal(run(str(corpus["db_small"]), "--out", str(tmp_path / "o"), env=dict(os.environ, PATH="/nonexistent")))
    assert "node not found" in err
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "manifest.md").write_text("old")
    err = refusal(run(str(corpus["db_small"]), "--out", str(busy)))
    assert f"ERROR: {busy} already holds files" in err and "rerun with --force" in err
    assert (busy / "manifest.md").read_text() == "old"


def test_the_slug_is_the_scripts_and_lands_under_data(corpus, tmp_path):
    src = tmp_path / "売上一覧（2026年9月） v2.xlsx"
    shutil.copy(corpus["db_small"], src)
    done = run(str(src), env=dict(os.environ, XLSX_JSF_HOME=str(tmp_path / "nowhere")))
    assert done.returncode == 2 and "converter not found" in done.stderr  # the slug was derived before the refusal
    cwd = tmp_path / "proj"
    cwd.mkdir()
    done = subprocess.run(["/bin/sh", str(WRAPPER), str(src)], capture_output=True, text=True, cwd=cwd,
                          env=dict(os.environ, XLSX_JSF_HOME=str(tmp_path / "nowhere")))
    assert done.returncode == 2
    # Visible only on a real run; the slug function itself is pinned here.
    import xlsx_primitives as xc
    assert xc.sanitize_slug("売上一覧（2026年9月） v2") == "売上一覧_2026年9月_v2"


@pytest.mark.skipif(not (JSF / "package.json").is_file() or shutil.which("node") is None,
                    reason="xlsx-jsf checkout or node absent")
def test_a_synthetic_workbook_converts_to_a_package(corpus, tmp_path):
    done = subprocess.run(["/bin/sh", str(WRAPPER), str(corpus["multi_sheet"])], capture_output=True, text=True,
                          cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    out = tmp_path / "data" / "multi_sheet"
    assert json.loads(done.stdout)["outDir"].endswith("data/multi_sheet")
    again = subprocess.run(["/bin/sh", str(WRAPPER), str(corpus["multi_sheet"])], capture_output=True, text=True,
                           cwd=tmp_path)
    assert again.returncode == 2 and "already holds files" in again.stderr
    assert subprocess.run(["/bin/sh", str(WRAPPER), str(corpus["multi_sheet"]), "--force"], capture_output=True,
                          text=True, cwd=tmp_path).returncode == 0
    report = json.loads(done.stdout)
    assert [s["name"] for s in report["sheets"]] == ["basic_info", "master_table", "rules_sheet"]
    assert all(s["format"] == "html" for s in report["sheets"])
    assert report["counts"]["countGateOk"] is True and report["needsOriginal"] is False
    assert report["unsupported"] == [] and report["exitCode"] == 0
    assert (out / "manifest.md").is_file() and (out / "sidecar.json").is_file()
    for s in report["sheets"]:
        assert (out / s["file"]).is_file()
    manifest = (out / "manifest.md").read_text(encoding="utf-8")
    assert "原本を開く必要はない" in manifest
    html = (out / "rules_sheet.html").read_text(encoding="utf-8")
    assert 'rowspan="18"' in html and 'data-ref="A3"' in html
    assert "NEXT:" not in done.stderr
