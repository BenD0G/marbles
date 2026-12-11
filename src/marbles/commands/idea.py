"""`marbles idea` / `marbles ideas`: ideas raised along the way, each ending with a fate.

An idea starts as new, in a stream or unsorted. It ends taken on (it became a
step), parked (kept for later) or dropped, always with a one-line reason, so
nothing raised is lost without a decision.
"""

from __future__ import annotations

import argparse

from marbles import db, output, streams
from marbles.commands._resolve import fail, resolve_project
from marbles.ids import format_idea_id, parse_idea_id


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("idea", help="Record an idea and decide its fate (add, take, park, drop, move, reopen)")
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)

    p = sub.add_parser("add", help="Record an idea (plain, at most 15 words)")
    p.add_argument("text")
    p.add_argument("--stream", help="Stream key (default: unsorted)")
    p.add_argument("--from", dest="origin", default="Agent", help="Who raised it, e.g. Ben (default: Agent)")
    p.add_argument(
        "--verbatim",
        action="store_true",
        help="The human's own words, kept as written (skips the plain-English check). Never for an agent's words.",
    )
    p.add_argument("--source", default="", help="Where it came from, e.g. an inbox item's id; a repeat is skipped")
    p.set_defaults(func=_add)

    for fate, verb in (("take", "Taken on: it became a step"), ("park", "Parked: kept for later"), ("drop", "Dropped")):
        p = sub.add_parser(fate, help=verb)
        p.add_argument("id", help="Idea ID, e.g. idea-4")
        p.add_argument("--why", required=True, help="One plain line, at most 15 words")
        if fate == "take":
            p.add_argument("--step", metavar="<step-id>", help="The step it became")
        p.set_defaults(func=_decide, fate={"take": "taken", "park": "parked", "drop": "dropped"}[fate])

    p = sub.add_parser("move", help="Put an idea in a stream (or --stream none to unsort it)")
    p.add_argument("id")
    p.add_argument("--stream", required=True)
    p.set_defaults(func=_move)

    p = sub.add_parser("reopen", help="Make a decided idea new again")
    p.add_argument("id")
    p.set_defaults(func=_reopen)

    parser = subparsers.add_parser("ideas", help="List ideas (default: undecided ones)")
    parser.add_argument("--stream", help="Only this stream's")
    parser.add_argument("--unsorted", action="store_true", help="Only ideas in no stream")
    parser.add_argument("--all", action="store_true", help="Include decided ideas")
    parser.set_defaults(func=_list)


def _get(conn, project: str, raw: str):
    try:
        rowid = parse_idea_id(raw)
    except ValueError:
        return None
    return conn.execute("SELECT * FROM ideas WHERE rowid = ? AND project = ?", (rowid, project)).fetchone()


def _stream_id(conn, project: str, key: str | None) -> tuple[bool, int | None]:
    if key is None or key == "none":
        return True, None
    row = streams.get_stream(conn, project, key)
    return (row is not None), (row["rowid"] if row else None)


def _add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        ok, stream_id = _stream_id(conn, project, args.stream)
        if not ok:
            return fail(f"stream {args.stream!r} does not exist.")
        if args.source:
            dup = conn.execute(
                "SELECT rowid FROM ideas WHERE project = ? AND source = ?", (project, args.source)
            ).fetchone()
            if dup:
                print(output.confirm("Already recorded", format_idea_id(dup["rowid"])))
                return 0
        if not args.verbatim:
            err = streams.plain_error(conn, project, args.text, "idea", "the idea")
            if err:
                return fail(err)
        with conn:
            cur = conn.execute(
                "INSERT INTO ideas (project, stream_id, text, origin, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (project, stream_id, args.text.strip(), args.origin.strip(), args.source, streams.now_iso()),
            )
    finally:
        conn.close()
    print(output.confirm("Recorded", format_idea_id(cur.lastrowid), args.text.strip()))
    return 0


def _decide(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        idea = _get(conn, project, args.id)
        if idea is None:
            return fail(f"idea {args.id} does not exist.")
        err = streams.plain_error(conn, project, args.why, "why", "--why")
        if err:
            return fail(err)
        step_rowid = None
        if getattr(args, "step", None):
            step = streams.get_step(conn, project, args.step)
            if step is None:
                return fail(f"step {args.step} does not exist.")
            step_rowid = step["rowid"]
            if idea["stream_id"] is None:
                conn.execute("UPDATE ideas SET stream_id = ? WHERE rowid = ?", (step["stream_id"], idea["rowid"]))
        with conn:
            conn.execute(
                "UPDATE ideas SET fate = ?, why = ?, step_id = ?, decided_at = ? WHERE rowid = ?",
                (args.fate, args.why.strip(), step_rowid, streams.now_iso(), idea["rowid"]),
            )
    finally:
        conn.close()
    print(output.confirm({"taken": "Took on", "parked": "Parked", "dropped": "Dropped"}[args.fate], args.id))
    return 0


def _move(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        idea = _get(conn, project, args.id)
        if idea is None:
            return fail(f"idea {args.id} does not exist.")
        ok, stream_id = _stream_id(conn, project, args.stream)
        if not ok:
            return fail(f"stream {args.stream!r} does not exist.")
        with conn:
            conn.execute("UPDATE ideas SET stream_id = ? WHERE rowid = ?", (stream_id, idea["rowid"]))
    finally:
        conn.close()
    print(output.confirm("Moved", args.id, args.stream))
    return 0


def _reopen(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        idea = _get(conn, project, args.id)
        if idea is None:
            return fail(f"idea {args.id} does not exist.")
        with conn:
            conn.execute(
                "UPDATE ideas SET fate = 'new', why = '', step_id = NULL, decided_at = NULL WHERE rowid = ?",
                (idea["rowid"],),
            )
    finally:
        conn.close()
    print(output.confirm("Reopened", args.id))
    return 0


def _list(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        query = (
            "SELECT i.*, s.key AS stream_key FROM ideas i LEFT JOIN streams s ON s.rowid = i.stream_id "
            "WHERE i.project = ?"
        )
        params: list = [project]
        if args.stream:
            if streams.get_stream(conn, project, args.stream) is None:
                return fail(f"stream {args.stream!r} does not exist.")
            query += " AND s.key = ?"
            params.append(args.stream)
        if args.unsorted:
            query += " AND i.stream_id IS NULL"
        if not args.all:
            query += " AND i.fate = 'new'"
        rows = conn.execute(query + " ORDER BY i.rowid", params).fetchall()
    finally:
        conn.close()
    if not rows:
        print("(none)")
        return 0
    print(
        output._columnar(
            ("ID", "FATE", "STREAM", "FROM", "IDEA"),
            [(format_idea_id(r["rowid"]), r["fate"], r["stream_key"] or "-", r["origin"] or "-", r["text"]) for r in rows],
        )
    )
    return 0
