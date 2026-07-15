#!/usr/bin/env python3
"""Monaco Editor(VS Code のエディタ widget)を ivy/vendor/monaco/vs へ取り込む。

なぜ vendor:
- ivy は no-build(バンドラを持たない)。Monaco は prebuilt な AMD 資産(min/vs)を
  loader.js 直読みで動かせる ── ade/vendor と同じ「ディレクトリを vendor して配信」の作法に乗る。
- オフライン完結(CSP/ネット不通でも動く)。ivy-serve の /vendor/monaco/* が配信する。

置き場: vendor/monaco/vs(本体は .gitignore ── 生成状態扱い。version 固定でいつでも再取得できる)。
再生成: python3 scripts/vendor_monaco.py [version]
取得法: npm pack monaco-editor@<ver>(tarball)→ package/min/vs を丸ごとコピー。npm 不要の
        環境向けに、失敗したら jsdelivr から min/vs を辿るフォールバックは持たない(npm を前提にする)。
"""
import os, sys, subprocess, tarfile, shutil, glob

# 0.52.2 に pin ── 古典 AMD min/vs レイアウト(loader.js / editor/editor.main.js /
# base/worker/workerMain.js)を持つ最終系。0.53+ は min を ESM/ハッシュ資産へ刷新し
# no-build の AMD loader 経路と噛み合わない(2026-07-13 実測)。上げる時はレイアウト要再確認。
VERSION = sys.argv[1] if len(sys.argv) > 1 else "0.52.2"
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(SKILL, "vendor", "monaco")
VS_DEST = os.path.join(DEST, "vs")


def main():
    os.makedirs(DEST, exist_ok=True)
    work = os.path.join(DEST, ".pack")
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)
    print(f"npm pack monaco-editor@{VERSION} …")
    # npm pack は cwd に <name>-<ver>.tgz を落とす
    subprocess.run(["npm", "pack", f"monaco-editor@{VERSION}"], cwd=work, check=True)
    tgz = glob.glob(os.path.join(work, "monaco-editor-*.tgz"))
    if not tgz:
        print("tarball not found", file=sys.stderr)
        sys.exit(1)
    with tarfile.open(tgz[0]) as t:
        t.extractall(work)
    src_vs = os.path.join(work, "package", "min", "vs")
    if not os.path.isdir(src_vs):
        print(f"min/vs not in tarball: {src_vs}", file=sys.stderr)
        sys.exit(1)
    if os.path.isdir(VS_DEST):
        shutil.rmtree(VS_DEST)
    shutil.copytree(src_vs, VS_DEST)
    shutil.rmtree(work)
    n = sum(len(f) for _, _, f in os.walk(VS_DEST))
    size_mb = sum(os.path.getsize(os.path.join(dp, f))
                  for dp, _, fs in os.walk(VS_DEST) for f in fs) / 1e6
    prov = os.path.join(DEST, "PROVENANCE.md")
    with open(prov, "w") as f:
        f.write(f"# Monaco Editor (vendored)\n\n"
                f"- source: npm `monaco-editor@{VERSION}` の `min/vs`(prebuilt AMD 資産)\n"
                f"- 再生成: `python3 scripts/vendor_monaco.py {VERSION}`\n"
                f"- 配信: ivy-serve の `/vendor/monaco/*`(SKILL_DIR/vendor/monaco から)\n"
                f"- 本体(vs/)は .gitignore ── version 固定で再取得できる生成状態扱い。\n"
                f"- 改変禁止(逐語 vendoring)。翻訳・改造は vendor の外(ade-screen 側)で。\n"
                f"- 取り込み時点: {n} files / {size_mb:.1f} MB\n")
    print(f"done: {VS_DEST}  ({n} files, {size_mb:.1f} MB)")
    print(f"provenance: {prov}")


if __name__ == "__main__":
    main()
