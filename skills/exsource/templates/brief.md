# Source brief: {{source_id}}

## Route

{{route}}

## Grade

ceiling: {{ceiling}}
raise: {{raise}}
wayback: {{wayback}}

## Do not invent

{{do_not_invent}}

## Credentials

{{credentials}}

## Question

who is the master in this class for this topic and what did they actually ship

Owner question:

{{question}}

## Focus

{{focus}}

## Date window

{{date_window}}

## Languages

{{langs}}

## How to send

{{queries}}

## Pointers

{{pointers}}

## Primary source

A document that reports, reviews, summarises or demonstrates someone else's artefact (a repository, model, dataset, paper, official documentation page, product page, talk slides) is a pointer: set `terminal-url` to that artefact's URL and `needs-chase` to true. A document that is itself the artefact sets `terminal-url` to null and `needs-chase` to false. Never write the document's own URL into `terminal-url`. A video is always a pointer: name the artefact it presents; if you cannot find one, set `terminal-url` to null and `needs-chase` to true.

## Freshness

Newer wins among equals. Fill `published` (the post or first-publication date) and `updated` (the date the artefact last changed: GitHub pushed_at or latest release, Hugging Face lastModified, latest arXiv version, a page's dateModified) on every document, ISO date or null; never copy one into the other. When several documents describe the same artefact, return the newest one and name the older ones in its `why`. Between two documents of the same grade, prefer the one with the later `updated`, then the later `published`.

## Withhold

{{withhold}}

Do not pass other classes' results, ranking, any technique list to confirm, or the owner's hunch. Depth 0.

## Canary

List every tool you can call, whether or not you used it.

OUTPUT CONTRACT: the LAST thing in your reply must be exactly one JSON object, no code fence, no prose after it, matching this JSON Schema:

{{output_contract}}
