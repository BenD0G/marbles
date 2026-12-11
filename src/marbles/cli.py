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
        board,
        claim,
        close,
        create,
        delete,
        dep,
        idea,
        init,
        list_cmd,
        needs,
        ready,
        reopen,
        retired,
        search,
        show,
        status,
        stream,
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
    stream.register(subparsers)
    idea.register(subparsers)
    needs.register(subparsers)
    board.register(subparsers)
    retired.register(subparsers)


# Commands that never change anything; every other successful command may
# have changed the board, so it schedules a publish (a no-op unless the
# project configures one, and skipped when the data is unchanged).
_READ_ONLY = {"show", "list", "ready", "search", "status", "needs", "ideas", "board", "init"}
_READ_ONLY_ACTIONS = {("stream", "list"), ("stream", "show"), ("words", None)}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "command", None) is None:
        parser.print_help()
        return 0
    rc = args.func(args)
    action = getattr(args, "action", None)
    if rc == 0 and args.command not in _READ_ONLY and (args.command, action) not in _READ_ONLY_ACTIONS:
        _schedule_publish()
    return rc


def _schedule_publish() -> None:
    from marbles import config, publish

    try:
        project = config.current_project()
    except Exception:  # not in a project: nothing to publish
        return
    publish.schedule(project)


if __name__ == "__main__":
    sys.exit(main())
