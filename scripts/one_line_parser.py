"""An argparse parser that answers a wrong command line with one line.

docs/specs/error-text.md item 7: for a wrong command line the parser prints
one line, the program's name and argparse's message as argparse words it,
and no usage text. Where the running argparse knows `suggest_on_error` and
`color` (Python 3.14 on), the parser holds the first true and the second
false, so a mistyped choice gets argparse's guess and no colour code reaches
the line. Subparsers made from its subparsers action are of its class unless
that action is given another, so they hold the same.
"""

from __future__ import annotations

import argparse


def hold_one_line(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Set `suggest_on_error` true and `color` false where argparse has them."""
    if hasattr(parser, "suggest_on_error"):
        parser.suggest_on_error = True
    if hasattr(parser, "color"):
        parser.color = False
    return parser


class OneLineParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hold_one_line(self)

    def error(self, message):
        self.exit(2, f"{self.prog}: error: {message}\n")
