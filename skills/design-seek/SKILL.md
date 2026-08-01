---
name: design-seek
description: >-
  Find real, existing designs worth borrowing from for a specific job, then go and look at them
  properly. Covers both axes: the visual one (landing pages, marketing sites, editorial, type and
  colour) and the UX one (flows, screen order, patterns, what research says). Fires on wants like
  "find good examples of X", "what do good SaaS landing pages do", "any reference for this
  onboarding", "デザイン探して", "参考サイト", or by name. Not a design generator - it returns
  references and a brief, and hands over to hallmark when something is actually being built. Not
  for a URL the owner already has and just wants analysed; that is step 5 alone.
---

# design-seek

Design searching fails by collecting pretty things nobody can use, because "good" was never defined for the job. Define the job first, search with that definition as the filter, stop so the owner picks, and spend real effort only on what was chosen.

## Invariants

Resolve the skill root before any command, because the session's working directory is the owner's project, not this directory:

    ROOT=$(python3 -c "import os,pathlib;print(pathlib.Path(os.path.realpath(os.path.expanduser('~/.claude/skills/design-seek/SKILL.md'))).parents[2])")

Every path below is written against `$ROOT`, the agent-harness checkout this skill is linked out of. Shell state does not survive between calls, so re-derive it in each command that needs it.

Say what you actually read. A source you did not open is not a source you searched, and a measurement you did not take is not a measurement. Write 見えず for anything that did not load, was refused, or was too heavy to render: a guessed number feeds a brief that looks equally confident either way.

Before calling any source unreachable, ask its own machine-readable surfaces: `/robots.txt`, `/sitemap.xml`, `/feed`, `/rss.xml`. A front page that refuses every fetcher usually sits beside a feed that refuses none, and robots.txt states what the site wants read. Reachability is a property of the pairing, not of the site.

The source table, the tiers, and what each fetcher can and cannot reach live in agent-harness `skills/hallmark/references/sources.md`. Open it at step 3, and update it whenever `probe` disagrees with it.

## Step 1 - settle the job before searching

Ask up to five questions, one per message, and stop as soon as the answers are enough:

1. What surface is this? (landing page / app screen / dashboard / document / storefront)
2. Who looks at it, and what do they decide? This is where "good" comes from: a page that has to win trust from a procurement lead is not the page that has to convert a curious developer.
3. What must it avoid, and what is fixed? (brand, existing stack, a look the owner is sick of)
4. Which axis: visual, UX, or both?
5. Japanese-market or not? This decides whether the JP feeds carry the run.

Then write, and show, three lines: the acceptance criteria. Everything downstream is judged against those three lines and nothing else. If you cannot write them, ask one more question rather than searching on a guess.

Skip this step only when the owner stated the job in the same breath as the request.

## Step 2 - read the ledger first

    grep -i -e "<term>" ~/design-log/index.md

Hits join the candidate sheet labelled `ledger`. Zero hits, or no such directory, is a normal result: the ledger is created at step 7 and only pays off once fed.

## Step 3 - search, by tier

Tier A, machine-readable, stdlib only, no key:

    python3 "$ROOT/design/sources.py" arena "landing page"     # Are.na channels -> live site URLs
    python3 "$ROOT/design/sources.py" feed landbook --limit 20 # the strongest filtering here
    python3 "$ROOT/design/sources.py" feed pageflows           # UX: real flows, screen by screen
    python3 "$ROOT/design/sources.py" feed all --limit 10      # every tier-A feed at once

Query Are.na with a broad noun (`landing page`, `onboarding`, `editorial`, `portfolio`), not the whole brief: it matches channel titles, so `saas landing page` finds nothing while `landing page` finds a 254-block channel. Records carry `kind`: `site` can be opened at step 5, `image` cannot, and an image is still a real reference on the UX axis as long as you say which it is.

For Japanese work, `feed muuuuu` is the highest-yield single call here: its items carry tags in the vocabulary the brief already uses. Match the brief's words to those tags before widening.

Tier A covers sites and landing pages. When the surface is an app, a tool, or an editor, run one Are.na query to check, then go to tier B and to live web apps that can be opened and measured, which are worth more than any gallery because step 5 can run on them.

Tier B, web search scoped to the galleries listed in `agent-harness skills/hallmark/references/sources.md`:

    WebSearch: <terms> site:goodui.org OR site:lawsofux.com OR site:baymard.com

Some galleries refuse WebFetch while answering the script; land-book is one. Reach those through `feed`, and never claim to have read one through a tool that was refused.

Tier B2 needs a rendering fetcher. These sites answer a plain GET with a shell and answer Firecrawl with the real page, so they cost one credit each and are skipped without a key:

    python3 "$ROOT/design/sources.py" fetch "<url>" --shot            # render an SPA gallery
    python3 "$ROOT/design/sources.py" fetch "<url>" --dismiss --shot  # ... behind a modal

This is also the hop the feeds cannot make. A feed carries the gallery's entry page, not the site it is about; `fetch` opens that page and returns a hosted screenshot URL you can hand to the owner directly rather than a local file they have to open.

Tier C holds sources whose content does not arrive to any fetcher, Firecrawl included. Do not search them. They join a run only when the owner opens one and pastes a URL, which enters at step 5.

`agent-harness skills/hallmark/references/sources.md` also lists the DESIGN.md catalogues: 74 brands in English, 423 Japanese ones, MIT, no key. When the brief needs a visual direction rather than a specific site, read a catalogue entry before searching galleries. It is a starting point to adapt, never a final look; the house style forbids shipping a borrowed palette as-is.

Three exclusions, applied while collecting rather than after:

- Round-up articles ("10 best landing page sites"): they point at galleries, not at a design.
- Template shops and generated-template showcases: the thing shown is for sale, not designed for anyone in particular.
- Anything whose only artifact is an image with no identifiable source: it cannot be verified and step 5 cannot run on it.

A candidate is a real surface with a live URL, or a sourced screenshot on the UX axis.

## Step 4 - candidate sheet, then stop

Five to eight candidates, one line each: name, source tier, axis, and which of the three acceptance lines it meets. "It looks good" is not a reason and does not go on the sheet.

Then stop and ask which to open. Open nothing yet. This step keeps the run cheap and keeps the choosing with the owner.

## Step 5 - actually look

Only at what was chosen. Take your own browser session rather than the owner's, because `eval` targets whatever page is selected and the owner's tab takes selection back:

    export CHROME_DEVTOOLS_AXI_SESSION=design-seek
    chrome-devtools-axi open "<url>"
    chrome-devtools-axi resize 1440 900   ; chrome-devtools-axi screenshot fold.png
    chrome-devtools-axi scroll down       ; chrome-devtools-axi screenshot mid.png
    chrome-devtools-axi stop

`stop` closes that browser and ends the session; it is the only teardown this step needs. Check the title in every result: a screenshot of the wrong page is indistinguishable from a right one until it is read.

Add `resize 390 844` only when the surface has a mobile life. A desktop-only shell does not, and shooting it anyway invents a constraint the job never had.

Check whether what you are about to measure is DOM or an image:

    chrome-devtools-axi eval "document.elementFromPoint(160,600).tagName"

A marketing page's product mock is often live HTML, whose real numbers beat pixels read off a picture. If it is an `img`, say so and keep the analysis to what an image supports.

Read the screenshots, then measure with `chrome-devtools-axi eval` and `getComputedStyle`: the type scale in use, line height, the real palette and how many accents it actually has, the spacing rhythm, and the container width. `npx dembrandt <url> --json-only` returns the same set in one call when it is installed; no run waits on installing it.

## Step 6 - the brief

Per target, short and concrete:

- What is doing the work. Name the mechanism, not the impression: "one column at 640px with a 4rem rhythm", not an adjective.
- Steal: what is reproducible inside this job's constraints.
- Do not steal: what depends on budget, custom photography, illustration, a brand this job does not have, or an engineering cost nobody signed up for. Skipping this line is how a reference turns into a bad deadline.
- UX axis: the screen order and where input is demanded, one line per screen.

This is the hand-off shape for hallmark. When the owner is building rather than browsing, go there next with this brief in hand.

## Step 7 - feed the ledger, with permission

Ask before writing. On approval, at `~/design-log/`:

    index.md          one line per entry: date | url | axis | tags | one sentence
    entries/<slug>.md the step-6 brief
    shots/<slug>/     the screenshots, width in the filename

The ledger lives outside any repo: it is cross-project and the screenshots are heavy. Nothing is written without a yes, because an unreviewed ledger stops being worth reading first.

## Keeping the sources honest

    python3 "$ROOT/design/sources.py" probe

It re-checks all 18 recorded rows and classifies each body, because a status code cannot see a wall: a challenge page and a login shell both answer 200. Run it when a source behaves unexpectedly or the table looks old, and update `agent-harness skills/hallmark/references/sources.md` from what it returns. The table is worth reading only while someone re-measures it.
