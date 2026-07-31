# Sources

Every row carries what a probe returned, not what the site claims. `python3 "$ROOT/scripts/sources.py" probe` re-checks all 18 rows and prints the current status beside the recorded one; when a row disagrees, update this file from the probe rather than the other way round.

Ask a site's own machine-readable surfaces before concluding anything about reachability: `/robots.txt`, `/sitemap.xml`, `/feed`, `/rss.xml`. A gallery whose HTML index refuses every fetcher usually publishes a feed that refuses none, and its robots.txt states what it wants read. Judging a source by its front page is how three of the best sources here were written off as walled.

Reachability is also measured per fetcher, and the fetchers disagree. Three are in play and a source can answer one while refusing another: `scripts/sources.py` (a plain urllib GET with a browser user-agent), `WebFetch`, and a driven Chrome. `land-book.com` returns its real page to the first and 403 to the second while serving the third a Cloudflare Turnstile checkbox, so "unreachable" is never a property of the site alone.

## Tier A - machine-readable, no key

| Source | Endpoint | What it gives |
| --- | --- | --- |
| Are.na | `GET https://api.are.na/v2/search/channels?q=<q>&per=<n>` → 200 json, no auth | human-curated channels |
| Are.na | `GET https://api.are.na/v2/channels/<slug>/contents?per=<n>` → 200 json, no auth | live site URLs + thumbnails |
| land-book | `https://land-book.com/feed` → 200 feed, 50 items | the strongest filtering in the field |
| lapa.ninja | `https://www.lapa.ninja/rss.xml` → 200 feed, 100 items | large landing-page gallery |
| pageflows | `https://pageflows.com/feed` → 200 feed, 20 items | UX: real product flows, screen by screen |
| muuuuu.org | `https://muuuuu.org/feed` → 200 feed | JP + overseas sites, richly tagged |
| One Page Love | `https://onepagelove.com/feed` → 200 feed | one-page sites, curated by hand |
| SaaS Landing Page | `https://saaslandingpage.com/feed/` → 200 feed | B2B SaaS landing pages |
| minimal.gallery | `https://minimal.gallery/feed/` → 200 feed | restrained / minimal end |
| SANKOU! | `https://sankoudesign.com/feed/` → 200 feed | JP sites |
| NN/g | `https://www.nngroup.com/feed/rss/` → 200 feed | UX principles, research-backed |

Are.na is the only real API here. Its v2 docs carry a deprecation notice and v3 search answers 401, so v2 is both the only working path and a known future break. Four rapid calls all returned 200, so there is no throttle to pace around; one transient 403 was seen once, so retry once before believing a failure.

muuuuu.org is the strongest single feed for Japanese work: each item carries category tags in the vocabulary a brief already uses (`信頼感・堅牢感`, `カード型レイアウト`, `ページ遷移が印象的`, `日本語サイト` / `海外サイト`). Match the brief's words against those tags before searching wider.

Tier A is a site-gallery layer. It pays off on sites and landing pages and goes cold on application interfaces: asked for an app shell, Are.na returns fictional movie interfaces and research tools, and the feeds index marketing sites rather than product chrome.

## Tier B - HTML reachable, no API

Reach these with `WebSearch` scoped by `site:`, then `WebFetch` the specific page. A gallery's index page is never the answer; the answer is the live site it points at.

Visual axis: `awwwards.com/websites/`, `curated.design`, `landingfolio.com`, `saasframe.io`, `uiland.design`, `godly.website`, `81-web.com`, `webdesignclip.com`, `responsive-jp.com`.

UX axis: `goodui.org` (patterns with A/B evidence), `lawsofux.com` (principles), `ui-patterns.com/patterns`, `deceptive.design/types` (the anti-pattern side), `baymard.com/blog` (e-commerce research), `growth.design/case-studies` (annotated flows), `pttrns.com`.

`io3000.com/feed` alternated between a feed and an empty body across two probes minutes apart. It sits here rather than in tier A until it proves stable.

## Tier C - content still does not arrive

| Source | What the probe returns | Why it is unusable, and what is reachable instead |
| --- | --- | --- |
| mobbin.com | 200 html | the browsing app is behind a login; `sitemap.xml` (460 KB) enumerates its pages, and its robots.txt disallows GPTBot by name while allowing everything else |
| refero.design | 200 shell | 4.5 KB JS shell; sitemap, feed and rss all return the same shell |
| screensdesign.com | 200 html | 9 KB shell |
| uisources.com | 200 html | serves the same 9 KB ScreensDesign page; one product, two names |
| uxarchive.com | 403 | refuses every path tried, including robots.txt |
| siteinspire.com | 404 | its RSS path is gone |

A 200 here means the request succeeded, not that the content arrived. That is why `probe` classifies the body rather than trusting the status: a challenge page and a login shell both answer 200, and reading either as reachable is the mistake this table exists to prevent.

The UX axis no longer stands on principles alone: pageflows publishes its flow pages as a feed, which is the screen-by-screen layer this skill once recorded as entirely out of reach. mobbin and uxarchive remain closed, so a specific product's screens may still be unavailable; principles, annotated case studies, Are.na's app-UI channels and the owner's hand-offs cover the rest.

## No API at all

Checked so the question is not re-opened every run:

- Dribbble API v2: free, no paid tier, and that is not the obstacle. OAuth and app registration are required, a `public` scope exists ("read-only access to public information"), but no endpoint returns anyone else's work: the surface is Attachments / Projects / Shots / User / Jobs, and `GET /shots/:id` returns "only shots owned by the currently authenticated user". The scope is a leftover from v1. Its terms also reserve the right to refuse or cut off access and forbid building anything that competes with Dribbble. Reach it by web search.
- Pinterest API v5: `/v5/search/pins` searches only the authenticated user's own pins, and needs a business account plus app approval. Pins are reachable through `site:pinterest.com` web search; the API is not the way in.
- Behance: no current public API found. Treat as dead.
- Awwwards: no API endpoints in its own markup.
- uiland.design: fronted by Supabase, which answers 401 without a key. The anon key sits in the page bundle. Do not use it; it is someone else's backend, and web search reaches the same content.

## Paid alternatives, and why they are not used

The other tools in this space (a design-inspiration MCP server, the `design-mirror` skill) buy their way past these walls with Serper or Bright Data's Web Unlocker. This skill has `WebSearch` built in for the search half, and its own fetch covers two of the sites those tools pay to reach. No key is required to run anything here.

## Optional dependency

`dembrandt` (npm, `npx dembrandt <url> --json-only`) extracts colors, typography, spacing, radii and shadows from a live site. Useful at the analysis step, never required: the same values are readable through `chrome-devtools-axi eval` with `getComputedStyle`. Check availability once, use it if present, and never block a run on installing it.
