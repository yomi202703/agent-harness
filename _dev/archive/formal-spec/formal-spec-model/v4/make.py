"""Write Review.tla from ../v3/Review.tla with `kept` allowed after another disposition (KeepLater)
and a history variable for a witness that the owner can then adopt."""
from pathlib import Path

here = Path(__file__).parent
s = (here / "../v3/Review.tla").read_text()


def f(a, b, n=1):
    global s
    assert s.count(a) == n, (a, s.count(a))
    s = s.replace(a, b)


f("ReviewWhenBlocked\n\nNone", "ReviewWhenBlocked, KeepLater\n\nNone")
f("EXTENDS Naturals", "\\* - KeepLater: TRUE when `dispose` takes `kept`, with the owner's words, for a\n"
  "\\*   finding disposed `changed`, `excluded` or `deferred`; FALSE when a\n"
  "\\*   disposition is final.\n"
  "\\* - hist is \"changed\" from such a disposition of a blocking finding until the next review.\n"
  "EXTENDS Naturals")
f("review, latest, adopted, atAdopt\nvars == <<snap, edits, envs, results, review, latest, adopted, atAdopt>>",
  "review, latest, adopted, atAdopt, hist\nvars == <<snap, edits, envs, results, review, latest, adopted, atAdopt, hist>>")
f("Init ==\n", "Init ==\n  /\\ hist = \"none\"\n")
f("UNCHANGED <<snap, edits, envs, results, adopted, atAdopt>>",
  "UNCHANGED <<snap, edits, envs, results, adopted, atAdopt>>\n  /\\ hist' = IF adopted /= None THEN hist ELSE \"none\"")
f("/\\ UNCHANGED <<snap, edits, envs, results, review, adopted, atAdopt>>",
  "/\\ hist' = IF adopted /= None THEN hist ELSE IF latest.blocks /\\ ~latest'.kept THEN \"changed\" ELSE \"none\"\n"
  "  /\\ UNCHANGED <<snap, edits, envs, results, review, adopted, atAdopt>>")
for u in ("<<envs, results, review, latest, adopted, atAdopt>>", "<<snap, edits, latest, adopted, atAdopt>>",
          "<<snap, edits, envs, results, review, latest>>"):
    f("UNCHANGED " + u, "UNCHANGED " + u[:-2] + ", hist>>")
f("Adoptable ==", """KeepAfter ==
  /\\ KeepLater
  /\\ ~latest.open /\\ latest.blocks /\\ ~latest.kept
  /\\ latest' = [latest EXCEPT !.kept = TRUE]
  /\\ UNCHANGED <<snap, edits, envs, results, review, adopted, atAdopt, hist>>

Adoptable ==""")
f("\\/ Dispose \\/ Adopt", "\\/ Dispose \\/ KeepAfter \\/ Adopt")
s = s.rstrip().rstrip("=").rstrip() + """

\\* A witness, violated when a finding disposed `changed` can, once the Spec is
\\* back at its review's snapshot, be `kept` and that snapshot adopted.
NoWayBack == ~(adopted /= None /\\ hist = "changed")
====
"""
(here / "Review.tla").write_text(s)
