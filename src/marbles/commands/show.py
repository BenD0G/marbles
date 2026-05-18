"""`marbles show <id>` — print a marble, improvement, or escalation.

Dispatches on the ID prefix:
- `imp-<n>` → improvement
- `esc-<n>` → escalation
- `<project>-<n>` → marble (the default)
"""

from __future__ import annotations

import argparse
import sys

from marbles import config, db, output
from marbles.ids import (
    format_escalation_id,
    format_improvement_id,
    format_marble_id,
    parse_escalation_id,
    parse_improvement_id,
    parse_marble_id,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "show",
        help="Show a marble, improvement, or escalation's full state",
    )
    parser.add_argument("id", help="Marble (e.g. marbles-3), improvement (imp-3), or escalation (esc-3) ID")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        project = config.current_project()
    except config.NotAMarblesProjectError as exc:
        return _fail(str(exc))

    raw = args.id
    if raw.startswith("imp-"):
        return _show_improvement(raw, project)
    if raw.startswith("esc-"):
        return _show_escalation(raw, project)
    return _show_marble(raw, project)


def _show_marble(raw: str, project: str) -> int:
    try:
        m_project, local_id = parse_marble_id(raw)
    except ValueError as exc:
        return _fail(str(exc))

    if m_project != project:
        return _fail(
            f"marble {raw} does not belong to this project ({project!r})."
        )

    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT rowid, title, description, status, "
            "created_at, updated_at, closed_at "
            "FROM marbles WHERE project = ? AND local_id = ?",
            (project, local_id),
        ).fetchone()
        if row is None:
            return _fail(f"marble {raw} does not exist.")

        marble = {
            "id": format_marble_id(project, local_id),
            "title": row["title"],
            "description": row["description"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "closed_at": row["closed_at"],
        }

        blocked_by = [
            format_marble_id(project, r["blocks_local_id"])
            for r in conn.execute(
                "SELECT blocks_local_id FROM deps "
                "WHERE project = ? AND marble_local_id = ? "
                "ORDER BY blocks_local_id",
                (project, local_id),
            )
        ]

        blocks = [
            format_marble_id(project, r["marble_local_id"])
            for r in conn.execute(
                "SELECT marble_local_id FROM deps "
                "WHERE project = ? AND blocks_local_id = ? "
                "ORDER BY marble_local_id",
                (project, local_id),
            )
        ]

        improvements = [
            {
                "id": format_improvement_id(r["rowid"]),
                "description": r["description"],
            }
            for r in conn.execute(
                "SELECT rowid, description FROM improvements "
                "WHERE marble_id = ? AND status = 'open' "
                "ORDER BY rowid",
                (row["rowid"],),
            )
        ]

        escalations = [
            {
                "id": format_escalation_id(r["rowid"]),
                "description": r["description"],
            }
            for r in conn.execute(
                "SELECT rowid, description FROM escalations "
                "WHERE marble_id = ? AND status = 'open' "
                "ORDER BY rowid",
                (row["rowid"],),
            )
        ]
    finally:
        conn.close()

    print(
        output.render_marble(
            marble,
            blocked_by=blocked_by,
            blocks=blocks,
            improvements=improvements,
            escalations=escalations,
        )
    )
    return 0


def _show_improvement(raw: str, project: str) -> int:
    return _show_side_item(
        raw=raw,
        project=project,
        table="improvements",
        kind="improvement",
        parse=parse_improvement_id,
        format_id=format_improvement_id,
        render=output.render_improvement,
    )


def _show_escalation(raw: str, project: str) -> int:
    return _show_side_item(
        raw=raw,
        project=project,
        table="escalations",
        kind="escalation",
        parse=parse_escalation_id,
        format_id=format_escalation_id,
        render=output.render_escalation,
    )


def _show_side_item(
    *,
    raw: str,
    project: str,
    table: str,
    kind: str,
    parse,
    format_id,
    render,
) -> int:
    try:
        rowid = parse(raw)
    except ValueError as exc:
        return _fail(str(exc))

    conn = db.connect()
    try:
        row = conn.execute(
            f"SELECT rowid, project, marble_id, description, status, "
            f"created_at, closed_at FROM {table} WHERE rowid = ?",
            (rowid,),
        ).fetchone()
        if row is None:
            return _fail(f"{kind} {raw} does not exist.")
        if row["project"] != project:
            return _fail(
                f"{kind} {raw} does not belong to this project ({project!r})."
            )

        marble_ref = None
        if row["marble_id"] is not None:
            marble_row = conn.execute(
                "SELECT project, local_id FROM marbles WHERE rowid = ?",
                (row["marble_id"],),
            ).fetchone()
            if marble_row is not None:
                marble_ref = format_marble_id(
                    marble_row["project"], marble_row["local_id"]
                )
    finally:
        conn.close()

    item = {
        "id": format_id(rowid),
        "description": row["description"],
        "status": row["status"],
        "marble_id_external": marble_ref,
        "created_at": row["created_at"],
        "closed_at": row["closed_at"],
    }
    print(render(item))
    return 0


def _fail(message: str) -> int:
    sys.stderr.write(output.render_error(message) + "\n")
    return 1
