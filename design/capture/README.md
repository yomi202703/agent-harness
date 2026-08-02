# design/capture

One command captures a page at declared states, measures inside it, and
compares the run against a per-platform baseline.

## Install

Playwright is confined to a venv here so the rest of `design/` keeps its
zero-dependency property.

    python3 -m venv design/capture/.venv
    design/capture/.venv/bin/pip install playwright Pillow
    design/capture/.venv/bin/playwright install chromium

## Run

    design/capture/.venv/bin/python design/capture/cli.py --states states.json
    design/capture/.venv/bin/python design/capture/cli.py --states states.json --compare
    design/capture/.venv/bin/python design/capture/cli.py --replay runs/<id>/manifest.json

`--compare` asks whether an unintended change got in, against
`baseline/<os>-<chromium major>/`. `--replay` asks whether the same run
reproduces, against the PNGs the recorded manifest points at. They are
different questions and they have separate flags.

## Layers

| file | owns | knows nothing about |
| --- | --- | --- |
| `states.py` | reading and validating `states.json` | browsers |
| `runner.py` | Playwright, scrolling, settling, probing | file layout |
| `compare.py` | the thresholded pixel diff | the web |
| `sheet.py` | the contact sheet | the web |
| `manifest.py` | the run record | everything else |
| `cli.py` | arguments, orchestration, exit codes | ── |
| `contrast_pixels.py` | WCAG verdicts off the real pixels | how the PNG was made |

Only `runner.py` imports Playwright. The others run on the system
interpreter, which is what lets their tests stay in
`python3 -m unittest discover -s tests`.

## Exit codes

| code | meaning |
| --- | --- |
| 0 | every state captured, every comparison passed |
| 1 | a state failed, or a comparison came back `fail` or `new` |
| 2 | `states.json` did not validate, or Chromium would not start |

A warning (scroll not converged, not settled) never changes the exit code. It
is recorded in the manifest and marked on the contact sheet.
