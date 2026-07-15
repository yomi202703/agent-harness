#!/usr/bin/env python3
"""xterm.js(VS Code / Cursor と同じ web 端末 widget)を ivy/vendor/xterm/ へ取り込む。

なぜ vendor:
- ivy は no-build(バンドラを持たない)。xterm は prebuilt な UMD 資産(lib/*.js + css)を
  <script> 直読みで動かせる ── vendor/monaco と同じ「ディレクトリを vendor して配信」の作法。
- オフライン完結(CSP/ネット不通でも動く)。ivy-serve の /vendor/xterm/* が配信する。

なぜ ttyd でなく xterm 自前:
- 旧構造は tmux(真実)+ ttyd(別プロセスの web 端末)+ 別オリジン iframe の3層投影。
  iframe の中で ttyd が自前 xterm を回し、固定 220x50 の tmux ジオメトリと実寸がずれて
  折り返し再描画が明滅していた(チカチカ)。xterm を in-page で ivy が所有し、fit で
  tmux を実寸に追従させると Cursor 相当の滑らかさになる。真実は tmux のまま(WS で attach)。

置き場: vendor/xterm/(本体は .gitignore ── 生成状態扱い。version 固定でいつでも再取得)。
再生成: python3 scripts/vendor_xterm.py
取得法: npm pack @xterm/xterm / @xterm/addon-fit / @xterm/addon-webgl /
        @xterm/addon-unicode11 / @xterm/addon-serialize(tarball)→
        package/lib/*.js と package/css/*.css を配信レイアウトへ平坦コピー。
配信レイアウト(/vendor/xterm/ 直下):
  xterm.js  xterm.css  addon-fit.js  addon-webgl.js  addon-unicode11.js  addon-serialize.js
"""
import os, sys, subprocess, tarfile, shutil, glob

# xterm 6.x 系に pin ── UMD lib/xterm.js(window.Terminal を生やす古典レイアウト)。
# addon-fit 0.11 / addon-webgl 0.19 / addon-unicode11 0.9 は xterm 6.x 互換(2026-07-14 実測)。
# 上げる時は lib/*.js が UMD のままか(ESM 単独化していないか)要確認。
# addon-unicode11: Unicode 11 の東アジア幅表を term.unicode へ供給(全角/曖昧幅の桁ズレ是正)。
# addon-serialize: 画面 → ESC 列。リロード復元の checkpoint(IvyTerm の sessionStorage)に使う。
#   0.14.0 は xterm 6.0.0 / addon-fit 0.11.0 と同じ発行(2025-12-22)── 6.x 系の対。
PKGS = {
    "@xterm/xterm":            ("6.0.0",  ["lib/xterm.js"], ["css/xterm.css"]),
    "@xterm/addon-fit":        ("0.11.0", ["lib/addon-fit.js"], []),
    "@xterm/addon-webgl":      ("0.19.0", ["lib/addon-webgl.js"], []),
    "@xterm/addon-unicode11":  ("0.9.0",  ["lib/addon-unicode11.js"], []),
    "@xterm/addon-serialize":  ("0.14.0", ["lib/addon-serialize.js"], []),
}
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(SKILL, "vendor", "xterm")


def main():
    if os.path.isdir(DEST):
        shutil.rmtree(DEST)
    os.makedirs(DEST)
    work = os.path.join(DEST, ".pack")
    os.makedirs(work)
    copied = []
    for pkg, (ver, jsfiles, cssfiles) in PKGS.items():
        print(f"npm pack {pkg}@{ver} …")
        subprocess.run(["npm", "pack", f"{pkg}@{ver}"], cwd=work, check=True)
        tgz = sorted(glob.glob(os.path.join(work, "*.tgz")), key=os.path.getmtime)[-1]
        with tarfile.open(tgz) as t:
            t.extractall(os.path.join(work, "x"))
        base = os.path.join(work, "x", "package")
        for rel in jsfiles + cssfiles:
            src = os.path.join(base, rel)
            if not os.path.isfile(src):
                print(f"missing in tarball: {pkg}:{rel}", file=sys.stderr)
                sys.exit(1)
            dst = os.path.join(DEST, os.path.basename(rel))
            shutil.copy2(src, dst)
            copied.append(os.path.basename(rel))
        shutil.rmtree(os.path.join(work, "x"))
        os.remove(tgz)
    shutil.rmtree(work)
    size_kb = sum(os.path.getsize(os.path.join(DEST, f)) for f in copied) / 1e3
    prov = os.path.join(DEST, "PROVENANCE.md")
    with open(prov, "w") as f:
        f.write("# xterm.js (vendored)\n\n")
        for pkg, (ver, _, _) in PKGS.items():
            f.write(f"- `{pkg}@{ver}`(prebuilt UMD 資産)\n")
        f.write("- 再生成: `python3 scripts/vendor_xterm.py`\n"
                "- 配信: ivy-serve の `/vendor/xterm/*`(SKILL_DIR/vendor/xterm から)\n"
                "- 本体(*.js/*.css)は .gitignore ── version 固定で再取得できる生成状態扱い。\n"
                "- 改変禁止(逐語 vendoring)。翻訳・改造は vendor の外(IvyTerm / ivy-serve)で。\n"
                f"- 取り込み時点: {', '.join(copied)}  ({size_kb:.0f} KB)\n")
    print(f"done: {DEST}  ({', '.join(copied)}, {size_kb:.0f} KB)")


if __name__ == "__main__":
    main()
