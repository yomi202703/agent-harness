#!/usr/bin/env python3
# scripts/stream_view.py の repro テスト(実サーバ非依存・gate 内)。
# 使い捨て fixture の personal-ops ツリー(構造だけ再現・実データ非使用)で stream_view を実射し、
#   1. 実 personal-ops を触らず fixture から idea/task/review を拾って1枚に焼く
#   2. 焼いた view が rebake(様式 lint = 検証層)を通る ── stream_view は rebake の returncode を伝播する
#   3. data-open が実ファイルの絶対パスで刺さる(クリックで元へ飛べる)
#   4. personal-ops が空/無くても壊れず「まだ何も無い」面を焼く
# を固定する。fixture は tmpdir(HOME 直下に作らない ── residue の掟)。
#   使い方: `python3 tests/stream_view_repro.py`
import os, sys, json, subprocess, tempfile, shutil

IVY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(IVY, "scripts", "stream_view.py")

fails = []
def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def run(pops, out):
    env = dict(os.environ, IVY_STREAM_POPS=pops, IVY_STREAM_OUT=out)
    r = subprocess.run([sys.executable, SCRIPT], env=env, capture_output=True, text=True)
    html = open(out, encoding="utf-8").read() if os.path.isfile(out) else ""
    return r, html


base = tempfile.mkdtemp(prefix="ivy-stream-repro-")
try:
    # ── fixture personal-ops(構造だけ・偽データ)──────────────────────
    pops = os.path.join(base, "personal-ops")
    # active idea capsule(meta.json + NEXT.md)
    idea = os.path.join(pops, "10-ideas", "active", "I-20260101-000000-abc123-fixture")
    write(os.path.join(idea, "meta.json"), json.dumps(
        {"id": "I-20260101-000000-abc123", "kind": "idea", "state": "active",
         "title": "FIXTURE_IDEA_TITLE"}))
    next_md = os.path.join(idea, "NEXT.md")
    write(next_md, "# Next\n\nFIXTURE_NEXT_LINE を一回試す。\n")
    # parked idea は拾わない(active のみ)
    write(os.path.join(pops, "10-ideas", "parked", "I-20260101-000001-def456-parked",
                       "meta.json"),
          json.dumps({"id": "I-x", "state": "parked", "title": "PARKED_SHOULD_NOT_SHOW"}))
    # waiting task(project 配下)
    task = os.path.join(pops, "20-work", "projects", "active",
                        "P-20260101-000000-proj01-slugword", "tasks", "waiting",
                        "T-20260101-000000-tsk001.json")
    write(task, json.dumps(
        {"id": "T-1", "kind": "task", "state": "waiting", "project": "P-20260101-000000-proj01",
         "action": "FIXTURE_TASK_ACTION", "done_when": "FIXTURE_DONE_WHEN"}))
    # done task は拾わない(open/waiting のみ)
    write(os.path.join(pops, "20-work", "projects", "active",
                       "P-20260101-000000-proj01-slugword", "tasks", "done",
                       "T-20260101-000000-tsk099.json"),
          json.dumps({"id": "T-9", "state": "done", "action": "DONE_SHOULD_NOT_SHOW"}))
    # daily review(集計行)
    review = os.path.join(pops, "30-reviews", "daily", "2026", "01", "02", "EVIDENCE.md")
    write(review, "# Evidence for 2026-01-02\n\n## Observed\n\n- FIXTURE_OBSERVED_COUNT 42\n\n"
                  "## Questions for reconstruction\n\n_placeholder line should be dropped_\n")

    out = os.path.join(base, "populated", ".ivy", "stream.html")
    r, html = run(pops, out)

    # 1. 焼けて rebake(lint)を通る
    check(r.returncode == 0, f"populated 実射が exit0 でない (code={r.returncode}, err={r.stderr})")
    check(os.path.isfile(out), "stream.html が焼かれていない")
    check(os.path.isfile(out[:-5] + ".strikes.md"), "空 strikes が作られていない")
    check('data-style="editorial"' in html, "editorial 宣言が無い(様式 lint 対象にならない)")

    # 2. fixture の現況が1枚に映る(active idea / waiting task / review 集計)
    check("FIXTURE_IDEA_TITLE" in html, "active idea title が view に無い")
    check("FIXTURE_NEXT_LINE" in html, "NEXT の1行が view に無い")
    check("FIXTURE_TASK_ACTION" in html, "waiting task の action が view に無い")
    check("FIXTURE_DONE_WHEN" in html, "task の done_when が view に無い")
    check("FIXTURE_OBSERVED_COUNT 42" in html, "review の集計行が view に無い")

    # 2b. 拾ってはいけない物(parked idea / done task / placeholder)は出ない
    check("PARKED_SHOULD_NOT_SHOW" not in html, "parked idea を拾ってしまった(active のみのはず)")
    check("DONE_SHOULD_NOT_SHOW" not in html, "done task を拾ってしまった(open/waiting のみのはず)")
    check("placeholder line should be dropped" not in html, "review の placeholder 案内行を焼いた")

    # 3. data-open が実ファイルの絶対パス
    check(f'data-open="{next_md}"' in html, "idea の data-open が NEXT.md の絶対パスで刺さっていない")
    check(f'data-open="{task}"' in html, "task の data-open が JSON の絶対パスで刺さっていない")
    check(f'data-open="{review}"' in html, "review の data-open が EVIDENCE.md の絶対パスで刺さっていない")

    # 4. personal-ops が空でも壊れない(「まだ何も無い」面)
    empty_pops = os.path.join(base, "empty-pops")
    os.makedirs(empty_pops)
    out2 = os.path.join(base, "empty", ".ivy", "stream.html")
    r2, html2 = run(empty_pops, out2)
    check(r2.returncode == 0, f"空 personal-ops で exit0 でない (code={r2.returncode}, err={r2.stderr})")
    check("まだ現況が無い" in html2, "空でも壊れないが「まだ何も無い」面になっていない")

    # 4b. personal-ops ディレクトリ自体が無くても壊れない
    out3 = os.path.join(base, "missing", ".ivy", "stream.html")
    r3, html3 = run(os.path.join(base, "does-not-exist"), out3)
    check(r3.returncode == 0, f"personal-ops 不在で exit0 でない (code={r3.returncode}, err={r3.stderr})")
    check(os.path.isfile(out3), "personal-ops 不在でも view は焼かれるべき")
finally:
    shutil.rmtree(base, ignore_errors=True)

if fails:
    print("stream_view_repro: FAILED (%d)" % len(fails))
    sys.exit(1)
print("stream_view_repro: OK — fixture 収集 / rebake lint 通過 / data-open 絶対パス / 空・不在の耐性")
sys.exit(0)
