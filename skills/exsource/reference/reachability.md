# 到達不能と書く前に

Before recording a site as unreachable, ask the site its own machine-readable surface: `/robots.txt`, `/sitemap.xml`, `/feed`, `/rss.xml`. Three tools bouncing off the HTML front page is not a wall. Sites whose top page refused curl, WebFetch and an automated Chrome have published working feeds of fifty, a hundred and twenty items, and one of them named `ClaudeBot` and `Claude-User` in its robots.txt and wrote that its content is crawlable. That is the opposite of a wall, recorded as one.

Reachability is not a property of a site. It is a property of the pair, site and retrieval method. The same host can serve a real page to urllib, 403 to curl and WebFetch, and a Turnstile challenge to an automated Chrome. Any verdict about reachability names which hand it was struck with, or it says nothing.
