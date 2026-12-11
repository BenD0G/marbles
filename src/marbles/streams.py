"""Streams: the plain-English layer over a project's marbles.

A stream is one big goal. Its stations are the stages from here to the goal,
and each station holds a few steps. A marble belongs to at most one step
(`marbles.step_id`). Nothing about progress is typed by hand: a step's state is
worked out from its marbles every time the board is read.

A step's marbles are the ones assigned to it plus, through the dependency
graph, the open marbles they wait on that no other step claims (a closed
blocker counts too, but the walk stops there). A blocker assigned to another
step makes this step wait on that one.

A marble that needs the human counts as needing them now only once nothing
blocks it; until then it is theirs "later" and the board says what it waits on.

State of a step, first match wins:
  dropped / done   set by hand (`marbles step update --state`)
  you              an open, unblocked marble of the step needs the human
  done             it has marbles and all are closed
  doing            one of its marbles is in progress
  wait             it waits on another step's open marble
  next             anything else
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone

from marbles import plain
from marbles.ids import (
    format_idea_id,
    format_marble_id,
    format_station_id,
    format_step_id,
    parse_station_id,
    parse_step_id,
)

PALETTE = ("#0b3fd6", "#00875a", "#a1006b", "#e07800", "#6a3fc8", "#00838f", "#b33b00", "#55620a")
KEY_RE = re.compile(r"^[a-z][a-z0-9-]{0,28}[a-z]$")
RECENT_DAYS = 30
LATELY_MAX = 10


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ----- plain-English checks -----


def allowed_words(conn: sqlite3.Connection, project: str) -> set[str]:
    return {r["word"] for r in conn.execute("SELECT word FROM plain_words WHERE project = ?", (project,))}


def plain_error(conn: sqlite3.Connection, project: str, value: str, kind: str, field: str) -> str | None:
    """None if `value` passes the plain-English check, else the refusal."""
    problems = plain.check(value, kind, allowed_words(conn, project))
    return plain.refusal(field, kind, problems) if problems else None


# ----- lookups -----


def get_stream(conn: sqlite3.Connection, project: str, key: str):
    return conn.execute("SELECT * FROM streams WHERE project = ? AND key = ?", (project, key)).fetchone()


def get_station(conn: sqlite3.Connection, project: str, raw: str):
    """The station row (with its stream's key) if `raw` names one in `project`."""
    try:
        rowid = parse_station_id(raw)
    except ValueError:
        return None
    return conn.execute(
        "SELECT st.*, s.key AS stream_key FROM stations st JOIN streams s ON s.rowid = st.stream_id "
        "WHERE st.rowid = ? AND s.project = ?",
        (rowid, project),
    ).fetchone()


def get_step(conn: sqlite3.Connection, project: str, raw: str):
    """The step row (with its station and stream) if `raw` names one in `project`."""
    try:
        rowid = parse_step_id(raw)
    except ValueError:
        return None
    return conn.execute(
        "SELECT sp.*, st.name AS station_name, st.stream_id, s.key AS stream_key "
        "FROM steps sp JOIN stations st ON st.rowid = sp.station_id "
        "JOIN streams s ON s.rowid = st.stream_id WHERE sp.rowid = ? AND s.project = ?",
        (rowid, project),
    ).fetchone()


def next_position(conn: sqlite3.Connection, table: str, parent_col: str, parent_id: int) -> int:
    row = conn.execute(
        f"SELECT COALESCE(MAX(position), 0) + 1 AS p FROM {table} WHERE {parent_col} = ?", (parent_id,)
    ).fetchone()
    return row["p"]


def insert_at(conn: sqlite3.Connection, table: str, parent_col: str, parent_id: int, before_position: int) -> None:
    """Make room at `before_position` by shifting the later rows down one."""
    conn.execute(
        f"UPDATE {table} SET position = position + 1 WHERE {parent_col} = ? AND position >= ?",
        (parent_id, before_position),
    )


# ----- the board -----


def _parse(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts) if ts else None


class Board:
    """Everything the board shows for one project, worked out from the DB."""

    def __init__(self, conn: sqlite3.Connection, project: str) -> None:
        self.project = project
        self.marbles = {
            r["local_id"]: dict(r)
            for r in conn.execute(
                "SELECT local_id, title, status, step_id, needs_you, created_at, updated_at, closed_at "
                "FROM marbles WHERE project = ?",
                (project,),
            )
        }
        self.blockers: dict[int, list[int]] = {}
        self.dependents: dict[int, list[int]] = {}
        for r in conn.execute("SELECT marble_local_id, blocks_local_id FROM deps WHERE project = ?", (project,)):
            self.blockers.setdefault(r["marble_local_id"], []).append(r["blocks_local_id"])
            self.dependents.setdefault(r["blocks_local_id"], []).append(r["marble_local_id"])
        self.streams = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM streams WHERE project = ? ORDER BY status = 'active' DESC, position, rowid", (project,)
            )
        ]
        stream_ids = [s["rowid"] for s in self.streams]
        marks = ",".join("?" * len(stream_ids)) or "NULL"
        self.stations = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM stations WHERE stream_id IN ({marks}) ORDER BY position, rowid", stream_ids
            )
        ]
        station_ids = [s["rowid"] for s in self.stations]
        marks = ",".join("?" * len(station_ids)) or "NULL"
        self.steps = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM steps WHERE station_id IN ({marks}) ORDER BY position, rowid", station_ids
            )
        ]
        self.ideas = [
            dict(r) for r in conn.execute("SELECT * FROM ideas WHERE project = ? ORDER BY rowid", (project,))
        ]
        self.words = sorted(allowed_words(conn, project), key=str.lower)

        self.step_by_id = {s["rowid"]: s for s in self.steps}
        self.station_by_id = {s["rowid"]: s for s in self.stations}
        self.stream_by_id = {s["rowid"]: s for s in self.streams}
        for step in self.steps:
            self._work_out(step)
        # which steps each marble counts towards
        self.marble_steps: dict[int, list[int]] = {}
        for step in self.steps:
            for m in step["direct"] | step["rolled"]:
                self.marble_steps.setdefault(m, []).append(step["rowid"])

    def is_ready(self, local_id: int) -> bool:
        return all(
            self.marbles[b]["status"] == "closed" for b in self.blockers.get(local_id, ()) if b in self.marbles
        )

    def open_blocker_steps(self, local_id: int) -> list[str]:
        """Plain texts of the steps (or titles of unplaced marbles) blocking a marble."""
        out = []
        for b in self.blockers.get(local_id, ()):
            row = self.marbles.get(b)
            if not row or row["status"] == "closed":
                continue
            sids = self.marble_steps.get(b, [])
            text = self.step_by_id[sids[0]]["text"] if sids else "other work"
            if text not in out:
                out.append(text)
        return out

    # --- per step ---

    def _work_out(self, step: dict) -> None:
        sid = step["rowid"]
        direct = {m for m, row in self.marbles.items() if row["step_id"] == sid}
        rolled: set[int] = set()
        waits: set[int] = set()
        stack = [m for m in direct if self.marbles[m]["status"] != "closed"]
        seen = set(direct)
        while stack:
            m = stack.pop()
            for b in self.blockers.get(m, ()):
                if b in seen or b not in self.marbles:
                    continue
                seen.add(b)
                row = self.marbles[b]
                if row["step_id"] is not None and row["step_id"] != sid:
                    if row["status"] != "closed":
                        waits.add(row["step_id"])
                    continue
                rolled.add(b)
                if row["status"] != "closed":
                    stack.append(b)
        members = list(direct | rolled)
        rows = [self.marbles[m] for m in members]
        open_rows = [r for r in rows if r["status"] != "closed"]
        doing = [r for r in rows if r["status"] == "in_progress"]

        if step["state"] in ("done", "dropped"):
            status = step["state"]
        elif any(r["needs_you"] and self.is_ready(m) for m, r in zip(members, rows) if r["status"] != "closed"):
            status = "you"
        elif rows and not open_rows:
            status = "done"
        elif doing:
            status = "doing"
        elif waits:
            status = "wait"
        else:
            status = "next"

        done_at = None
        if status == "done":
            done_at = step["done_at"] if step["state"] == "done" else max((r["closed_at"] or "") for r in rows) or None
        step.update(
            direct=direct,
            rolled=rolled,
            waits=waits,
            status=status,
            done_at_derived=done_at,
            closed=sum(1 for r in rows if r["status"] == "closed"),
            total=len(rows),
            # the last change anywhere in the step: a closed piece counts as movement
            quiet_since=max((max(r["updated_at"], r["closed_at"] or "") for r in rows), default=None),
            yours_later=any(
                r["needs_you"] and r["status"] != "closed" and not self.is_ready(m) for m, r in zip(members, rows)
            ),
        )

    def stream_steps(self, stream: dict) -> list[dict]:
        return [
            sp
            for st in self.stations
            if st["stream_id"] == stream["rowid"]
            for sp in self.steps
            if sp["station_id"] == st["rowid"]
        ]

    def station_status(self, station: dict) -> str:
        states = [sp["status"] for sp in self.steps if sp["station_id"] == station["rowid"]]
        live = [s for s in states if s != "dropped"]
        if not live:
            return "done" if states else "next"
        if all(s == "done" for s in live):
            return "done"
        if "doing" in live:
            return "now"
        first = next(s for s in live if s != "done")
        return "you" if first == "you" else "next"

    def stream_members(self, stream: dict) -> set[int]:
        out: set[int] = set()
        for sp in self.stream_steps(stream):
            out |= sp["direct"] | sp["rolled"]
        return out

    def loose_followups(self, stream: dict, newer_only: bool = False) -> list[int]:
        """Open marbles that wait on this stream's marbles but sit under no step.

        newer_only keeps those filed since the stream started: older ones were
        there when it was mapped and left out on purpose.
        """
        members = self.stream_members(stream)
        out = set()
        for m in members:
            for d in self.dependents.get(m, ()):
                row = self.marbles.get(d)
                if row and row["status"] != "closed" and d not in self.marble_steps:
                    if newer_only and row["created_at"] < stream["created_at"]:
                        continue
                    out.add(d)
        return sorted(out)

    def stream_of_marble(self, local_id: int) -> list[dict]:
        seen = []
        for sid in self.marble_steps.get(local_id, ()):
            stream = self.stream_by_id[self.station_by_id[self.step_by_id[sid]["station_id"]]["stream_id"]]
            if stream not in seen:
                seen.append(stream)
        return seen

    # --- output ---

    def mid(self, local_id: int) -> str:
        return format_marble_id(self.project, local_id)

    def needs_rows(self, members: set[int] | None, *, ready: bool | None = True) -> list[dict]:
        """Open needs-you marbles in `members` (None: those in no stream).

        ready=True: only those nothing blocks (they need the human now);
        False: only blocked ones (later); None: both.
        """
        out = []
        for m, row in sorted(self.marbles.items()):
            if row["status"] == "closed" or not row["needs_you"]:
                continue
            in_stream = m in self.marble_steps
            if not ((members is None and not in_stream) or (members is not None and m in members)):
                continue
            is_ready = self.is_ready(m)
            if ready is not None and is_ready != ready:
                continue
            out.append(
                {
                    "id": self.mid(m),
                    "text": row["needs_you"],
                    "since": row["created_at"],
                    "ready": is_ready,
                    "after": [] if is_ready else self.open_blocker_steps(m),
                }
            )
        return out

    def lately(self, stream: dict) -> list[dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS)
        events = []
        for sp in self.stream_steps(stream):
            if sp["status"] == "done" and sp["done_at_derived"]:
                events.append((sp["done_at_derived"], sp["text"]))
        for idea in self.ideas:
            if idea["stream_id"] == stream["rowid"] and idea["decided_at"] and idea["fate"] != "new":
                verb = {"taken": "Taken on", "parked": "Parked", "dropped": "Dropped"}[idea["fate"]]
                events.append((idea["decided_at"], f"{verb}: {idea['text']}"))
        for m in self.stream_members(stream):
            row = self.marbles[m]
            if row["needs_you"] and row["status"] == "closed" and row["closed_at"]:
                events.append((row["closed_at"], f"Answered: {row['needs_you']}"))
        events = [(at, t) for at, t in events if _parse(at) and _parse(at) >= cutoff]
        events.sort(key=lambda e: e[0], reverse=True)
        return [{"at": at, "text": t} for at, t in events[:LATELY_MAX]]

    def idea_dict(self, idea: dict) -> dict:
        return {
            "id": format_idea_id(idea["rowid"]),
            "text": idea["text"],
            "origin": idea["origin"],
            "fate": idea["fate"],
            "why": idea["why"],
            "at": idea["created_at"],
            "decided_at": idea["decided_at"],
        }

    def stream_ideas(self, stream: dict, *, recent_only: bool) -> list[dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS)
        order = {"new": 0, "parked": 1, "taken": 2, "dropped": 3}
        out = []
        for idea in self.ideas:
            if idea["stream_id"] != stream["rowid"]:
                continue
            if recent_only and idea["fate"] in ("taken", "dropped"):
                decided = _parse(idea["decided_at"])
                if decided and decided < cutoff:
                    continue
            out.append(idea)
        out.sort(key=lambda i: (order[i["fate"]], -(i["rowid"])))
        return [self.idea_dict(i) for i in out]

    def step_dict(self, sp: dict) -> dict:
        waits_on = [self.step_by_id[w]["text"] for w in sorted(sp["waits"]) if w in self.step_by_id]
        return {
            "id": format_step_id(sp["rowid"]),
            "text": sp["text"],
            "note": sp["note"],
            "status": sp["status"],
            "waits_on": waits_on,
            "closed": sp["closed"],
            "total": sp["total"],
            "quiet_since": sp["quiet_since"],
            "done_at": sp["done_at_derived"],
            "yours_later": sp["yours_later"],
            "marbles": [self.mid(m) for m in sorted(sp["direct"])],
            "rolled_up": [self.mid(m) for m in sorted(sp["rolled"])],
        }

    def stream_dict(self, stream: dict, index: int) -> dict:
        members = self.stream_members(stream)
        now_at = _parse(stream["now_at"])
        closed_since = (
            sum(1 for m in members if self.marbles[m]["closed_at"] and _parse(self.marbles[m]["closed_at"]) > now_at)
            if now_at
            else 0
        )
        stations = []
        for st in self.stations:
            if st["stream_id"] != stream["rowid"]:
                continue
            steps = [self.step_dict(sp) for sp in self.steps if sp["station_id"] == st["rowid"]]
            stations.append(
                {"id": format_station_id(st["rowid"]), "name": st["name"], "status": self.station_status(st), "steps": steps}
            )
        return {
            "key": stream["key"],
            "name": stream["name"],
            "goal": stream["goal"],
            "now": stream["now"],
            "now_lines": plain.split_now(stream["now"]),
            "now_at": stream["now_at"],
            "closed_since_now": closed_since,
            "colour": stream["colour"] or PALETTE[index % len(PALETTE)],
            "status": stream["status"],
            "stations": stations,
            "needs": self.needs_rows(members),
            "later": self.needs_rows(members, ready=False),
            "ideas": self.stream_ideas(stream, recent_only=True),
            "lately": self.lately(stream),
            "loose": len(self.loose_followups(stream, newer_only=True)),
        }

    def data(self) -> dict:
        """The board as plain JSON-able data (the page draws itself from it)."""
        active = [s for s in self.streams if s["status"] == "active"]
        return {
            "project": self.project,
            "streams": [self.stream_dict(s, i) for i, s in enumerate(active)],
            "finished": [{"key": s["key"], "name": s["name"], "status": s["status"]} for s in self.streams if s["status"] != "active"],
            "needs_loose": self.needs_rows(None, ready=None),
            "unsorted": [self.idea_dict(i) for i in self.ideas if i["stream_id"] is None and i["fate"] == "new"],
            "words": self.words,
        }
