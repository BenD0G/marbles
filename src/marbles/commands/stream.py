"""`marbles stream`, `marbles station`, `marbles step`: the plain-English layer.

A stream is one big goal; stations are its stages; steps are the few things
to do at each station, each delivered by marbles. Every plain field is
checked by `marbles.plain` on write. Progress is never typed: it is worked out
from the marbles (see `marbles.streams`).
"""

from __future__ import annotations

import argparse

from marbles import db, output, plain, streams
from marbles.commands._resolve import fail, parse_marble_in_project, resolve_project
from marbles.ids import format_station_id, format_step_id

# The five lines of "where we are", in plain.NOW_LINES order.
NOW_FLAGS = (
    ("--now", "line_now", "Now: the station, and what is under way."),
    ("--result", "line_result", "Result: the latest measured result, with its numbers and the dates they cover; or 'none yet'."),
    ("--blocking", "line_blocking", "Blocking: each thing in the way of the next station, with its effect; or 'nothing'."),
    ("--next", "line_next", "Next: what happens next, in order; never a date or how long."),
    ("--needs-you", "line_needs", "Needs you: what the human must do now; or 'nothing yet', and what comes to them later."),
)

_STEP_MARK = {"done": "done", "doing": "doing", "you": "NEEDS YOU", "wait": "waits", "next": "next", "dropped": "dropped"}


def register(subparsers: argparse._SubParsersAction) -> None:
    _register_stream(subparsers)
    _register_station(subparsers)
    _register_step(subparsers)


# ===== stream =====


def _register_stream(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("stream", help="Big goals the human follows on the board (add, list, show, now, update)")
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)

    p = sub.add_parser("add", help="Start a stream (agree its goal and stations with the human)")
    p.add_argument("key", help="Short lower-case key, e.g. five-minute")
    p.add_argument("--name", required=True, help="Plain name, at most 5 words")
    p.add_argument("--goal", required=True, help="The goal in one plain sentence, at most 25 words")
    p.add_argument("--colour", default="", help="Line colour, e.g. #0b3fd6 (default: from a palette)")
    p.set_defaults(func=_stream_add)

    p = sub.add_parser("list", help="List streams with their progress")
    p.add_argument("--all", action="store_true", help="Include finished and dropped streams")
    p.set_defaults(func=_stream_list)

    p = sub.add_parser("show", help="A stream's stations, steps, marbles, needs and ideas")
    p.add_argument("key")
    p.set_defaults(func=_stream_show)

    p = sub.add_parser(
        "now", help="Rewrite 'where we are': five labelled lines, at most 16 words each and 60 in all"
    )
    p.add_argument("key")
    p.add_argument("text", nargs="?", help=argparse.SUPPRESS)  # the old one-paragraph form: refused
    for flag, dest, what in NOW_FLAGS:
        p.add_argument(flag, dest=dest, metavar="<plain line>", help=what)
    p.set_defaults(func=_stream_now)

    p = sub.add_parser("update", help="Change a stream's name, goal, colour, status or order")
    p.add_argument("key")
    p.add_argument("--name")
    p.add_argument("--goal")
    p.add_argument("--colour")
    p.add_argument("--status", choices=("active", "done", "dropped"))
    p.add_argument("--position", type=int, help="Order on the board (lower first)")
    p.set_defaults(func=_stream_update)


def _stream_add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    if not streams.KEY_RE.match(args.key):
        return fail(
            f"stream key {args.key!r} must be 2-30 lower-case letters, digits and dashes, "
            "starting and ending with a letter (e.g. five-minute)."
        )
    conn = db.connect()
    try:
        if streams.get_stream(conn, project, args.key) is not None:
            return fail(f"stream {args.key!r} already exists.")
        for value, kind, field in ((args.name, "name", "--name"), (args.goal, "goal", "--goal")):
            err = streams.plain_error(conn, project, value, kind, field)
            if err:
                return fail(err)
        count = conn.execute("SELECT COUNT(*) AS n FROM streams WHERE project = ?", (project,)).fetchone()["n"]
        colour = args.colour or streams.PALETTE[count % len(streams.PALETTE)]
        now = streams.now_iso()
        with conn:
            conn.execute(
                "INSERT INTO streams (project, key, name, goal, colour, position, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (project, args.key, args.name.strip(), args.goal.strip(), colour, count + 1, now, now),
            )
    finally:
        conn.close()
    print(output.confirm("Created stream", args.key, args.name.strip()))
    return 0


def _stream_list(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        board = streams.Board(conn, project)
    finally:
        conn.close()
    rows = []
    for s in board.streams:
        if s["status"] != "active" and not args.all:
            continue
        steps = [sp for sp in board.stream_steps(s) if sp["status"] != "dropped"]
        done = sum(1 for sp in steps if sp["status"] == "done")
        needs = len(board.needs_rows(board.stream_members(s), ready=True))
        rows.append((s["key"], s["status"], f"{done}/{len(steps)}", str(needs), s["name"]))
    if not rows:
        print("(none)")
        return 0
    print(output._columnar(("KEY", "STATUS", "STEPS DONE", "NEEDS YOU", "NAME"), rows))
    return 0


def _stream_show(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        board = streams.Board(conn, project)
    finally:
        conn.close()
    stream = next((s for s in board.streams if s["key"] == args.key), None)
    if stream is None:
        return fail(f"stream {args.key!r} does not exist.")
    print(render_stream(board, stream))
    return 0


def render_stream(board: streams.Board, stream: dict) -> str:
    lines = [f"{stream['key']} [{stream['status']}] {stream['name']}", f"Goal: {stream['goal']}"]
    if stream["now"]:
        members = board.stream_members(stream)
        since = sum(
            1 for m in members if board.marbles[m]["closed_at"] and board.marbles[m]["closed_at"] > (stream["now_at"] or "")
        )
        head = f"Where we are (written {stream['now_at']}; {since} marbles closed since):"
        labelled = plain.split_now(stream["now"])
        if labelled:
            lines.append(head)
            lines.extend(f"  {label}: {text}" for label, text in labelled)
        else:
            lines.append(f"{head} {stream['now']}")
    else:
        lines.append("Where we are: (not written: `marbles stream now <key> --now ... --needs-you ...`)")
    for st in board.stations:
        if st["stream_id"] != stream["rowid"]:
            continue
        lines.append("")
        lines.append(f"{format_station_id(st['rowid'])} {st['name']} [{board.station_status(st)}]")
        steps = [sp for sp in board.steps if sp["station_id"] == st["rowid"]]
        if not steps:
            lines.append("  (no steps)")
        for sp in steps:
            mark = _STEP_MARK[sp["status"]]
            if sp["status"] == "wait":
                mark += " on " + ", ".join(format_step_id(w) for w in sorted(sp["waits"]))
            if sp["state"] != "auto":
                mark += " (set by hand)"
            if sp["yours_later"]:
                mark += "; the human's later"
            lines.append(f"  {format_step_id(sp['rowid'])} [{mark}] {sp['text']}")
            if sp["note"]:
                lines.append(f"      note: {sp['note']}")
            direct = ", ".join(board.mid(m) for m in sorted(sp["direct"])) or "(none)"
            lines.append(f"      marbles: {direct}  ({sp['closed']} of {sp['total']} closed, counting what they wait on)")
            open_rolled = sorted(m for m in sp["rolled"] if board.marbles[m]["status"] != "closed")
            if open_rolled:
                lines.append("      also counts (open, blocking its marbles): " + ", ".join(board.mid(m) for m in open_rolled))
    needs = board.needs_rows(board.stream_members(stream), ready=None)
    lines.append("")
    lines.append(
        output._list_block(
            "Needs the human",
            [f"{n['id']}: {n['text']}" + ("" if n["ready"] else " (later: blocked)") for n in needs],
        )
    )
    ideas = board.stream_ideas(stream, recent_only=False)
    lines.append(
        output._list_block(
            "Ideas", [f"{i['id']} [{i['fate']}] {i['text']}" + (f" ({i['why']})" if i["why"] else "") for i in ideas]
        )
    )
    loose = board.loose_followups(stream)
    lines.append(
        output._list_block(
            "Follow-ups under no step (place them: `marbles update <id> --step <step>`)",
            [f"{board.mid(m)}: {board.marbles[m]['title']}" for m in loose],
        )
    )
    return "\n".join(lines)


def _stream_now(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        if streams.get_stream(conn, project, args.key) is None:
            return fail(f"stream {args.key!r} does not exist.")
        lines = [getattr(args, dest) for _, dest, _ in NOW_FLAGS]
        if args.text is not None or any(line is None for line in lines):
            return fail(
                "'where we are' is five labelled lines: pass --now, --result, --blocking, --next and "
                "--needs-you, each at most 16 plain words and 60 in all. Where there is nothing to say, "
                "say so ('none yet', 'nothing')."
            )
        problems = plain.check_now(lines, streams.allowed_words(conn, project))
        if problems:
            return fail(plain.refusal("where we are", "now", problems))
        now = streams.now_iso()
        with conn:
            conn.execute(
                "UPDATE streams SET now = ?, now_at = ?, updated_at = ? WHERE project = ? AND key = ?",
                (plain.join_now(lines), now, now, project, args.key),
            )
    finally:
        conn.close()
    print(output.confirm("Updated", args.key, "where we are"))
    return 0


def _stream_update(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    sets, params = [], []
    conn = db.connect()
    try:
        if streams.get_stream(conn, project, args.key) is None:
            return fail(f"stream {args.key!r} does not exist.")
        for value, kind, col in ((args.name, "name", "name"), (args.goal, "goal", "goal")):
            if value is not None:
                err = streams.plain_error(conn, project, value, kind, f"--{col}")
                if err:
                    return fail(err)
                sets.append(f"{col} = ?")
                params.append(value.strip())
        for value, col in ((args.colour, "colour"), (args.status, "status"), (args.position, "position")):
            if value is not None:
                sets.append(f"{col} = ?")
                params.append(value)
        if not sets:
            return fail("nothing to update (pass --name, --goal, --colour, --status or --position)")
        sets.append("updated_at = ?")
        params.extend([streams.now_iso(), project, args.key])
        with conn:
            conn.execute(f"UPDATE streams SET {', '.join(sets)} WHERE project = ? AND key = ?", params)
    finally:
        conn.close()
    print(output.confirm("Updated", args.key))
    return 0


# ===== station =====


def _register_station(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("station", help="A stream's stages (add, update, rm)")
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)

    p = sub.add_parser("add", help="Add a station to a stream (agree stations with the human)")
    p.add_argument("stream", help="Stream key")
    p.add_argument("name", help="Plain name, at most 5 words")
    p.add_argument("--before", metavar="<stn-id>", help="Put it before this station (default: last)")
    p.set_defaults(func=_station_add)

    p = sub.add_parser("update", help="Rename or move a station")
    p.add_argument("id", help="Station ID, e.g. stn-3")
    p.add_argument("--name")
    p.add_argument("--before", metavar="<stn-id>")
    p.set_defaults(func=_station_update)

    p = sub.add_parser("rm", help="Remove an empty station")
    p.add_argument("id")
    p.set_defaults(func=_station_rm)


def _station_add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        stream = streams.get_stream(conn, project, args.stream)
        if stream is None:
            return fail(f"stream {args.stream!r} does not exist.")
        err = streams.plain_error(conn, project, args.name, "station", "the station name")
        if err:
            return fail(err)
        with conn:
            position = streams.next_position(conn, "stations", "stream_id", stream["rowid"])
            if args.before:
                before = streams.get_station(conn, project, args.before)
                if before is None or before["stream_id"] != stream["rowid"]:
                    return fail(f"--before {args.before} is not a station of {args.stream!r}.")
                position = before["position"]
                streams.insert_at(conn, "stations", "stream_id", stream["rowid"], position)
            cur = conn.execute(
                "INSERT INTO stations (stream_id, name, position, created_at) VALUES (?, ?, ?, ?)",
                (stream["rowid"], args.name.strip(), position, streams.now_iso()),
            )
            new_id = format_station_id(cur.lastrowid)
    finally:
        conn.close()
    print(output.confirm("Created", new_id, args.name.strip()))
    return 0


def _station_update(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    if args.name is None and args.before is None:
        return fail("nothing to update (pass --name or --before)")
    conn = db.connect()
    try:
        st = streams.get_station(conn, project, args.id)
        if st is None:
            return fail(f"station {args.id} does not exist.")
        if args.name is not None:
            err = streams.plain_error(conn, project, args.name, "station", "--name")
            if err:
                return fail(err)
        before = None
        if args.before is not None:
            before = streams.get_station(conn, project, args.before)
            if before is None or before["stream_id"] != st["stream_id"]:
                return fail(f"--before {args.before} is not a station of the same stream.")
        with conn:
            if args.name is not None:
                conn.execute("UPDATE stations SET name = ? WHERE rowid = ?", (args.name.strip(), st["rowid"]))
            if before is not None:
                streams.insert_at(conn, "stations", "stream_id", st["stream_id"], before["position"])
                conn.execute("UPDATE stations SET position = ? WHERE rowid = ?", (before["position"], st["rowid"]))
    finally:
        conn.close()
    print(output.confirm("Updated", args.id))
    return 0


def _station_rm(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        st = streams.get_station(conn, project, args.id)
        if st is None:
            return fail(f"station {args.id} does not exist.")
        n = conn.execute("SELECT COUNT(*) AS n FROM steps WHERE station_id = ?", (st["rowid"],)).fetchone()["n"]
        if n:
            return fail(f"station {args.id} still has {n} steps: move or remove them first.")
        with conn:
            conn.execute("DELETE FROM stations WHERE rowid = ?", (st["rowid"],))
    finally:
        conn.close()
    print(output.confirm("Removed", args.id))
    return 0


# ===== step =====


def _register_step(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser("step", help="A station's steps (add, update, rm)")
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)

    p = sub.add_parser("add", help="Add a step to a station")
    p.add_argument("station", help="Station ID, e.g. stn-3")
    p.add_argument("text", help="Plain step, at most 10 words")
    p.add_argument("--note", default="", help="Plain note shown under it, at most 15 words")
    p.add_argument("--marble", action="append", default=[], metavar="<id>", help="Marble that delivers it (repeat)")
    p.add_argument("--before", metavar="<step-id>", help="Put it before this step (default: last)")
    p.set_defaults(func=_step_add)

    p = sub.add_parser("update", help="Reword, annotate, move or close a step by hand")
    p.add_argument("id", help="Step ID, e.g. step-12")
    p.add_argument("--text")
    p.add_argument("--note", help="Plain note; '' clears it")
    p.add_argument(
        "--state",
        choices=("auto", "done", "dropped"),
        help="auto (worked out from its marbles), or done/dropped by hand for a step with no marbles",
    )
    p.add_argument("--station", metavar="<stn-id>", help="Move it to the end of this station")
    p.add_argument("--before", metavar="<step-id>", help="Move it before this step")
    p.set_defaults(func=_step_update)

    p = sub.add_parser("rm", help="Remove a step (its marbles stay, under no step)")
    p.add_argument("id")
    p.set_defaults(func=_step_rm)


def _step_add(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    locals_: list[int] = []
    for raw in args.marble:
        local_id = parse_marble_in_project(raw, project)
        if local_id is None:
            return 1
        locals_.append(local_id)
    conn = db.connect()
    try:
        st = streams.get_station(conn, project, args.station)
        if st is None:
            return fail(f"station {args.station} does not exist.")
        err = streams.plain_error(conn, project, args.text, "step", "the step")
        if not err and args.note:
            err = streams.plain_error(conn, project, args.note, "note", "--note")
        if err:
            return fail(err)
        for raw, local_id in zip(args.marble, locals_):
            if conn.execute("SELECT 1 FROM marbles WHERE project = ? AND local_id = ?", (project, local_id)).fetchone() is None:
                return fail(f"marble {raw} does not exist.")
        now = streams.now_iso()
        with conn:
            position = streams.next_position(conn, "steps", "station_id", st["rowid"])
            if args.before:
                before = streams.get_step(conn, project, args.before)
                if before is None or before["station_id"] != st["rowid"]:
                    return fail(f"--before {args.before} is not a step of {args.station}.")
                position = before["position"]
                streams.insert_at(conn, "steps", "station_id", st["rowid"], position)
            cur = conn.execute(
                "INSERT INTO steps (station_id, text, note, position, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (st["rowid"], args.text.strip(), args.note.strip(), position, now, now),
            )
            step_rowid = cur.lastrowid
            for local_id in locals_:
                conn.execute(
                    "UPDATE marbles SET step_id = ?, updated_at = ? WHERE project = ? AND local_id = ?",
                    (step_rowid, now, project, local_id),
                )
    finally:
        conn.close()
    print(output.confirm("Created", format_step_id(step_rowid), args.text.strip()))
    return 0


def _step_update(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    if all(v is None for v in (args.text, args.note, args.state, args.station, args.before)):
        return fail("nothing to update (pass --text, --note, --state, --station or --before)")
    conn = db.connect()
    try:
        sp = streams.get_step(conn, project, args.id)
        if sp is None:
            return fail(f"step {args.id} does not exist.")
        sets, params = [], []
        if args.text is not None:
            err = streams.plain_error(conn, project, args.text, "step", "--text")
            if err:
                return fail(err)
            sets.append("text = ?")
            params.append(args.text.strip())
        if args.note is not None:
            if args.note.strip():
                err = streams.plain_error(conn, project, args.note, "note", "--note")
                if err:
                    return fail(err)
            sets.append("note = ?")
            params.append(args.note.strip())
        now = streams.now_iso()
        if args.state is not None:
            sets.append("state = ?")
            params.append(args.state)
            sets.append("done_at = ?")
            params.append(now if args.state == "done" else None)
        station_id, position = sp["station_id"], None
        if args.station is not None:
            st = streams.get_station(conn, project, args.station)
            if st is None:
                return fail(f"station {args.station} does not exist.")
            station_id = st["rowid"]
            position = streams.next_position(conn, "steps", "station_id", station_id)
        if args.before is not None:
            before = streams.get_step(conn, project, args.before)
            if before is None:
                return fail(f"step {args.before} does not exist.")
            station_id, position = before["station_id"], before["position"]
        with conn:
            if position is not None:
                if args.before is not None:
                    streams.insert_at(conn, "steps", "station_id", station_id, position)
                sets += ["station_id = ?", "position = ?"]
                params += [station_id, position]
            sets.append("updated_at = ?")
            params += [now, sp["rowid"]]
            conn.execute(f"UPDATE steps SET {', '.join(sets)} WHERE rowid = ?", params)
    finally:
        conn.close()
    print(output.confirm("Updated", args.id))
    return 0


def _step_rm(args: argparse.Namespace) -> int:
    project = resolve_project()
    if project is None:
        return 1
    conn = db.connect()
    try:
        sp = streams.get_step(conn, project, args.id)
        if sp is None:
            return fail(f"step {args.id} does not exist.")
        with conn:
            conn.execute("UPDATE marbles SET step_id = NULL WHERE step_id = ?", (sp["rowid"],))
            conn.execute("UPDATE ideas SET step_id = NULL WHERE step_id = ?", (sp["rowid"],))
            conn.execute("DELETE FROM steps WHERE rowid = ?", (sp["rowid"],))
    finally:
        conn.close()
    print(output.confirm("Removed", args.id))
    return 0
