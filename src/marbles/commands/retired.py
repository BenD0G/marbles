"""Retired commands: improvements and escalations.

Neither was ever read back, and choosing between three kinds of record made
filing harder. Everything is now a marble: a note goes in the marble's
description, follow-up work is a new marble, and what needs the human is a
marble with a one-line plain `--needs-you`, shown on the board. The old
tables stay as history (`marbles show imp-N` / `esc-N` still read them).
"""

from __future__ import annotations

import argparse

from marbles.commands._resolve import fail

_IMPROVE = (
    "improvements are retired. A note about a marble goes in its description "
    "(marbles update <id> --description \"...\"); work worth doing is a marble (marbles create)."
)
_RAISE = (
    "escalations are retired. File an ordinary marble saying what the human must do, with a plain "
    "one-line version for the board: marbles create \"<title>\" --description \"<context>\" "
    "--needs-you \"<at most 15 plain words>\" [--step <step-id>]. `marbles needs` lists them."
)

RETIRED = {
    "improve": _IMPROVE,
    "improvements": _IMPROVE,
    "improvement": _IMPROVE,
    "raise": _RAISE,
    "escalations": _RAISE,
    "escalation": _RAISE,
}


def register(subparsers: argparse._SubParsersAction) -> None:
    for name, message in RETIRED.items():
        parser = subparsers.add_parser(name, add_help=False)  # no help=: kept out of the listing
        parser.add_argument("rest", nargs=argparse.REMAINDER)
        parser.set_defaults(func=lambda args, m=message: fail(m))
