"""`marbles delete <id> [<id> ...]` — hard-delete one or more marbles.

Unlike `close`, this removes the row entirely. The `next_marble_id`
counter on `projects` ensures the deleted id is never re-issued.

Delete refuses any marble with dep edges in either direction; the agent
must `marbles dep rm` first. The error lists the offending edges.

A bulk delete is atomic: if *any* target has deps or is unknown, *none*
are removed. Confirmation lines include the title and stats so the marble
is recoverable from terminal scrollback if the delete was accidental.
"""

from __future__ import annotations

import argparse
import json
import sys

from marbles import db, output
from marbles.commands._resolve import (
    fail,
    parse_marble_in_project,
    resolve_project,
)


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "delete",
        help="Hard-delete one or more marbles (refuses if they have dep edges)",
    )
    parser.add_argument("ids", nargs="+", help="Marble IDs to delete")
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1

    targets: list[tuple[str, int]] = []
    for raw in args.ids:
        local_id = parse_marble_in_project(raw, project)
        if local_id is None:
            return 1
        targets.append((raw, local_id))

    conn = db.connect()
    try:
        marble_rows: list[tuple[str, int, dict]] = []
        for raw, local_id in targets:
            row = conn.execute(
                "SELECT title, description, filepaths "
                "FROM marbles WHERE project = ? AND local_id = ?",
                (project, local_id),
            ).fetchone()
            if row is None:
                return fail(f"marble {raw} does not exist.")
            marble_rows.append((raw, local_id, dict(row)))

        edges = _collect_edges(conn, project, [t[1] for t in targets])
        if edges:
            sys.stderr.write(_format_edges_error(project, edges))
            return 1

        with conn:
            for _, local_id, _ in marble_rows:
                conn.execute(
                    "DELETE FROM marbles WHERE project = ? AND local_id = ?",
                    (project, local_id),
                )
    finally:
        conn.close()

    for raw, _, row in marble_rows:
        print(_format_deleted_line(raw, row))
    return 0


def _collect_edges(
    conn, project: str, local_ids: list[int]
) -> dict[int, tuple[list[int], list[int]]]:
    """For each target local_id, return ([blocked_by], [blocks]).

    Only includes ids that have at least one edge in either direction.
    """
    out: dict[int, tuple[list[int], list[int]]] = {}
    for local_id in local_ids:
        blocked_by = [
            r["blocks_local_id"]
            for r in conn.execute(
                "SELECT blocks_local_id FROM deps "
                "WHERE project = ? AND marble_local_id = ? "
                "ORDER BY blocks_local_id",
                (project, local_id),
            ).fetchall()
        ]
        blocks = [
            r["marble_local_id"]
            for r in conn.execute(
                "SELECT marble_local_id FROM deps "
                "WHERE project = ? AND blocks_local_id = ? "
                "ORDER BY marble_local_id",
                (project, local_id),
            ).fetchall()
        ]
        if blocked_by or blocks:
            out[local_id] = (blocked_by, blocks)
    return out


def _format_edges_error(
    project: str, edges: dict[int, tuple[list[int], list[int]]]
) -> str:
    from marbles.ids import format_marble_id

    parts = []
    for local_id, (blocked_by, blocks) in edges.items():
        marble_id = format_marble_id(project, local_id)
        parts.append(
            output.render_error(f"marble {marble_id} has dependency edges:")
        )
        if blocked_by:
            ids = ", ".join(format_marble_id(project, b) for b in blocked_by)
            parts.append(f"  blocked by: {ids}")
        if blocks:
            ids = ", ".join(format_marble_id(project, b) for b in blocks)
            parts.append(f"  blocks: {ids}")
    parts.append("remove with `marbles dep rm` before deleting.")
    return "\n".join(parts) + "\n"


def _format_deleted_line(marble_id: str, row: dict) -> str:
    title = row["title"]
    desc_len = len(row["description"] or "")
    try:
        filepaths = json.loads(row["filepaths"] or "[]")
        fp_count = len(filepaths)
    except (TypeError, ValueError):
        fp_count = 0
    return (
        f"Deleted {marble_id}: \"{title}\" "
        f"(description: {desc_len} chars, filepaths: {fp_count})"
    )
