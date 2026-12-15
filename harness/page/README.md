# The chat page

The page the owner talks to the agents in (docs/specs/leave-herdr.md). It is a
projection of the Supervisor: it holds nothing of an agent, so closing the
browser or ending the page's process changes nothing about any of them.

## Opening it

`serve` without `--config` keeps the page running, on `http://127.0.0.1:8737`.
It prints no secret; ask the Supervisor for a URL:

```sh
python3 ~/harness/agent-harness/harness/supervisor/supervisor.py page
```

The URL carries a code that opens the page once, within ten minutes. Each start
of the page's process makes a new key, after which a page left open says it was
refused; run the command again.

## What it shows

The sidebar lists the main sessions (those started in agent-harness's main
checkout), then each repository's threads: investigations with the lanes that
implement their Spec under them, other sessions, and the remaining lanes. An
agent running in herdr is read from its vendor's own record
(`transcripts.py`); the page does one thing to it, `herdr agent prompt` with a
plain message.

Keys are the ones t3code binds, for the functions this page has
(docs/specs/ui-tune.md): among them `⌘B` sidebar, `⌘N` new thread, `⌘F` find,
`⌘1`–`⌘9` the Nth thread, `Esc` stop the running turn.

The font files (Inter and Noto Sans JP, each with its OFL text) are in
`static/fonts/`; the icons are Lucide's, kept in `static/icons.js` with the
licence. The page is dark whatever the system says.

## The process

`server.py` is started by the Supervisor (`harness/supervisor/page_process.py`)
in a session of its own, so it outlives the Supervisor's restarts, and is
started again when it ends. It reads conversations from the agents' records and
sends what the owner does through the Supervisor's socket. While the Supervisor
does not answer, it goes on showing and says that sending waits.

A `serve` with `--config` runs a page only when its config names one of its own:

```toml
[page]
port = 8931
key_file = "/some/scratch/page/key"
agents = "/some/scratch/agents"
```

Beside the key file the process keeps `page.json` (pid, port, start time),
`page.lock` (held while it runs), `page.log` and `read.json` (the notices the
owner has read). The owner's are under `outputs/page/` of the main checkout.

## Who may ask what

It listens on 127.0.0.1 alone and answers only a request whose `Host` is
exactly `127.0.0.1:PORT`.

| who | how it is known | what it gets |
| --- | --- | --- |
| a browser opening the page | the code of the URL, sent once by `POST /api/open` | a cookie its script cannot read, and a token for its own origin |
| the opened page | the cookie and the token together; a write also needs `Origin` to be the page's own and a JSON body | everything the page does |
| a program of the owner's | the key in the request header `X-Agent-Harness-Key`, with neither `Origin` nor `Sec-Fetch-Site` | `GET /api/native`: a one-use code with the URL it opens, and the agents with their state; nothing else |
| anyone else | | the page's static files, which hold nothing of an agent |

The key is in the key file, readable by the owner alone. It is in no URL, no
cookie and nothing a script of the page can read. The page sends no CORS header,
may not be framed, runs no script but its own files, loads nothing from outside
its origin, and shows what an agent wrote as text: no string of an agent's becomes markup.

A program that opens the page for the owner asks `/api/native` and opens the
`url` it answers:

```sh
curl --noproxy '*' -H "X-Agent-Harness-Key: $(cat ~/harness/agent-harness/outputs/page/key)" \
  http://127.0.0.1:8737/api/native
```

## Commands

The page holds back nothing typed into a thread it can drive. A Claude Code agent gets each line as
typed, `/` and `!` lines included, and the page shows what it answers, a refusal
included. Completion lists the commands the vendor reports.

What only the vendor's terminal screen draws is behind the page's controls and
the menu `/` opens in the box, which ask for it through the vendor's protocol
(`functions.py`). A Codex app-server reads no command, so a command of Codex's
own list is carried out the same way when typed; any other line goes to Codex as
typed. Codex keeps no queue of its own: what is sent while its turn runs waits
in the open page and goes when the turn ends.

## Guards and skills

An agent the owner starts here runs the harness's guards as its vendor's own
hooks, and the repository's skills (docs/specs/tool-approval.md).
