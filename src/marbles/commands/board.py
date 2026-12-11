"""`marbles board` — render the streams board page, and publish it."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from marbles import publish
from marbles.commands._resolve import resolve_project


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "board",
        help="Render the streams board page (and publish it with --publish)",
    )
    parser.add_argument("--out", help="Write the page here (default: ~/.local/state/marbles/board-<project>.html)")
    parser.add_argument("--json", action="store_true", help="Print the board's data as JSON instead")
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish now with the project's board.publish command (even if nothing changed)",
    )
    parser.add_argument("--auto", action="store_true", help=argparse.SUPPRESS)
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    if args.auto:
        return publish.auto(project)
    if args.publish:
        rc = publish.publish(project, only_if_changed=False)
        print("Published the board" if rc == 0 else f"Error: the publish command exited {rc}")
        return rc
    data = publish.board_data(project)
    if args.json:
        print(json.dumps(data, indent=1, ensure_ascii=False))
        return 0
    path = Path(args.out) if args.out else publish.default_page_path(project)
    path.write_text(publish.render_html(data), encoding="utf-8")
    print(f"Wrote {path}")
    return 0
