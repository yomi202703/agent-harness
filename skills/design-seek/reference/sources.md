# Sources

Every row carries what a probe returned, not what the site claims. `python3 "$ROOT/scripts/sources.py" probe` re-checks all 18 rows and prints the current status beside the recorded one; when a row disagrees, update this file from the probe rather than the other way round.

Ask a site's own machine-readable surfaces before concluding anything about reachability: `/robots.txt`, `/sitemap.xml`, `/feed`, `/rss.xml`. A gallery whose HTML index refuses every fetcher usually publishes a feed that refuses none, and its robots.txt states what it wants read. Judging a source by its front page is how three of the best sources here were written off as walled.

Reachability is also measured per fetcher, and the fetchers disagree. Four are in play and a source can answer one while refusing another: `scripts/sources.py` (a plain urllib GET with a browser user-agent), `WebFetch`, a driven Chrome, and Firecrawl. `land-book.com` returns its real page to the first and 403 to the second while serving the third a Cloudflare Turnstile checkbox, so "unreachable" is never a property of the site alone.

Firecrawl (`https://api.firecrawl.dev/v2/scrape`, key in `FIRECRAWL_API_KEY`, 1 credit per page) is the fetcher that executes JavaScript and can act on the page before capturing. It is the reason tier C is now two rows rather than six: most of what this table recorded as a "shell" was a page whose script had not run, and one of the rest was a modal nobody had dismissed. It costs credits and needs a key, so it never sits in tier A and no run blocks on it; when the key is absent, the tier-C rows below stay unreachable and that is a normal result.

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

## Tier B2 - reachable only with a rendering fetcher

These answer urllib with a shell or a wrong status, and answer Firecrawl with the real page. The `probe` column below is what a plain urllib GET still sees, so those rows are not stale; what was wrong was the verdict drawn from them.

| Source | urllib sees | Firecrawl returns | What it gives |
| --- | --- | --- | --- |
| siteinspire.com | 404 on `websites.rss` | `/websites` → 40,062 md bytes | the gallery itself: entries with studio credit and date, plus category counts (Agencies & Consultancies 2,351) |
| screensdesign.com | 200, 9 KB shell | 38,099 md bytes after dismissing one modal | 2,600+ iOS apps with onboarding flows, paywalls, store screens, revenue figures, and a page per app |
| uisources.com | 200, 9 KB shell | byte-identical to screensdesign | nothing of its own; one product under two names, so search only one |

siteinspire was written off on the strength of a dead RSS path alone, without the site itself ever being opened. screensdesign was written off as a shell when the shell was a modal: dismissing it takes one action.

    {"type": "executeJavascript",
     "script": "[...document.querySelectorAll('button,a,[role=button]')].find(b => /continue|enter|got it/i.test(b.textContent||''))?.click()"}

## Tier C - content still does not arrive

| Source | What is closed | What is reachable instead |
| --- | --- | --- |
| mobbin.com | the browsing app is behind a login, to Firecrawl as much as to anything else | `sitemap.xml` (460 KB) enumerates its pages; its robots.txt disallows GPTBot by name while allowing everything else; the corpus itself is sold through a paid MCP (below) |
| refero.design | the gallery is behind a login; Firecrawl renders only the marketing page | the corpus is sold through a paid MCP (below) |
| uxarchive.com | 403 to every fetcher tried, Firecrawl included, on every path including robots.txt | nothing found |

A 200 anywhere here means the request succeeded, not that the content arrived. That is why `probe` classifies the body rather than trusting the status: a challenge page, a login shell and an unrendered SPA all answer 200.

The UX axis no longer stands on principles alone. pageflows publishes its flow pages as a feed, and screensdesign's per-app pages carry onboarding and paywall sequences. mobbin and uxarchive remain closed, so a specific product's screens may still be unavailable; principles, annotated case studies, Are.na's app-UI channels and the owner's hand-offs cover the rest.

## No API at all

Checked so the question is not re-opened every run:

- Dribbble API v2: free, no paid tier, and that is not the obstacle. OAuth and app registration are required, a `public` scope exists ("read-only access to public information"), but no endpoint returns anyone else's work: the surface is Attachments / Projects / Shots / User / Jobs, and `GET /shots/:id` returns "only shots owned by the currently authenticated user". The scope is a leftover from v1. Its terms also reserve the right to refuse or cut off access and forbid building anything that competes with Dribbble. Reach it by web search.
- Pinterest API v5: `/v5/search/pins` searches only the authenticated user's own pins, and needs a business account plus app approval. Pins are reachable through `site:pinterest.com` web search; the API is not the way in.
- Behance: no current public API found. Treat as dead.
- Awwwards: no API endpoints in its own markup.
- uiland.design: fronted by Supabase, which answers 401 without a key. The anon key sits in the page bundle. Do not use it; it is someone else's backend, and web search reaches the same content.

## Paid corpora, and what is actually behind them

An earlier version of this file concluded that no design-discovery API or MCP existed. That was wrong on existence and right on price. Two of the closed corpora sell exactly that:

- Refero: `https://api.refero.design/mcp`, OAuth or Bearer, three tool families (Styles, Screens, Flows) over 135,000 screens and 10,000 flows. Pro plan, 8,000 tool calls a month, no free tier documented. An MIT skill wrapper is published at `referodesign/refero_skill`, and a third party serves DESIGN.md specs from `styles.refero.design` as a separate MCP.
- Mobbin: `https://api.mobbin.com/mcp`, OAuth, paid plan. 600,000+ shipped screens, and as of 2026-07 the same library is embedded inside Replit Design rather than opened as an API.

The pattern is consistent: a screenshot corpus is other people's copyrighted work, so it is sold as a subscription or bundled into a build tool, never opened. Do not re-open the question of a free equivalent; open the question of whether a subscription is worth it for a given job.

The other tools in this space (a design-inspiration MCP server, the `design-mirror` skill) buy their way past the walls with Serper or Bright Data's Web Unlocker. This skill reaches the same sites with Firecrawl's free tier when a key is present, and with `WebSearch` and its own fetch when it is not.

## DESIGN.md catalogues - a source layer, not a gallery

Community collections of brand design systems in Google's DESIGN.md format (`google-labs-code/design.md`, Apache-2.0, spec at `docs/spec.md`). Raw files over `raw.githubusercontent.com`, no key, MIT.

| Catalogue | Size | Notes |
| --- | --- | --- |
| `VoltAgent/awesome-design-md` | 74 brands | spec-conformant: YAML front matter, canonical section order, plus `Responsive Behavior` / `Iteration Guide` / `Known Gaps` |
| `kzhrknt/awesome-design-md-jp` | 423 JP brands | extends the format for CJK: font-family fallback order, `word-break`, `font-feature-settings` (palt), measured per brand. No front matter, so `lint` warns |
| `VoltAgent/official-design-md` | first-party | files published by the companies themselves |

These describe marketing surfaces, not application shells. The linear.app entry says so in its own `Known Gaps`: light mode is undocumented because the marketing site does not ship one, and the product's richer colour-tag palette lives in surfaces the analysis never opened. That is the same gap this skill has, so a catalogue entry never substitutes for opening the real screen at step 5.

Validate any file, borrowed or written, with `npx -y -p @google/design.md designmd lint <file>`: eleven rules including `broken-ref` (error), `contrast-ratio` against WCAG AA, and `orphaned-tokens`.

## Optional dependency

`dembrandt` (npm, `npx dembrandt <url> --json-only`) extracts colors, typography, spacing, radii and shadows from a live site. Useful at the analysis step, never required: the same values are readable through `chrome-devtools-axi eval` with `getComputedStyle`. Check availability once, use it if present, and never block a run on installing it.
