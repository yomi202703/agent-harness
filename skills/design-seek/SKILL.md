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

Most design searching fails in the same way: it collects pretty things nobody can use, because
"good" was never defined for the job at hand. This skill defines the job first, searches with that
definition as the filter, stops so the owner picks, and only then spends real effort looking at
the few that were chosen.

Two facts from the 2026-07-31 survey shape everything here, and both are recorded with evidence in
[`reference/sources.md`](reference/sources.md):

- There is almost no API in this field. Are.na is the only one that answers without a key.
  Dribbble and Pinterest expose only the caller's own content. Everything else is web search.
- The strongest galleries (land-book, lapa.ninja) and the entire "real product screens" layer of
  UX research (mobbin, refero, pageflows, uxarchive) are behind bot walls or logins. They are not
  search targets. They enter a run only when the owner pastes a URL.

Never present a tier-C source as something you searched. Say what you actually read.

## Step 1 - settle the job before searching

Ask up to five questions, one per message, and stop as soon as the answers are enough:

1. What surface is this? (landing page / app screen / dashboard / document / storefront)
2. Who looks at it, and what do they decide? This is where "good" comes from - a page that has to
   win trust from a procurement lead is not the page that has to convert a curious developer.
3. What must it avoid, and what is fixed? (brand, existing stack, a look the owner is sick of)
4. Which axis - visual, UX, or both?
5. Japanese-market or not? This decides whether the JP feeds carry the run.

Then write, and show, three lines: the acceptance criteria. Everything downstream is judged
against these three lines and nothing else. If you cannot write them, the brief is not settled
yet - ask one more question rather than searching on a guess.

Skip this step only when the owner has already stated the job in the same breath as the request.
Never skip it to save a round trip.

## Step 2 - read the ledger first

    grep -i -e "<term>" ~/design-log/index.md

Hits join the candidate sheet labelled `ledger`. Zero hits is the normal result for a while; the
ledger only pays off once it has been fed. Missing directory is also fine - it is created at
step 7, not before.

## Step 3 - search, by tier

Tier A, machine-readable (`scripts/sources.py`, stdlib only, no key):

    python3 scripts/sources.py arena "landing page"        # Are.na channels -> live site URLs
    python3 scripts/sources.py feed muuuuu --limit 20      # tagged JP + overseas sites
    python3 scripts/sources.py feed all --limit 10         # every tier-A feed at once

Query Are.na with a broad noun (`landing page`, `onboarding`, `editorial`, `portfolio`), not the
whole brief - it matches channel titles, so `saas landing page` finds nothing while `landing page`
finds a 254-block channel. Records carry `kind`: `site` can be opened at step 5, `image` cannot
(it is an uploaded screenshot, which is still a real reference for the UX axis - just say so).

For Japanese work, `feed muuuuu` is the highest-yield single call in the skill: every item carries
tags in the same vocabulary a brief uses (`信頼感・堅牢感`, `カード型レイアウト`,
`ページ遷移が印象的`, `BtoB企業サイト`). Match the brief's words to those tags before widening.

Tier B, web search scoped to known galleries. Pick the sites for the axis from
`reference/sources.md`, then:

    WebSearch: <terms> site:goodui.org OR site:lawsofux.com OR site:baymard.com

Tier C is not searched. If the owner pastes a land-book or mobbin URL, it joins at step 5.

Tier A is a site-gallery layer, so it earns its keep on sites and landing pages and goes cold on
anything else. Measured on the first real run, a desktop app shell: Are.na returned fictional
movie interfaces for `interface` and research tools for `software`, and the six feeds were not
worth calling at all, because they index marketing sites rather than application chrome. When the
surface is an app, a tool, or an editor, run one Are.na query to check, then go to tier B and to
live web apps that can actually be opened and measured (vscode.dev, tldraw, stackblitz and their
kind are worth more than any gallery here, because step 5 can run on them).

Three exclusions, applied while collecting, not after:

- Round-up articles ("10 best landing page sites") - they point at galleries, not at a design.
- Template shops and AI-generated template showcases - the thing being shown is for sale, not
  designed for anyone in particular.
- Anything whose only artifact is an image with no identifiable source. It cannot be verified,
  and step 5 cannot run on it.

A candidate is a real surface with a live URL, or a sourced screenshot on the UX axis.

## Step 4 - candidate sheet, then stop

Five to eight candidates. One line each: name, source tier (`A` / `B` / `ledger` / `handoff`),
axis (`visual` / `UX`), and why it fits - stated as which of the three acceptance lines it meets.
"It looks good" is not a reason and does not go on the sheet.

Then stop and ask which to open. Do not open anything yet. This is the step that keeps the run
cheap and keeps the choosing with the owner.

## Step 5 - actually look

Only at what was chosen. Take your own browser rather than the owner's - on the first real run,
two `eval` calls landed on a page the owner was working in, because the tab they are using takes
selection back and `eval` targets whatever is selected. An isolated session avoids the fight and
leaves their tabs alone:

    export CHROME_DEVTOOLS_AXI_SESSION=design-seek
    chrome-devtools-axi open "<url>"
    chrome-devtools-axi resize 1440 900   ; chrome-devtools-axi screenshot fold.png
    chrome-devtools-axi scroll down       ; chrome-devtools-axi screenshot mid.png
    chrome-devtools-axi stop              # when finished with the target

Check the title in the result of every call. A screenshot of the wrong page is indistinguishable
from a right one until it is read.

Add `resize 390 844` for a mobile frame only when the surface has a mobile life. A desktop-only
app shell does not, and shooting it anyway invents a constraint the job never had - say that the
frame was skipped and why, rather than shipping a shot nobody asked for.

Before measuring, check whether the thing being measured is DOM or an image:

    chrome-devtools-axi eval "document.elementFromPoint(160,600).tagName"

A marketing page's product mock is often live HTML, in which case its real numbers are readable
and worth far more than reading pixels off a picture. If it is an `img`, say so, and keep the
analysis to what an image can honestly support.

Read the screenshots. Then measure rather than guess, with `chrome-devtools-axi eval` and
`getComputedStyle`: the type scale actually used, line height, the real palette (including how
many accents there are - usually fewer than it looks), the spacing rhythm, and the container
width. `npx dembrandt <url> --json-only` does the same job in one call if it is installed; it is
optional and no run waits on installing it.

Close the page when done. The owner's browser is not yours to leave tabs in.

Anything that did not load, was behind a wall, or was too heavy to render: write "見えず" and move
on. A guessed measurement is worse than a missing one, because the brief it feeds looks equally
confident either way.

## Step 6 - the brief

Per target, short and concrete:

- What is doing the work. Name the mechanism, not the impression: "the whole page is one column
  at 640px with a 4rem rhythm", not "clean and modern".
- Steal: what is reproducible inside this job's constraints.
- Do not steal: what depends on budget, custom photography, illustration, a brand this job does
  not have, or an engineering cost nobody signed up for. Skipping this line is how a reference
  turns into a bad deadline.
- UX axis: the screen order and where input is demanded, one line per screen.

This is the hand-off shape for hallmark. When the owner is building rather than browsing, go
there next with this brief in hand.

## Step 7 - feed the ledger, with permission

Ask before writing. On approval, at `~/design-log/`:

    index.md          one line per entry: date | url | axis | tags | one sentence
    entries/<slug>.md the step-6 brief
    shots/<slug>/     the screenshots, width in the filename

The ledger lives outside any repo: it is cross-project, and the screenshots are heavy. Nothing is
written without a yes - an unreviewed ledger stops being worth reading first.

## Keeping the sources honest

`python3 scripts/sources.py probe` re-checks every recorded source and prints the current status
beside the one on file. Run it when a source behaves unexpectedly, or when the table looks old,
and update `reference/sources.md` from what it returns. The table's value is that it reports
measurements rather than reputations; that only holds while someone re-measures.
