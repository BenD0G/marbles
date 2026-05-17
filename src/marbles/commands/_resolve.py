"""Shared resolution helpers for command modules.

Most subcommands begin with the same three steps: resolve the project from
the walked-up `.marbles/config`, parse the marble ID the user passed, and
verify it belongs to the current project. These helpers centralize that
flow and the error reporting that goes with it.
"""

from __future__ import annotations

import sys

from marbles import config, output
from marbles.ids import parse_marble_id


def resolve_project() -> str | None:
    """Return the current project, or print an error and return None."""
    try:
        return config.current_project()
    except config.NotAMarblesProjectError as exc:
        sys.stderr.write(output.render_error(str(exc)) + "\n")
        return None


def parse_marble_in_project(raw: str, project: str) -> int | None:
    """Parse a marble ID and verify it's in `project`. Returns local_id or None."""
    try:
        m_project, local_id = parse_marble_id(raw)
    except ValueError as exc:
        sys.stderr.write(output.render_error(str(exc)) + "\n")
        return None
    if m_project != project:
        sys.stderr.write(
            output.render_error(
                f"marble {raw} does not belong to this project ({project!r})."
            )
            + "\n"
        )
        return None
    return local_id


def fail(message: str) -> int:
    sys.stderr.write(output.render_error(message) + "\n")
    return 1
