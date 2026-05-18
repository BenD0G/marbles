"""marbles CLI entry point.

Subcommands are wired up by importing each command module's `register`
function and calling it with the top-level subparsers object. Later beads
add their commands to `_register_commands` below.
"""

from __future__ import annotations

import argparse
import sys

from marbles import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marbles",
        description="Agent-first issue tracking with project-scoped isolation.",
    )
    parser.add_argument(
        "--version", action="version", version=f"marbles {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    _register_commands(subparsers)
    return parser


def _register_commands(subparsers: argparse._SubParsersAction) -> None:
    """Wire up every subcommand. Subsequent beads append to this function."""
    from marbles.commands import (
        claim,
        close,
        create,
        delete,
        dep,
        escalation,
        improvement,
        init,
        list_cmd,
        ready,
        reopen,
        search,
        show,
        status,
        update,
    )

    init.register(subparsers)
    status.register(subparsers)
    create.register(subparsers)
    show.register(subparsers)
    list_cmd.register(subparsers)
    update.register(subparsers)
    close.register(subparsers)
    delete.register(subparsers)
    reopen.register(subparsers)
    claim.register(subparsers)
    dep.register(subparsers)
    ready.register(subparsers)
    search.register(subparsers)
    improvement.register(subparsers)
    escalation.register(subparsers)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "command", None) is None:
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
