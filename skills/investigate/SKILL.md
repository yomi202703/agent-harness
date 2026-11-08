---
name: investigate
description: Investigate, write and refine a Spec in disposable rounds, only when the owner starts /investigate with their words.
---

# investigate

| Caller choice | Selection |
| --- | --- |
| When to use | Investigate and refine a Spec only after the owner types `/investigate WORDS`. |
| Owner authority | Initiation and continuation require human transcript evidence; admission requires separate adoption words. |

<!-- skillctl commands:start -->

### `python3 "$HOME/harness/agent-harness/scripts/investigate.py" --help`

```text
usage: investigate.py [-h] {brief,answer,wait,verify} ...

Run owner-started investigation rounds that investigate, refine a Spec and
check citations.

positional arguments:
  {brief,answer,wait,verify}
    brief               start an owner-requested disposable investigation
    verify              check source quotations without executing answer
                        commands
    answer              continue after a completed or failed round
    wait                block until the latest round ends and print its status

options:
  -h, --help            show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/scripts/investigate.py" brief --help`

```text
usage: investigate.py brief [-h] --name NAME [--owner-words OWNER_WORDS]
                            --observations OBSERVATIONS
                            --transcript TRANSCRIPT [--dry-run] [--wait]

Start one investigator on a snapshot of HEAD and visible Specs. The
investigator writes the Spec; the caller writes no brief or Spec. Refusals
require actual transcript evidence, never manufactured words.

options:
  -h, --help            show this help message and exit
  --name NAME
  --owner-words OWNER_WORDS
                        verbatim; default: the latest human /investigate
                        command in the transcript
  --observations OBSERVATIONS
                        JSON list (empty allowed): {"path": "relative file",
                        "line": 1, "text": "literal line"} or {"argv": ["git",
                        "log"], "expect_contains": "literal output"}. Only
                        observations, no hypotheses or instructions. Read-only
                        git log/show/grep/blame/ls-files/rev-parse, grep, ls,
                        wc.
  --transcript TRANSCRIPT
                        current session transcript with human /investigate
                        commands
  --dry-run             compose only; cannot continue or satisfy admission;
                        use a fresh name for a real run
  --wait                then block until the round ends, print its status and
                        exit 1 if it failed
```

### `python3 "$HOME/harness/agent-harness/scripts/investigate.py" answer --help`

```text
usage: investigate.py answer [-h] --name NAME [--owner-words OWNER_WORDS]
                             --transcript TRANSCRIPT [--wait]

Start the next round with all earlier words, questions and the published Spec.
Accepted even without questions; simultaneous rounds are refused. Leave the
Spec to the investigator.

options:
  -h, --help            show this help message and exit
  --name NAME
  --owner-words OWNER_WORDS
                        verbatim; default: the latest human /investigate
                        command in the transcript
  --transcript TRANSCRIPT
  --wait                then block until the round ends, print its status and
                        exit 1 if it failed
```

### `python3 "$HOME/harness/agent-harness/scripts/investigate.py" wait --help`

```text
usage: investigate.py wait [-h] --name NAME [--timeout TIMEOUT]

options:
  -h, --help         show this help message and exit
  --name NAME
  --timeout TIMEOUT
```

### `python3 "$HOME/harness/agent-harness/scripts/investigate.py" verify --help`

```text
usage: investigate.py verify [-h] --answer ANSWER

options:
  -h, --help       show this help message and exit
  --answer ANSWER
```

<!-- skillctl commands:end -->
