#!/usr/bin/env python3
"""ai-tone の house 辞書: 規則を当てて指摘を出す。規則は由来を持つ。

    rules.py run <units.json> [--out flags.json]

規則は 3 系統ある。どれも同じ 3 列(hit / false_positive / miss)で採点される
が、由来が混ざると「辞書が育っているか」が読めなくなるので `origin` で分ける。

- origin="owner"    owner 自身の house 規則。R001 / R002 の 2 件。宣言していた
                    global CLAUDE.md の `## Output style` は 2026-08-07 に退役し、
                    以後この file が唯一の在処。
- origin="external" 他人の判断をそのまま流用したもの。`source` に出所を書く。
- origin="type"     他人が英語で書いた型を、日本語の表層形に起こしたもの。訳では
                    ない ── 英語の語に付いている証拠は訳した語には移らないので、
                    表層形はこちらで書き、下書きと対照で発火を確かめてから入れた。

外部由来を入れたのは owner の裁定(2026-07-31、_dev/decisions.md)。それ以前は
「96 パターンを owner の実物 5 本に当てて 0 件だった」を理由に持ち込まない方針
だったが、その 0 件は owner が手で直した後の完成品に対する測定であり、規則が
外れていることと owner が既に症状を消していたことを区別できていなかった。

移植できなかった上流規則がある(ブロックの隣接や形態素解析を要するもの)。
何を落としたかは _dev/decisions.md に列挙する。落とした規則は「当たらなかった」
のではなく「当てていない」ので、0 件の意味が変わる。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract  # noqa: E402  (自分の隣を先に見せてから取り込む)

# kind 語彙は取り出し層が持つ。ここで書き写さないのは、両方が独立に同じ 4 語を
# 持っていると extract 側に 5 つ目が増えた時に追従せず、`kinds: ALL_KINDS` と
# 書いて「全 kind に効く」と宣言した規則がその kind を素通りするため。
ALL_KINDS = list(extract.KINDS)

OWNER_RULES = [
    {
        "id": "R001",
        "origin": "owner",
        "source": "owner house rule (was global CLAUDE.md ## Output style, retired 2026-08-07)",
        "kinds": ["md"],
        "pattern": r"\*\*[^*\n]+\*\*",
        "note": "`**` の太字強調。owner の house 規則で、宣言していた global "
                "CLAUDE.md の節は 2026-08-07 に退役し、この hook が唯一の在処。"
                "markdown の記法なので HTML では出現しない。",
    },
    {
        "id": "R002",
        "origin": "owner",
        "source": "owner house rule (was global CLAUDE.md ## Output style, retired 2026-08-07)",
        "kinds": ALL_KINDS,
        "pattern": "—",
        "note": "em dash。owner の house 規則で、宣言していた global CLAUDE.md の節は "
                "2026-08-07 に退役し、この hook が唯一の在処。"
                "記法ではなく文字なので、どの形式でも出る。",
    },
]

# 外部由来の出所。commit を含めるのは、上流が語を足した時に「いつの版を流用した
# のか」が指せないと、false_positive を上流に返せなくなるため。
UPSTREAM = "textlint-ja/textlint-rule-preset-ai-writing@45bb648"

# 上流が 1 本の規則の中に配列で持っているものを、こちらは 1 パターン 1 規則に
# 割る。3 列は規則ごとに付くので、まとめると「どの語が効いたか」が消える。
# (id, 上流の規則名, 分類, 正規表現, 覚え書き)
_EXTERNAL = [
    # -- no-ai-hype-expressions: 絶対性と完全性 ---------------------------
    ("E001", "no-ai-hype-expressions", "誇張/絶対性", r"革命的な", "具体的な改善点で書けないか"),
    ("E002", "no-ai-hype-expressions", "誇張/絶対性", r"ゲームチェンジャー", "具体的な変化で書けないか"),
    ("E003", "no-ai-hype-expressions", "誇張/絶対性", r"世界初の", "事実に基づいた表現にできないか"),
    ("E004", "no-ai-hype-expressions", "誇張/絶対性", r"究極の", "控えめな表現にできないか"),
    ("E005", "no-ai-hype-expressions", "誇張/絶対性", r"完全に", "断定を弱められないか"),
    ("E006", "no-ai-hype-expressions", "誇張/絶対性", r"完璧な", "具体的な利点で書けないか"),
    ("E007", "no-ai-hype-expressions", "誇張/絶対性", r"最高の", "客観的な評価にできないか"),
    ("E008", "no-ai-hype-expressions", "誇張/絶対性", r"最先端の", "具体的な技術的特徴で書けないか"),
    ("E009", "no-ai-hype-expressions", "誇張/絶対性", r"大幅に", "数値や割合で書けないか"),
    # -- no-ai-hype-expressions: 抽象的・感覚的 ---------------------------
    ("E010", "no-ai-hype-expressions", "誇張/抽象", r"魔法のように", "具体的な仕組みで書けないか"),
    ("E011", "no-ai-hype-expressions", "誇張/抽象", r"奇跡的な", "具体的な成果で書けないか"),
    ("E012", "no-ai-hype-expressions", "誇張/抽象", r"驚異的な", "数値や事実で書けないか"),
    ("E013", "no-ai-hype-expressions", "誇張/抽象", r"可能性を解き放つ", "具体的な利益で書けないか"),
    ("E014", "no-ai-hype-expressions", "誇張/抽象", r"潜在能力を引き出す", "具体的な効果で書けないか"),
    ("E015", "no-ai-hype-expressions", "誇張/抽象", r"民主化する", "「利用しやすくする」等にできないか"),
    ("E016", "no-ai-hype-expressions", "誇張/抽象", r"スーパーチャージ", "具体的な改善内容で書けないか"),
    ("E017", "no-ai-hype-expressions", "誇張/抽象", r"驚嘆させ", "客観的な評価にできないか"),
    # -- no-ai-hype-expressions: 権威的・予言的 ---------------------------
    ("E018", "no-ai-hype-expressions", "誇張/予言", r"業界を再定義", "具体的な変化で書けないか"),
    ("E019", "no-ai-hype-expressions", "誇張/予言", r"未来を変える", "具体的な改善点で書けないか"),
    ("E020", "no-ai-hype-expressions", "誇張/予言", r"パラダイムシフト", "具体的な変化で書けないか"),
    ("E021", "no-ai-hype-expressions", "誇張/予言", r"不可避の", "「可能性が高い」等にできないか"),
    ("E022", "no-ai-hype-expressions", "誇張/予言", r"新たな基準を設定", "具体的な改善内容で書けないか"),
    ("E023", "no-ai-hype-expressions", "誇張/予言", r"次世代の", "具体的な技術的進歩で書けないか"),
    ("E024", "no-ai-hype-expressions", "誇張/予言", r"フロンティアを開拓", "具体的な取り組みで書けないか"),
    ("E025", "no-ai-hype-expressions", "誇張/予言", r"根本的に変革", "具体的な変化で書けないか"),
    # -- ai-tech-writing-guideline: 簡潔性 --------------------------------
    ("E026", "ai-tech-writing-guideline", "簡潔性", r"まず最初に", "「まず」か「最初に」"),
    ("E027", "ai-tech-writing-guideline", "簡潔性", r"あらかじめ予測", "「予測」"),
    ("E028", "ai-tech-writing-guideline", "簡潔性", r"することができます", "「できます」か「します」"),
    ("E029", "ai-tech-writing-guideline", "簡潔性", r"する必要があります", "「してください」か「します」"),
    ("E030", "ai-tech-writing-guideline", "簡潔性", r"言うまでもなく", "前置きを落として核心から"),
    # -- ai-tech-writing-guideline: 明確性(態) ----------------------------
    ("E031", "ai-tech-writing-guideline", "明確性", r"が行われ(て|る|ます)", "能動態の具体的な動詞に"),
    ("E032", "ai-tech-writing-guideline", "明確性", r"の変更を行", "「を変更する」"),
    ("E033", "ai-tech-writing-guideline", "明確性", r"の実装を実施", "「を実装する」"),
    # 上流の [実行処理実施] は文字クラス(この 6 文字のいずれか 1 字)。誤記に
    # 見えるが、直すと上流と別の規則になる。移植は原文のまま、判断は 3 列に任せる。
    ("E034", "ai-tech-writing-guideline", "明確性", r"によって[実行処理実施]され", "能動態に"),
    ("E035", "ai-tech-writing-guideline", "明確性", r"がシステムによって実行される", "能動態に"),
    ("E036", "ai-tech-writing-guideline", "明確性", r"によって実行され", "能動態に"),
    # -- ai-tech-writing-guideline: 具体性 --------------------------------
    ("E037", "ai-tech-writing-guideline", "具体性", r"高速な(?:パフォーマンス|処理|動作)", "数値基準を出せないか"),
    ("E038", "ai-tech-writing-guideline", "具体性", r"大幅に(?:向上|改善|削減)", "数値や割合を出せないか"),
    ("E039", "ai-tech-writing-guideline", "具体性", r"効率的な", "何に対してどう効率的か"),
    ("E040", "ai-tech-writing-guideline", "具体性", r"適切な", "何を基準に適切か"),
    ("E041", "ai-tech-writing-guideline", "具体性", r"必要に応じて", "どういう状況で必要か"),
    # -- ai-tech-writing-guideline: 一貫性 --------------------------------
    ("E042", "ai-tech-writing-guideline", "一貫性",
     r"(ユーザー.*?(?:クライアント|顧客))|(?:(?:クライアント|顧客).*?ユーザー)", "同一対象の用語が混在"),
    ("E043", "ai-tech-writing-guideline", "一貫性",
     r"(設定画面.*?(?:設定ページ|環境設定))|(?:(?:設定ページ|環境設定).*?設定画面)", "機能名称の表記揺れ"),
    # -- ai-tech-writing-guideline: 構造化 --------------------------------
    ("E044", "ai-tech-writing-guideline", "構造化", r"また、.*?また、", "接続表現の重複"),
    ("E045", "ai-tech-writing-guideline", "構造化",
     r"(?:第一に|まず).*?(?:第二に|次に).*?(?:第三に|最後に)", "番号付きリストか見出しに"),
]

# 上流が「絵文字 + 太字」で数えている絵文字。no-ai-emphasis-patterns の一覧。
_EMPHASIS_EMOJI = "ℹ️|🔍|✅|❌|⚠️|💡|📝|📋|📌|🔗|🎯|🚀|⭐|✨|💯|🔥|📊|📈"

# 上流が「機械的な情報系プレフィックス」として太字と組で数えている語。
_INFO_PREFIX = ("注意|重要|ポイント|メモ|参考|補足|確認|チェック|推奨|おすすめ|"
                "検出される例|推奨される表現|良い例|悪い例|例|サンプル|使用例|設定例")

# 上流が「派手な絵文字」として箇条書きの中で数えているもの。no-ai-list-formatting。
_FLASHY_EMOJI = ("✅|❌|⭐|✨|💯|⚠️|❗|❓|💥|🔥|⚡|💪|🚀|💡|🤔|💭|🧠|🎯|📈|📊|🏆|"
                 "👍|👎|😊|😎|🎉|🌟|📝|📋|✏️|🖊️|💼")

# 箇条書きの行頭。上流は ListItem ノードで見ているが、こちらの unit は行なので
# 行頭の記号で代用する。同じ物ではない ── 折り返した 2 行目は捕まえられない。
_BULLET = r"^[ \t]*(?:[-*+]|\d+[.)])\s+"

_EXTERNAL_MD = [
    ("E046", "no-ai-emphasis-patterns", "強調",
     r"(?:%s)\s*\*\*[^*]+\*\*" % _EMPHASIS_EMOJI, "絵文字と太字の組み合わせ"),
    ("E047", "no-ai-emphasis-patterns", "強調",
     r"\*\*(?:%s)(?:[：:].*?)?\*\*" % _INFO_PREFIX, "太字の情報プレフィックス"),
    ("E048", "no-ai-emphasis-patterns", "強調",
     r"^#{1,6}\s.*?(\*\*|__).+?\1", "見出し内の太字は冗長"),
    ("E049", "no-ai-list-formatting", "箇条書き",
     _BULLET + r"\*\*[^*]+\*\*(?:\s*[:：]|\s+[-—–](?=\s))", "箇条書きの太字 + 区切り"),
    ("E050", "no-ai-list-formatting", "箇条書き",
     _BULLET + r".*?(?:%s)" % _FLASHY_EMOJI, "箇条書きの中の派手な絵文字"),
]


def _external(table, kinds):
    out = []
    for rid, upstream, category, pattern, hint in table:
        out.append({
            "id": rid,
            "origin": "external",
            "source": "%s %s" % (UPSTREAM, upstream),
            "kinds": list(kinds),
            "pattern": pattern,
            "note": "%s。%s。外部由来(%s)。" % (category, hint, upstream),
        })
    return out


# 型のみの由来。英語の一覧をそのまま訳すと、英語の語に付いている証拠が訳語には
# 移らず、日本語側では一度も測っていない規則ができる。移せるのは語ではなく型の
# 方なので、表層形はこちらで書いた。出所は「どの型か」までしか遡れない。
TYPE_UPSTREAM = "blader/humanizer@523374d (Wikipedia: Signs of AI writing)"

# 全て 2 つの検体で発火を確かめてから入れた。下書き(rationale の控え 3 本と
# 作業報告書の下書き 2 本)と、合成した対照。対照でしか発火しない型も入れて
# あるが、それは「まだ出ていない」であって「当たらない」ではない ── 対照で
# 生きていることは確かめてあるので、0 件を綺麗さの表示として読んでよい。
# (id, 上流の節, 型の名, 正規表現, 下書きで発火したか)
_TYPES = [
    ("T001", "§9", "否定の対句",
     r"(だけで|のみで)は(なく|ない)|ではなく、|単なる[^。]{0,12}ではな", True),
    ("T002", "§10", "三点並列",
     r"[^、。]{2,16}、[^、。]{2,16}、[^、。]{2,16}(です|ます|である|だ)。", True),
    ("T003", "§3", "分詞の後付け分析",
     r"(を示して|を反映して|を象徴して|に寄与して|を強調して|につながって)(いる|います)", False),
    ("T004", "§5", "曖昧な帰属",
     r"(専門家|関係者|業界|一般)(は|に|で)[^。]{0,12}(言われ|指摘され|されて)"
     r"|と言われて(いる|います)", False),
    ("T005", "§1", "重要性の水増し",
     r"重要な役割を果た|[のな]象徴(で|と)|大きな(一歩|前進|転換点)|画期的な", False),
    ("T006", "§25", "空虚な肯定的結語",
     r"(期待され|注目され)(ます|る)|今後の(展開|発展|活躍)|さらなる(向上|発展)", False),
    ("T007", "§24", "hedge の重ね",
     r"(可能性が|かもしれ|と思われ|と考えられ)[^。]{0,24}"
     r"(可能性が|かもしれ|と思われ|と考えられ)", False),
    ("T008", "§27", "権威めいた前置き",
     r"本質的には|突き詰める|本当に(重要|大事)なのは|核心は", False),
    ("T009", "§22", "追従的な口調",
     r"(素晴らしい|鋭い|良い)(ご)?(指摘|質問|観点)|おっしゃる通り|ご指摘の通り", False),
    ("T010", "§28", "予告の signposting",
     r"(本(章|節|セクション)|ここ|以下)では、?[^。]{0,24}(説明し|解説し|見ていき|述べ)ます",
     False),
]


def _types(table, kinds):
    out = []
    for rid, section, name, pattern, in_draft in table:
        out.append({
            "id": rid,
            "origin": "type",
            "source": "%s %s" % (TYPE_UPSTREAM, section),
            "kinds": list(kinds),
            "pattern": pattern,
            "note": "%s。型のみ由来(%s)、表層形は house で書いた。%s。"
                    % (name, section,
                       "下書きで発火実績あり" if in_draft else "対照でのみ発火"),
        })
    return out


# 順序は変えない。R001 / R002 が先頭にいることに依存している検査がある。
RULES = (OWNER_RULES
         + _external(_EXTERNAL, ALL_KINDS)
         + _external(_EXTERNAL_MD, ["md"])
         + _types(_TYPES, ALL_KINDS))


def flag(units, rules=RULES):
    """unit 列に辞書を当てて指摘を返す。1 unit が複数の規則に当たることもある。"""
    out = []
    for r in rules:
        pat = re.compile(r["pattern"])
        for u in units:
            if u["kind"] not in r["kinds"]:
                continue
            for m in pat.finditer(u["text"]):
                out.append({
                    "rule": r["id"],
                    "origin": r["origin"],
                    "source": r["source"],
                    "addr": u["addr"],
                    "kind": u["kind"],
                    "text": u["text"],
                    "match": m.group(0),
                    "note": r["note"],
                })
    return out


def by_origin(items):
    """由来ごとの件数。混ぜて数えると辞書が育っているのか読めなくなる。"""
    out = {}
    for it in items:
        out[it["origin"]] = out.get(it["origin"], 0) + 1
    return out


def cmd_run(args):
    units = json.loads(Path(args.units).read_text(encoding="utf-8"))["units"]
    got = flag(units)
    print("rules    : %d  %s" % (len(RULES), by_origin(RULES)))
    print("flags    : %d  %s" % (len(got), by_origin(got)))
    for f in got:
        print("  [%s/%s] %s  %s" % (f["rule"], f["origin"], f["addr"], f["match"]))
    if args.out:
        Path(args.out).write_text(
            json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        print("wrote    : %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="apply the house dictionary to units")
    r.add_argument("units")
    r.add_argument("--out", default=None)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
