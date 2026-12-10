
from __future__ import annotations

import argparse


def hold_one_line(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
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
