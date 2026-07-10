#!/usr/bin/env python3
# PoC: ivy-serve.py の /api/file が Access-Control-Allow-Origin: * を付けて
# HOME 配下の任意ファイル本文を返す ── 被害者ブラウザで開いた悪性サイトが
# cross-origin fetch で SSH 鍵や認証情報を読み出せる(same-origin policy 越え)。
#
# 判定: 悪性 origin (https://evil.example) を名乗った GET に対して
#   (a) 応答に ACAO が付き、その値がその origin の読取を許す (* または反射) かつ
#   (b) 応答 body に秘密ファイルの中身が入っている
# の両方が成り立てば「境界を越えた」= 脆弱 → exit 1。
# 修正後は悪性 origin には ACAO が付かない(またはローカル origin だけ許す)ので exit 0。
#
# 走らせ方: python3 poc_cors_file_read.py
# 未使用高番ポート :8199 に使い捨てサーバを立て、終わったら必ず片付ける。

import os, sys, subprocess, time, json, urllib.request, urllib.error, urllib.parse, socket

PORT = 8199
HERE = os.path.dirname(os.path.abspath(__file__))
SERVE = os.path.join(HERE, "..", "templates", "ivy-serve.py")
IVY_DIR = os.path.join(HERE, "..", ".ivy")   # serve.sh はここに cd する規約
HOME = os.path.expanduser("~")

# 被害者の HOME 配下・.ivy web root の外に置いた「秘密」(SSH 鍵に相当する見立て)
SECRET = "IVY-CORS-POC-SECRET-" + str(os.getpid()) + "-do-not-leak"
secret_path = os.path.join(HOME, ".ivy-cors-poc-secret-%d.txt" % os.getpid())


def port_up(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.2)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def fetch(origin):
    """悪性ページのブラウザ挙動を模す: Origin ヘッダを付けた simple GET。
    (ACAO 値, body 文字列, status) を返す。"""
    url = "http://127.0.0.1:%d/api/file?path=%s" % (PORT, urllib.parse.quote(secret_path))
    req = urllib.request.Request(url, headers={"Origin": origin})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.headers.get("Access-Control-Allow-Origin"), r.read().decode("utf-8"), r.status
    except urllib.error.HTTPError as e:
        return e.headers.get("Access-Control-Allow-Origin"), e.read().decode("utf-8"), e.code


def acao_allows(acao, origin):
    """browser の判定を模す: この ACAO 値でこの origin が応答を読めるか。"""
    if acao is None:
        return False
    return acao == "*" or acao == origin


def main():
    with open(secret_path, "w", encoding="utf-8") as f:
        f.write(SECRET + "\n")

    proc = subprocess.Popen(
        [sys.executable, SERVE, str(PORT)],
        cwd=IVY_DIR,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(50):
            if port_up(PORT):
                break
            time.sleep(0.1)
        else:
            print("SETUP FAIL: server が起動しない", file=sys.stderr)
            return 2

        evil = "https://evil.example"
        local = "http://localhost:%d" % PORT

        acao_evil, body_evil, st_evil = fetch(evil)
        acao_local, _body_local, _st_local = fetch(local)

        try:
            leaked = SECRET in json.loads(body_evil).get("content", "")
        except Exception:
            leaked = False

        evil_can_read = acao_allows(acao_evil, evil) and leaked

        print("== /api/file cross-origin read PoC ==")
        print("secret file       :", secret_path)
        print("evil  Origin      :", evil)
        print("  status          :", st_evil)
        print("  ACAO returned   :", acao_evil)
        print("  secret in body  :", leaked)
        print("  -> evil site can READ arbitrary HOME file:", evil_can_read)
        local_still_ok = acao_allows(acao_local, local)
        print("local Origin      :", local, "ACAO:", acao_local,
              "-> 合法なローカル利用は許可されている:", local_still_ok)

        if not evil_can_read and not local_still_ok:
            print("\nNOTE: 修正は効いたが合法なローカル origin まで壊している(回帰)。", file=sys.stderr)

        if evil_can_read:
            print("\nVULNERABLE: 悪性 origin が same-origin policy を越えて HOME 配下ファイルを読めた。")
            return 1
        print("\nSAFE: 悪性 origin には読取が許可されていない。")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        try:
            os.remove(secret_path)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
