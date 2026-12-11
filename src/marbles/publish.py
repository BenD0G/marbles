"""Render the board page and publish it when the data behind it changes.

A project opts in by naming a publish command in its `.marbles/config`:

    {"project": "den", "version": 1,
     "board": {"publish": "/path/to/publisher --flag"}}

The command is run with the rendered page's path appended as its last
argument, from the project root, with MARBLES_NO_PUBLISH=1 set so marbles
calls it makes don't schedule another round. Exit 0 means published.

After any command that changes marbles, `schedule` starts one detached
`marbles board --auto` (unless one is already waiting). That process waits a
little so a burst of changes goes out as one version, renders the data, and
runs the publish command only if the data differs from what it last
published. Nothing runs on a timer: no change, no publish.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

from marbles import config, db, streams

DELAY_SECONDS = 30
PENDING_STALE_SECONDS = 600


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME")
    path = (Path(base) if base else Path.home() / ".local" / "state") / "marbles"
    path.mkdir(parents=True, exist_ok=True)
    return path


def publish_command() -> str | None:
    cfg = config.load_config() or {}
    board = cfg.get("board") or {}
    return board.get("publish") or None


def board_data(project: str) -> dict:
    conn = db.connect()
    try:
        return streams.Board(conn, project).data()
    finally:
        conn.close()


def digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def render_html(data: dict) -> str:
    template = resources.files("marbles").joinpath("board.html").read_text(encoding="utf-8")
    payload = dict(data, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    blob = json.dumps(payload, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return template.replace("/*BOARD_DATA*/null", blob)


def default_page_path(project: str) -> Path:
    return state_dir() / f"board-{project}.html"


def run_publisher(project: str, html_path: Path) -> int:
    cmd = publish_command()
    if not cmd:
        sys.stderr.write("Error: no board.publish command in this project's .marbles/config.\n")
        return 1
    env = dict(os.environ, MARBLES_NO_PUBLISH="1")
    root = config.find_project_root()
    return subprocess.run([*shlex.split(cmd), str(html_path)], cwd=root, env=env).returncode


def publish(project: str, *, only_if_changed: bool) -> int:
    """Render and publish now. Returns the publisher's exit code (0 if skipped)."""
    data = board_data(project)
    sig = digest(data)
    last = state_dir() / f"board-{project}.sha256"
    if only_if_changed and last.exists() and last.read_text().strip() == sig:
        return 0
    path = default_page_path(project)
    path.write_text(render_html(data), encoding="utf-8")
    rc = run_publisher(project, path)
    if rc == 0:
        last.write_text(sig + "\n")
    return rc


def schedule(project: str) -> None:
    """After a change: start one delayed, detached publish, if the project has one."""
    if os.environ.get("MARBLES_NO_PUBLISH") or not publish_command():
        return
    pending = state_dir() / f"board-{project}.pending"
    try:
        if pending.exists() and time.time() - pending.stat().st_mtime < PENDING_STALE_SECONDS:
            return
        pending.touch()
        log = open(state_dir() / f"board-{project}.log", "a")
        subprocess.Popen(
            [sys.executable, "-m", "marbles", "board", "--auto"],
            cwd=config.find_project_root(),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    except OSError as exc:  # publishing is a convenience: never fail the command for it
        sys.stderr.write(f"marbles: could not schedule a board publish ({exc})\n")


def auto(project: str) -> int:
    """The detached run: wait, then publish if the data changed."""
    time.sleep(float(os.environ.get("MARBLES_PUBLISH_DELAY", DELAY_SECONDS)))
    (state_dir() / f"board-{project}.pending").unlink(missing_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rc = publish(project, only_if_changed=True)
    print(f"{stamp} board publish for {project}: exit {rc}", flush=True)
    return rc
