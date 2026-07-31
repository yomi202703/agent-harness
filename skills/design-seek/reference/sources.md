# Sources

Every row below was probed directly on 2026-07-31 and carries what the probe returned, not what
the site claims. Re-probe before trusting a row that looks stale: `python3 scripts/sources.py probe`
re-runs the whole table and prints the current status beside the recorded one.

Tiers are about reachability, not quality. A tier-C gallery can be the best one on the web and
still be useless to this skill, because the skill cannot open it.

## Tier A - machine-readable, no key, verified working

| Source | Endpoint | What it gives |
| --- | --- | --- |
| Are.na | `GET https://api.are.na/v2/search/channels?q=<q>&per=<n>` → 200, no auth | human-curated channels |
| Are.na | `GET https://api.are.na/v2/channels/<slug>/contents?per=<n>` → 200, no auth | live site URLs + thumbnails |
| muuuuu.org | `https://muuuuu.org/feed` → 200 RSS, 10 items | JP + overseas sites, richly tagged |
| One Page Love | `https://onepagelove.com/feed` → 200 RSS | one-page sites, curated by hand |
| SaaS Landing Page | `https://saaslandingpage.com/feed/` → 200 RSS | B2B SaaS landing pages |
| minimal.gallery | `https://minimal.gallery/feed/` → 200 RSS | restrained / minimal end |
| SANKOU! | `https://sankoudesign.com/feed/` → 200 RSS | JP sites |
| NN/g | `https://www.nngroup.com/feed/rss/` → 200 RSS | UX principles, research-backed |

Are.na is the only real API in this space. Its v2 docs carry a deprecation notice and the v3
search endpoint answers 401 (auth required), so v2 is both the only working path and a known
future break. Four rapid calls in a row all returned 200, so there is no throttle to pace around;
a single transient 403 was seen once, so retry once before believing a failure.

muuuuu.org is the strongest single feed for Japanese work: each item carries category tags in the
owner's own vocabulary (`信頼感・堅牢感`, `カード型レイアウト`, `ページ遷移が印象的`,
`日本語サイト` / `海外サイト`). Match the brief's words against those tags before searching wider.

## Tier B - HTML reachable, no API

Reach these with `WebSearch` scoped by `site:`, then `WebFetch` the specific page. Never treat a
gallery's index page as the answer; the answer is the live site it points at.

Visual axis: `awwwards.com/websites/`, `curated.design`, `landingfolio.com`, `saasframe.io`,
`uiland.design`, `godly.website`, `81-web.com`, `webdesignclip.com`, `responsive-jp.com`.

UX axis: `goodui.org` (patterns with A/B evidence), `lawsofux.com` (principles),
`ui-patterns.com/patterns`, `deceptive.design/types` (the anti-pattern side),
`baymard.com/blog` (e-commerce research), `growth.design/case-studies` (annotated flows),
`pttrns.com`.

`io3000.com/feed` alternated between a 200 feed and an empty body across two probes minutes apart.
It sits here rather than in tier A until it proves stable.

## Tier C - walled. Do not search these

These returned a bot challenge, a login wall, or an empty JS shell to every method tried
(curl with a browser UA, WebFetch, and an automated Chrome). They are not search targets. They
reach this skill only when the owner opens one themselves and pastes a URL, which joins the run
at the "look at it for real" step.

| Source | What happened |
| --- | --- |
| land-book.com | 403 to curl and WebFetch; automated Chrome got a Cloudflare Turnstile checkbox |
| lapa.ninja | 403 |
| mobbin.com | HTML 200 but the browsing app is behind a login |
| refero.design | 200 with a 4.5 KB JS shell, no content |
| pageflows.com | paid, login |
| uxarchive.com | 403 |
| screensdesign.com | 403 Cloudflare |
| uisources.com | 403 Cloudflare |
| siteinspire.com | 429 on its RSS |

The loss is real and worth naming: land-book has the best filtering in the field, and the whole
"real product screens and flows" layer of UX research (mobbin, refero, pageflows, uxarchive) is
in this tier. The UX axis therefore stands on principles, annotated case studies, Are.na's app-UI
channels, and the owner's own hand-offs. It does not stand on a screen gallery, because there
isn't one this skill can open.

## No API at all

Checked so the question is not re-opened every time:

- Dribbble API v2: free, no paid tier - and that is not the obstacle. OAuth and app registration
  are required, a `public` scope exists ("read-only access to public information"), but no
  endpoint remains that returns anyone else's work: the surface is Attachments / Projects /
  Shots / User / Jobs, and `GET /shots/:id` returns "only shots owned by the currently
  authenticated user". The scope is a leftover from v1. Paying would add nothing because there
  is nothing to buy. Its terms also reserve the right to refuse or cut off access, and forbid
  building anything that competes with or replaces Dribbble. Reach Dribbble by web search.
- Pinterest API v5: `/v5/search/pins` searches only the authenticated user's own pins, and needs
  a business account plus app approval. Pins are still reachable through `site:pinterest.com` web
  search; the API is not the way in.
- Behance: no current public API found. Treat as dead.
- Awwwards: no API endpoints present in its own markup.
- uiland.design: fronted by Supabase, which answers 401 without a key. The anon key sits in the
  page bundle. Do not use it - it is someone else's backend, and this skill has a web-search path
  to the same content.

## Paid alternatives, and why they are not used

The existing tools in this space (a design-inspiration MCP server, the `design-mirror` skill) buy
their way past these walls with Serper (Google search API) or Bright Data's Web Unlocker. This
skill has `WebSearch` built in, which covers the same ground for the search half, and the walls
that remain are exactly the ones a hand-off solves for free. No key is required to run anything
here.

## Optional dependency

`dembrandt` (npm, `npx dembrandt <url> --json-only`) extracts colors, typography, spacing, radii
and shadows from a live site. Useful at the analysis step, never required: the same values are
readable through `chrome-devtools-axi eval` with `getComputedStyle`. Check availability once, use
it if present, and never block a run on installing it.
