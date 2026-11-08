---
name: adopt
description: Admit an investigated Spec to the TODO queue, only when the owner types /adopt NAME.
---

# adopt

| Caller choice | Selection |
| --- | --- |
| When to use | Admit a completed investigation after the owner types `/adopt NAME`. |
| Owner authority | Only the owner adopts a Spec; never initiate admission on the session's judgment. |

<!-- skillctl commands:start -->

### `python3 "$HOME/harness/agent-harness/scripts/todo_v3.py" admit --help`

```text
usage: todo_v3.py admit [-h] [--root ROOT] [--spec SPEC]
                        [--investigation NAME] [--hold]
                        [--owner-words OWNER_WORDS] [--transcript TRANSCRIPT]
                        [--why WHY] [--model MODEL] [--acceptance ACCEPTANCE]
                        [--after ROW] [--row ID]

options:
  -h, --help            show this help message and exit
  --root ROOT
  --spec SPEC           default: the Spec the --investigation recorded
  --investigation NAME  completed investigation required for a new Spec unless
                        --hold; readmission is unchanged
  --hold                admit without starting; release --row clears it
  --owner-words OWNER_WORDS
  --transcript TRANSCRIPT
                        take the owner words from the latest human /adopt NAME
                        in this transcript
  --why WHY             default: the Spec's title
  --model MODEL
  --acceptance ACCEPTANCE
  --after ROW           row that must be done first (repeatable; new
                        admissions only)
  --row ID              the idea row this adopted Spec opens in place; needs
                        --investigation
```

<!-- skillctl commands:end -->
