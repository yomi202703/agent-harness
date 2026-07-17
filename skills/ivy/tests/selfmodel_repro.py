#!/usr/bin/env python3
# scripts/selfmodel_view.py の repro テスト(実サーバ非依存・gate 内)。
# 使い捨て fixture の self-model ツリー(構造だけ再現・実データ非使用)で selfmodel_view を実射し、
#   1. 実 personal-ops を触らず fixture から週次サマリ / feature / experiment を拾って1枚に焼く
#   2. 焼いた view が rebake(様式 lint = 検証層)を通る ── selfmodel_view は rebake の returncode を伝播する
#   3. data-open が実ファイルの絶対パス(feature は CURRENT.md・experiment は E-*.md)で刺さる
#   4. self-model が空/無くても壊れず「まだ何も無い」面を焼く
#   5. D3: latest-summary.txt 内の会話逐語引用ブロック(blockquote / fenced code)は焼かない
# を固定する。fixture は tmpdir(HOME 直下に作らない ── residue の掟)。
#   使い方: `python3 tests/selfmodel_repro.py`
import os, sys, json, subprocess, tempfile, shutil

IVY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(IVY, "scripts", "selfmodel_view.py")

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
    env = dict(os.environ, IVY_SELFMODEL_POPS=pops, IVY_SELFMODEL_OUT=out)
    r = subprocess.run([sys.executable, SCRIPT], env=env, capture_output=True, text=True)
    html = open(out, encoding="utf-8").read() if os.path.isfile(out) else ""
    return r, html


base = tempfile.mkdtemp(prefix="ivy-selfmodel-repro-")
try:
    # ── fixture self-model(構造だけ・偽データ)──────────────────────
    pops = os.path.join(base, "personal-ops")
    self_dir = os.path.join(pops, "30-reviews", "self-model")

    # weekly サマリ txt(全文表示・逐語引用ブロックは落ちるべき)
    write(os.path.join(self_dir, "weekly", "latest-summary.txt"),
          "FIXTURE_SUMMARY_LEAD の一文。\n\n"
          "> FIXTURE_QUOTED_LINE_SHOULD_DROP\n\n"
          "```\nFIXTURE_FENCED_SHOULD_DROP\n```\n\n"
          "~~~\nFIXTURE_TILDE_FENCED_SHOULD_DROP\n~~~\n\n"
          "    FIXTURE_INDENT_CODE_SHOULD_DROP\n\n"
          "FIXTURE_SUMMARY_TAIL の締め。\n")

    # weekly JSON(2件・falsifier/next_test を内包・feature dir とスラグ一致)
    write(os.path.join(self_dir, "weekly", "2026", "2026-01-02.json"), json.dumps({
        "schema": "self-model-weekly/v1",
        "summary": "unused-here",
        "features": [
            {"id": "fixture-slug-one", "title": "FIXTURE_FEATURE_ONE", "status": "PROVISIONAL",
             "falsifier": "FIXTURE_FALSIFIER_ONE", "next_test": "FIXTURE_NEXTTEST_ONE"},
            {"id": "fixture-slug-two", "title": "FIXTURE_FEATURE_TWO", "status": "HOLD",
             "falsifier": "FIXTURE_FALSIFIER_TWO", "next_test": "FIXTURE_NEXTTEST_TWO"},
        ],
    }))
    # 古い weekly は拾わない(最新1件のみ)
    write(os.path.join(self_dir, "weekly", "2026", "2026-01-01.json"), json.dumps({
        "schema": "self-model-weekly/v1", "summary": "old",
        "features": [{"id": "old-slug", "title": "OLD_FEATURE_SHOULD_NOT_SHOW",
                      "status": "SUPPORTED", "falsifier": "x", "next_test": "y"}],
    }))

    # feature CURRENT.md(data-open 先 ── 片方だけ存在させ fallback も確認)
    current_one = os.path.join(self_dir, "features", "fixture-slug-one", "CURRENT.md")
    write(current_one, "# Fixture feature one\n## Operational definition\n...\n")
    # fixture-slug-two は CURRENT.md 無し → data-open は weekly JSON へ fallback

    # active experiment(見出し1行 + data-open)
    exp = os.path.join(pops, "30-reviews", "coaching", "experiments", "active",
                       "E-20260101-000000-fixture.md")
    write(exp, "# FIXTURE_EXPERIMENT_TITLE\n## Hypothesis\n...\n")
    # done/archived experiment 相当は active/ 配下に無いので拾われない(glob が active のみ)

    weekly_json = os.path.join(self_dir, "weekly", "2026", "2026-01-02.json")
    out = os.path.join(base, "populated", ".ivy", "selfmodel.html")
    r, html = run(pops, out)

    # 1. 焼けて rebake(lint)を通る
    check(r.returncode == 0, f"populated 実射が exit0 でない (code={r.returncode}, err={r.stderr})")
    check(os.path.isfile(out), "selfmodel.html が焼かれていない")
    check(os.path.isfile(out[:-5] + ".strikes.md"), "空 strikes が作られていない")
    check('data-style="editorial"' in html, "editorial 宣言が無い(様式 lint 対象にならない)")

    # 2. fixture の現況が1枚に映る(サマリ全文 / feature status+falsifier+next_test / experiment)
    check("FIXTURE_SUMMARY_LEAD" in html, "週次サマリの本文が view に無い")
    check("FIXTURE_SUMMARY_TAIL" in html, "週次サマリの末尾段落が view に無い")
    check("FIXTURE_FEATURE_ONE" in html, "feature title が view に無い")
    check("PROVISIONAL" in html, "feature status が view に無い")
    check("FIXTURE_FALSIFIER_ONE" in html, "feature の falsifier 1行が view に無い")
    check("FIXTURE_NEXTTEST_ONE" in html, "feature の next_test 1行が view に無い")
    check("FIXTURE_EXPERIMENT_TITLE" in html, "active experiment の見出しが view に無い")

    # 2b. 拾ってはいけない物(古い weekly / 逐語引用ブロック)は出ない
    check("OLD_FEATURE_SHOULD_NOT_SHOW" not in html, "古い weekly を拾ってしまった(最新1件のはず)")
    check("FIXTURE_QUOTED_LINE_SHOULD_DROP" not in html, "blockquote の逐語引用を焼いた(D3 違反)")
    check("FIXTURE_FENCED_SHOULD_DROP" not in html, "``` fenced code の逐語引用を焼いた(D3 違反)")
    check("FIXTURE_TILDE_FENCED_SHOULD_DROP" not in html, "~~~ fenced code の逐語引用を焼いた(D3 違反)")
    check("FIXTURE_INDENT_CODE_SHOULD_DROP" not in html, "indent 型 code block の逐語引用を焼いた(D3 違反)")

    # 3. data-open が実ファイルの絶対パス(feature=CURRENT.md・欠損時は weekly JSON へ・experiment=E-*.md)
    check(f'data-open="{current_one}"' in html, "feature の data-open が CURRENT.md の絶対パスで刺さっていない")
    check(f'data-open="{weekly_json}"' in html, "CURRENT.md 欠損 feature の data-open が weekly JSON へ fallback していない")
    check(f'data-open="{exp}"' in html, "experiment の data-open が E-*.md の絶対パスで刺さっていない")

    # 4. self-model が空でも壊れない(「まだ何も無い」面)
    empty_pops = os.path.join(base, "empty-pops")
    os.makedirs(os.path.join(empty_pops, "30-reviews", "self-model"))
    out2 = os.path.join(base, "empty", ".ivy", "selfmodel.html")
    r2, html2 = run(empty_pops, out2)
    check(r2.returncode == 0, f"空 self-model で exit0 でない (code={r2.returncode}, err={r2.stderr})")
    check("まだ蓄積が無い" in html2, "空でも壊れないが「まだ何も無い」面になっていない")

    # 4b. personal-ops ディレクトリ自体が無くても壊れない
    out3 = os.path.join(base, "missing", ".ivy", "selfmodel.html")
    r3, html3 = run(os.path.join(base, "does-not-exist"), out3)
    check(r3.returncode == 0, f"personal-ops 不在で exit0 でない (code={r3.returncode}, err={r3.stderr})")
    check(os.path.isfile(out3), "personal-ops 不在でも view は焼かれるべき")
finally:
    shutil.rmtree(base, ignore_errors=True)

if fails:
    print("selfmodel_repro: FAILED (%d)" % len(fails))
    sys.exit(1)
print("selfmodel_repro: OK — fixture 収集 / rebake lint 通過 / data-open 絶対パス / 逐語落とし / 空・不在の耐性")
sys.exit(0)
