"""The verifier is verified: xlsx_materialize.py then xlsx_verify.py on a
synthetic workbook passes, and a SQLite that lost rows is called short with
ERROR and NEXT lines (TODO row of 2026-10-03: a verifier nobody verified).
"""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]


def run(script, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True)


def materialize(corpus, tmp_path, name="db_small"):
    db = tmp_path / f"{name}.sqlite"
    done = run("xlsx_materialize.py", str(corpus[name]), "--out", str(db))
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == str(db)
    assert "NEXT: python3" in done.stderr and "xlsx_verify.py" in done.stderr
    return db


def test_materialize_then_verify_passes(corpus, tmp_path):
    db = materialize(corpus, tmp_path)
    done = run("xlsx_verify.py", str(corpus["db_small"]), str(db))
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["verdict"] == "ok"
    assert result["cells"]["xlsx_total"] == 105  # header row 5 + 20 rows x 5
    assert result["cells"]["sqlite_total"] == 100  # the header row leaves the data
    assert result["drawings"] == {"xlsx_anchor_count": 0, "sqlite_drawings_rows": 0, "sqlite_per_table": {},
                                  "ratio": None}
    assert done.stderr == ""


def test_a_sqlite_that_lost_rows_is_short(corpus, tmp_path):
    db = materialize(corpus, tmp_path)
    conn = sqlite3.connect(db)
    conn.execute('DELETE FROM "orders" WHERE rowid % 2 = 0')
    conn.commit()
    conn.close()
    done = run("xlsx_verify.py", str(corpus["db_small"]), str(db))
    assert done.returncode == 1
    assert json.loads(done.stdout)["verdict"] == "short"
    assert "ERROR: cells: sqlite holds 50 of 105" in done.stderr
    assert done.stderr.strip().endswith(("until the verdict is ok"))
    assert "NEXT: re-run xlsx_materialize.py" in done.stderr
    # The floor is the caller's to lower, on purpose and visibly.
    assert run("xlsx_verify.py", str(corpus["db_small"]), str(db), "--min-ratio", "0.4").returncode == 0


def test_merged_sheets_forward_fill_so_the_ratio_can_exceed_one(corpus, tmp_path):
    db = materialize(corpus, tmp_path, "structured_small")
    done = run("xlsx_verify.py", str(corpus["structured_small"]), str(db))
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["cells"]["ratio"] > 1.0 and result["verdict"] == "ok"


def test_missing_files_are_refused_with_both_named(tmp_path):
    done = run("xlsx_verify.py", str(tmp_path / "no.xlsx"), str(tmp_path / "no.sqlite"))
    assert done.returncode == 2
    assert done.stderr.count("ERROR: ") == 2 and "NEXT: pass the workbook" in done.stderr


def test_materialize_and_read_refuse_a_missing_workbook(tmp_path):
    for script, args in (("xlsx_materialize.py", ()), ("xlsx_read.py", ()), ("xlsx_to_html.py", ()),
                         ("xlsx_visual.py", ("--out-dir", str(tmp_path)))):
        done = run(script, str(tmp_path / "no.xlsx"), *args)
        assert done.returncode == 2, (script, done.stderr)
        assert "ERROR: workbook not found" in done.stderr and "NEXT: " in done.stderr, script


def test_read_names_the_sheets_when_one_is_misspelled(corpus):
    done = run("xlsx_read.py", str(corpus["multi_sheet"]), "--sheet", "basic")
    assert done.returncode == 2
    assert "ERROR: sheet 'basic' not found; the workbook has ['basic_info', 'master_table', 'rules_sheet']" in done.stderr
    assert "NEXT: pass --sheet" in done.stderr
    ok = run("xlsx_read.py", str(corpus["multi_sheet"]), "--sheet", "basic_info", "--range", "A1:C2")
    assert ok.returncode == 0 and ok.stdout.splitlines()[0].split("\t")[:3] == ["id", "name", "type"]
