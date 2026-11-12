---
name: explainer
description: Write and maintain an evidence-checked explainer deck for a project, with a Structurizr model, a claim ledger, page files, figure layouts and a local editor, through one CLI.
---

# explainer

| Caller choice | Selection |
| --- | --- |
| When to use | Choose this skill to explain a system or a business to a reader from cited sources, as a deck the owner can read and fine-tune. |
| Workflow order | Write the model first, then the claims it is about, then judge them, then pages and figure layouts, then build; each step refuses what the previous one does not support. |
| Fine-tuning | Change one section or sub-heading by its visible id through the page subcommands, or let a person edit the text in the editor that `cms` serves. |
| Before sending outside | Have the owner read the built deck before any page leaves the machine; the checks do not judge tone or audience. |
| Agent freedoms | Choose the questions, wording, figure placement and which sources to register; each refusal names what to change. |

<!-- skillctl commands:start -->

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" --help`

```text
usage: explainer.py [-h] [--project PROJECT]
                    {init,config,source,export,claim,page,layout,judge,check,build,cms,import} ...

Build an explainer deck from one claim ledger: model, ledger, judgment, pages, figures, build.

The project is the directory holding explainer.json (--project, default: found from the working directory up).
Agents write the ledger, pages, figure layouts and configuration only through these subcommands, passing JSON with
--json TEXT or --file PATH (- for stdin); the model and its views are Structurizr DSL, edited directly. A write
validates its input against its schema, runs every check that needs no model judgment, and writes nothing when one
fails, printing each failure as ERROR. Exit 0 passes, 1 means a refusal, 2 a usage error.

positional arguments:
  {init,config,source,export,claim,page,layout,judge,check,build,cms,import}
    init                write a first explainer.json
    config              show or change one top-level entry of explainer.json
    source              register, replace or remove a source (an original that
                        evidence locates)
    export              export every model DSL to workspace JSON and report
                        the model
    claim               add, replace, remove or list claims of the ledger
    page                write pages; address a section or sub-heading by its
                        id
    layout              add, replace or remove the drawing of one model view
    judge               judge, through the configured backend, the claims and
                        sentences that changed
    check               every check; exit 1 naming each failure
    build               check, then draw the figures and write the deck;
                        nothing is written when check fails
    cms                 serve the editor on 127.0.0.1: pages as articles,
                        edited through the same checks
    import              write a project from a deck of parts/<p>/<page>.yaml,
                        never overwriting a file

options:
  -h, --help            show this help message and exit
  --project PROJECT     the project directory (default: the one holding
                        explainer.json)
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" init --help`

```text
usage: explainer.py init [-h] --title TITLE --evidence {business,study}
                         [--model MODEL]

options:
  -h, --help            show this help message and exit
  --title TITLE         the deck title
  --evidence {business,study}
                        the supplied set of evidence classes
  --model MODEL         the first model file
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" config --help`

```text
usage: explainer.py config [-h] {show,set,unset} ...

positional arguments:
  {show,set,unset}
    show            print explainer.json
    set             set one entry to the JSON input
    unset           remove one entry

options:
  -h, --help        show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" config show --help`

```text
usage: explainer.py config show [-h]

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" config set --help`

```text
usage: explainer.py config set [-h] [--json JSON | --file FILE] key

positional arguments:
  key

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" config unset --help`

```text
usage: explainer.py config unset [-h] key

positional arguments:
  key

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" source --help`

```text
usage: explainer.py source [-h] {add,replace,remove} ...

positional arguments:
  {add,replace,remove}
    add                 register a source
    replace             replace a registered source
    remove              remove a source no claim cites

options:
  -h, --help            show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" source add --help`

```text
usage: explainer.py source add [-h] [--json JSON | --file FILE] key

positional arguments:
  key

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" source replace --help`

```text
usage: explainer.py source replace [-h] [--json JSON | --file FILE] key

positional arguments:
  key

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" source remove --help`

```text
usage: explainer.py source remove [-h] key

positional arguments:
  key

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" export --help`

```text
usage: explainer.py export [-h]

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" claim --help`

```text
usage: explainer.py claim [-h] {add,replace,remove,list} ...

positional arguments:
  {add,replace,remove,list}
    add                 add one claim or a list; a claim without id gets the
                        next one, printed
    replace             replace a claim, keeping its id
    remove              remove a claim nothing refers to
    list                print the ledger, with each fact's evidence classes

options:
  -h, --help            show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" claim add --help`

```text
usage: explainer.py claim add [-h] [--json JSON | --file FILE]

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" claim replace --help`

```text
usage: explainer.py claim replace [-h] [--json JSON | --file FILE] id

positional arguments:
  id

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" claim remove --help`

```text
usage: explainer.py claim remove [-h] id

positional arguments:
  id

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" claim list --help`

```text
usage: explainer.py claim list [-h]

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page --help`

```text
usage: explainer.py page [-h]
                         {add,replace,edit,add-sub,add-section,remove-item,remove,show} ...

positional arguments:
  {add,replace,edit,add-sub,add-section,remove-item,remove,show}
    add                 add a page; sections and sub-headings without id get
                        new ones
    replace             replace a whole page
    edit                change fields of one section or sub-heading (a null
                        value removes a field)
    add-sub             add a sub-heading after a sub-heading, or first under
                        a section
    add-section         add a section after a section
    remove-item         remove one section or sub-heading
    remove              remove a page
    show                print a page

options:
  -h, --help            show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page add --help`

```text
usage: explainer.py page add [-h] [--json JSON | --file FILE]

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page replace --help`

```text
usage: explainer.py page replace [-h] [--json JSON | --file FILE]

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page edit --help`

```text
usage: explainer.py page edit [-h] [--json JSON | --file FILE] id

positional arguments:
  id           a section id (s<n>) or sub-heading id (h<n>)

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page add-sub --help`

```text
usage: explainer.py page add-sub [-h] --after AFTER [--json JSON |
                                 --file FILE]

options:
  -h, --help     show this help message and exit
  --after AFTER  a sub-heading or section id
  --json JSON    the input as JSON text
  --file FILE    the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page add-section --help`

```text
usage: explainer.py page add-section [-h] --after AFTER [--json JSON |
                                     --file FILE]

options:
  -h, --help     show this help message and exit
  --after AFTER  a section id
  --json JSON    the input as JSON text
  --file FILE    the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page remove-item --help`

```text
usage: explainer.py page remove-item [-h] id

positional arguments:
  id

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page remove --help`

```text
usage: explainer.py page remove [-h] id

positional arguments:
  id

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" page show --help`

```text
usage: explainer.py page show [-h] id

positional arguments:
  id

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" layout --help`

```text
usage: explainer.py layout [-h] {add,replace,remove} ...

positional arguments:
  {add,replace,remove}
    add                 add a layout
    replace             replace a layout
    remove              remove a layout

options:
  -h, --help            show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" layout add --help`

```text
usage: explainer.py layout add [-h] [--json JSON | --file FILE]

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" layout replace --help`

```text
usage: explainer.py layout replace [-h] [--json JSON | --file FILE]

options:
  -h, --help   show this help message and exit
  --json JSON  the input as JSON text
  --file FILE  the input as a JSON file; - reads stdin
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" layout remove --help`

```text
usage: explainer.py layout remove [-h] id

positional arguments:
  id

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" judge --help`

```text
usage: explainer.py judge [-h]

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" check --help`

```text
usage: explainer.py check [-h]

options:
  -h, --help  show this help message and exit
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" build --help`

```text
usage: explainer.py build [-h] [--pages-only]

options:
  -h, --help    show this help message and exit
  --pages-only  rewrite the pages and sources only, keeping figures
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" cms --help`

```text
usage: explainer.py cms [-h] [--port PORT]

options:
  -h, --help   show this help message and exit
  --port PORT
```

### `python3 "$HOME/harness/agent-harness/skills/explainer/scripts/explainer.py" import --help`

```text
usage: explainer.py import [-h] source

positional arguments:
  source      the existing deck directory

options:
  -h, --help  show this help message and exit
```

<!-- skillctl commands:end -->
