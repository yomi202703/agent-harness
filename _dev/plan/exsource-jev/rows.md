# Phase 2: measure.py and the starting row values

This file holds Phase 2's two long specifications from `_dev/plan/exsource-jev.md`, lifted out
unchanged: `measure.py`'s two commands with the reasoning behind each verdict, and the starting
`query-url` values for every row the phase rewrites. The phase names the CLI, the verdict
vocabulary and what `--apply` does to a row; the derivations live here, because a phase
carrying them sits past grill-plan's 200-line cap (SKILL.md, "Task right-sizing").

## measure.py, in full

- Produces `measure.py`:
  - `measure.py --out <file> [--rows <csv>] [--log-dir <dir>]` — `--log-dir` exists
    because `jevenv.log_call`'s first parameter is a **log** directory — the run directory
    for a run's calls, and at Phase 2 time there is no run: `measure.py` is what decides
    whether the table can support one (**d-ah-20260930-153849**). It
    defaults to `~/.local/state/exsource/measure/<YYYYMMDD>/`, created if absent, and
    `log_call` appends that directory's own `api-calls.jsonl` exactly as it would a run's.
    G2 asks that every jev-browser invocation be recorded, not that every record live in a
    run; `no_foreign_api` reads a run's log and is unaffected, because a measurement is
    not part of any run's evidence. For each **active** `jev` row (a partner
    has a null `query-url` and is never measured; `--rows` may not name one, and does
    exit 2 `PARTNER-NOT-MEASURABLE` if it does), one jev-browser run
    against `query-url.format(q="jev typed decision model", since=<90 days ago>,
    today=<today>)` with `--no-typing --format markdown --max-chars 8000 --max-steps 8
    --max-seconds 60`, under `jevenv.worker_env()`, logged
    via `jevenv.log_call`. There is no session flag and no window flag to pass: every row
    in this table is measured in the same anonymous headless browser a run uses (G17, G20).
    Writes a JSON array of
    `{"id": <row id>, "template": <the url used>, "verdict": <"serves"|"login-wall"|
    "no-results"|"window-ignored"|"error">,
    "status": <jev-browser status>,
    "candidates": <int>, "measured": <YYYY-MM-DD>}`.
    - `login-wall` when `status` is `stuck` **and** the markdown payload matches
      `(?i)log ?in|sign ?in|ログイン`.
    - `no-results` when the run finished and the markdown payload yielded zero candidate
      links after `canon.key` dedup.
    - `serves` when it yielded at least one **and**, for a row whose `query-url` contains
      both `{since}` and `{today}`, the date window is shown to be honoured.
    - `window-ignored` when it is not. **The test carries no threshold and parses no
      dates.** The same query is run twice against two windows that do not overlap in
      time — `since=<120 days ago> today=<110 days ago>` and `since=<20 days ago>
      today=<10 days ago>` — and the candidate URL sets are compared after `canon.key`.
      A post has one publication date, so if the window is being applied it cannot appear
      in both sets: a non-empty intersection is proof the operator was ignored. The one
      way a page can honestly put an item in both is promoted or pinned content, so the
      pair is run **twice** and the verdict is `window-ignored` only when both pairs
      intersect; a single intersecting pair re-runs. This is what replaces reading
      timestamps off a screen, which was how the question was first answered on
      2026-09-23 — usefully, but not to the standard the rest of this plan holds.
    - `error` on any other `status`.
  - `measure.py --apply <file>` — writes each row's measured verdict into `sources.json`:
    `serves` keeps the row `active`; `login-wall` and `no-results` (after `query-url-alt`
    was tried) set `status: "stub"` with
    `skip-reason: "<verdict>, logged-out browsing only (measured <date>)"`.
    A `window-ignored` row keeps `status: "active"` but has its `query-url` rewritten to
    the same template with `+since:{since}+until:{today}` removed and its `date.note`
    extended with `window not honoured, measured <date>`: the row still serves documents,
    it just cannot be trusted to serve them from inside the window, and the window is then
    applied after the fact by the worker's own `published` date, which is where every
    undated route already lands.
    **No row is exempt.** An earlier draft exempted `community-x`, because it was the
    outcome slot's only named instance and a verdict about x.com was an escalation rather
    than a stub. That row is a `stub` before this script runs (G19), so `--apply` never
    measures it and never reaches a verdict about it: every row it does measure is stubbed,
    kept or rewritten exactly as described above, with no special case.

## the per-row values

  `<ITEM>` and `<POINTER>` per row:

  | row | `<ITEM>` | `<POINTER>` |
  |---|---|---|
  | `literature` | papers | a project page or repository |
  | `code-github` | repositories | a release, paper or docs site |
  | `hf` | models or datasets | a paper or repository |
  | `community-reddit` | posts and comment threads | a repository, paper or release |
  | `community-x` | posts and threads | a repository, paper or release |
  | `web-general` | pages | the original announcement |
  | `itch-io` | games or tools | a devlog or repository |
  | `chinese-csdn`, `chinese-juejin`, `chinese-segmentfault`, `chinese-zhihu`, `chinese-wechat-mp` | articles | the repository or paper the article is about |

  `web-chase` is the one partner several actives share (`literature`, `code-github`,
  `itch-io` and the other chase parents), so it cannot take "its parent's" noun — there is
  no single parent. Its `<POINTER>` is the union, written once:
  `a repository, paper, release, model, dataset or official docs page`. Every
  single-parent partner (`community-x-chase`, `community-reddit-chase`) takes its own
  parent's noun from the table above, and
  `api-probe`'s is `Read this page and decide whether the site documents a public API.
  Read only: do not log in, do not post, do not submit a form.`
- Starting `query-url` values. These are **starting values this phase measures**, not
  facts: `measure.py` decides each one and `--apply` records the verdict on the row.

  | row | `query-url` |
  |---|---|
  | `literature` | `https://arxiv.org/search/?searchtype=all&query={q}&start=0` |
  | `code-github` | `https://github.com/search?q={q}&type=repositories&s=updated&o=desc` |
  | `hf` | `https://huggingface.co/models?search={q}&sort=modified` |
  | `community-reddit` | `https://www.reddit.com/search/?q={q}&sort=new&t=year` |
  | `community-x` | `https://x.com/search?q={q}&f=live` |
  | `web-general` | `https://html.duckduckgo.com/html/?q={q}` |
  | `itch-io` | `https://itch.io/search?q={q}` |
  | `chinese-csdn` | `https://so.csdn.net/so/search?q={q}&t=blog` |
  | `chinese-juejin` | `https://juejin.cn/search?query={q}` |
  | `chinese-segmentfault` | `https://segmentfault.com/search?q={q}` |
  | `chinese-zhihu` | `https://www.zhihu.com/search?type=content&q={q}` |
  | `chinese-wechat-mp` | `https://weixin.sogou.com/weixin?type=2&query={q}` |

  `community-reddit` is `www`, **not** `old.reddit.com`: `d-ah-20260916-007` measured the
  latter on 2026-09-16 as "old.reddit.com 302 to `/login/?reason=lor2`". The same probe
  called the `www` thread HTML "a 200 that is an 8 KB client-rendered shell with no body" —
  but that was a raw HTTP fetch, and jev-browser drives real Chromium, which renders that
  shell. Which holds for a browser is what this phase settles.
