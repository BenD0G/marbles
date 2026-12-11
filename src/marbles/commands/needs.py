"""`marbles needs` (what waits on the human) and `marbles words` (plain-English allowlist)."""

from __future__ import annotations

import argparse

from marbles import db, output, plain, streams
from marbles.commands._resolve import fail, resolve_project


def register(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "needs",
        help="List open marbles that need the human (set with create/update --needs-you)",
    )
    parser.set_defaults(func=_needs)

    parser = subparsers.add_parser("words", help="Words the plain-English check allows here (list, add, rm)")
    sub = parser.add_subparsers(dest="action", metavar="<action>")
    p = sub.add_parser("add", help="Allow words the human uses (an acronym, a name)")
    p.add_argument("words", nargs="+")
    p.set_defaults(func=_words_add)
    p = sub.add_parser("rm", help="Stop allowing words")
    p.add_argument("words", nargs="+")
    p.set_defaults(func=_words_rm)
    parser.set_defaults(func=_words_list)


def _needs(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        board = streams.Board(conn, project)
    finally:
        conn.close()
    rows = []
    for m, row in sorted(board.marbles.items()):
        if row["status"] == "closed" or not row["needs_you"]:
            continue
        keys = ", ".join(s["key"] for s in board.stream_of_marble(m)) or "-"
        when = "now" if board.is_ready(m) else "later"
        rows.append((board.mid(m), when, keys, row["needs_you"]))
    print(output._columnar(("ID", "WHEN", "STREAM", "NEEDS"), rows) if rows else "(none)")
    return 0


def _words_list(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        words = sorted(streams.allowed_words(conn, project), key=str.lower)
    finally:
        conn.close()
    print("Allowed here: " + (", ".join(words) if words else "(none)"))
    print("Always allowed: " + ", ".join(sorted(plain.DEFAULT_WORDS)))
    return 0


def _words_add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    bad = [w for w in args.words if not w.strip() or " " in w.strip()]
    if bad:
        return fail(f"one word at a time, without spaces: {bad!r}")
    conn = db.connect()
    try:
        with conn:
            for w in args.words:
                conn.execute("INSERT OR IGNORE INTO plain_words (project, word) VALUES (?, ?)", (project, w.strip()))
    finally:
        conn.close()
    print(output.confirm("Allowed", ", ".join(w.strip() for w in args.words)))
    return 0


def _words_rm(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        with conn:
            for w in args.words:
                conn.execute("DELETE FROM plain_words WHERE project = ? AND word = ?", (project, w.strip()))
    finally:
        conn.close()
    print(output.confirm("Removed", ", ".join(w.strip() for w in args.words)))
    return 0
