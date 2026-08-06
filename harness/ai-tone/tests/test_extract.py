import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

import extract


def test_kana_count_counts_only_kana():
    assert extract.kana_count("あいuえお123漢字") == 4


def test_markdown_units_are_sentences():
    units = extract.extract(FIXTURES / "sample.md")
    texts = [u["text"] for u in units]
    assert "これは説明の文です。" in texts
    assert all(u["kind"] == "md" for u in units)
    assert all(u["addr"].startswith("md:") for u in units)


def test_html_extracts_body_attr_and_js_strings():
    units = extract.extract(FIXTURES / "sample_before.html")
    kinds = {u["kind"] for u in units}
    assert kinds == {"html-body", "html-attr", "js-string"}
    texts = [u["text"] for u in units]
    assert "担当者の処理状況を表示します。" in texts
    assert "一覧の図" in texts
    assert "ログインIDを入力してください" in texts
    assert "受付フォルダから本日分を取り込みました。" in texts
    assert "要確認：登記事項証明書が見当たりません。" in texts


def test_html_resolves_entities():
    units = extract.extract(FIXTURES / "sample_before.html")
    assert any("テスト" in u["text"] for u in units)


def test_js_numeric_literals_are_not_units():
    units = extract.extract(FIXTURES / "sample_before.html")
    assert all(u["text"].strip() != "42" for u in units)


def test_full_extraction_meets_coverage_floor():
    got = extract.analyze(FIXTURES / "sample_before.html")
    assert got["coverage"] >= extract.MIN_COVERAGE
    assert got["extracted_kana"] <= got["total_kana"]


def test_entity_encoded_japanese_is_counted_in_the_denominator():
    """実体参照で書かれた日本語で分母が 0 にならないこと。

    分子は復号後、分母は生ファイル、という比べ方をしていると、実体参照だけで
    書かれた文書は分母 0 になり被覆率が 1.0 に化ける。一番読めていない文書で
    gate が一番甘くなる、という逆立ちを防ぐ。
    """
    src = ("<html><body><p>&#x30C6;&#x30B9;&#x30C8;の"
           "&#x8AAC;&#x660E;&#x3067;&#x3059;&#x3002;</p></body></html>")
    units, extracted = extract.extract_html(src)
    assert extracted > 0
    import html as _h
    assert extract.kana_count(_h.unescape(src)) > 0


def test_empty_string_literal_does_not_desync_the_scan():
    """空文字列で引用符の対応がずれた ac0b6f2 の回帰テスト。

    実データではこの 1 行の欠陥で 4576 仮名のうち 325 しか取れなかった。
    空文字列のあとに続く値が拾えることを直接に固定する。
    """
    src = ('<html><body><script>\n'
           'const D = {"名前": "山田", "役職": "", "判定": "一致", "備考": "確認済み"};\n'
           '</script></body></html>')
    units, _ = extract.extract_html(src)
    texts = [u["text"] for u in units]
    for expected in ("山田", "一致", "確認済み", "名前", "判定", "備考"):
        assert expected in texts, expected


def test_coverage_counts_occurrences_not_unique_strings():
    """繰り返しの多いデータ表を取りこぼしと誤認しないことの回帰テスト。

    同じ値が 3 回出る文書は、1 回しか出ない文書と同じ被覆率になるべき。
    重複除去の後で測ると 1/3 に落ちる。

    文字列は必ず仮名を含むものにすること。KANA_RE は平仮名と片仮名しか
    数えないので、`要確認` のような全部漢字の語を使うと k1 も k3 も 0 になり、
    壊れた実装でも `0 == 0` で通る空振りのテストになる(実際に一度そうなった)。
    """
    S = "確認をお願いします"          # 仮名 6 文字を含む
    assert extract.kana_count(S) > 0   # 空振りの再発をここで止める
    once = '<html><body><script>const A = ["%s"];</script></body></html>' % S
    thrice = ('<html><body><script>const A = ["%s", "%s", "%s"];'
              '</script></body></html>' % (S, S, S))
    u1, k1 = extract.extract_html(once)
    u3, k3 = extract.extract_html(thrice)
    assert len(u1) == len(u3) == 1        # 対応付けに渡る unit は畳まれたまま
    assert k1 == extract.kana_count(S)
    assert k3 == 3 * k1                   # 被覆率の分子は出現数を数える


def test_script_body_is_not_counted_as_body_text():
    """script の中身が本文に混ざらない(html.parser が境界を持つ)。"""
    src = ('<html><body><p>本文です。</p>'
           '<script>const X = "スクリプトの値";</script></body></html>')
    units, _ = extract.extract_html(src)
    body = [u["text"] for u in units if u["kind"] == "html-body"]
    assert "本文です。" in body
    assert all("スクリプトの値" not in t for t in body)


def _run(*argv):
    """CLI をそのまま起動する。argparse の契約を測るので main を通す。"""
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "extract.py"), *argv],
        capture_output=True, text=True)


def test_out_is_required():
    """控えずに走らせられない。

    2026-07-30、`--out` が任意だった頃に第1対を失った。指摘 5 件の数だけが
    台帳に残り、突き合わせる before の実体はどこにも無いまま成果物が上書き
    され、対は永久に採れなくなった。数が残って実体が消える形をここで止める。
    """
    r = _run("run", str(FIXTURES / "sample.md"))
    assert r.returncode != 0
    assert "--out" in r.stderr


def test_out_written_when_given(tmp_path):
    """正の対照。上のテストが「常に落ちる」ので通っていないことを示す。"""
    dest = tmp_path / "before.json"
    r = _run("run", str(FIXTURES / "sample.md"), "--out", str(dest))
    assert r.returncode == 0
    assert json.loads(dest.read_text(encoding="utf-8"))["units"]


def test_below_floor_writes_nothing(tmp_path):
    """床を割ったら控えも残さない。信頼できない unit 列を対の材料にしない。"""
    # 仮名の大半を script の「文字列リテラルでない」位置に置く。js-string 経路は
    # リテラルしか拾わないので、ここは既定の床 0.80 を素で割る。
    src = tmp_path / "js.html"
    src.write_text(
        '<html><body><p>本文です。</p><script>\n// %s\n</script></body></html>'
        % ("かなが山ほど入った註釈です。" * 40), encoding="utf-8")
    dest = tmp_path / "before.json"
    r = _run("run", str(src), "--out", str(dest))
    assert r.returncode == 2
    assert "REFUSED" in r.stderr
    assert not dest.exists()
