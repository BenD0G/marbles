"""Project config resolution for marbles.

Each marbles project has a single config file at <root>/.marbles/config,
containing `{"project": "<name>", "version": 1}`. Subdirectories of <root>
are part of the project — commands walk up from cwd to find the nearest
config file.

The config file is always gitignored. See DESIGN.md section 4.
"""

from __future__ import annotations

import json
from pathlib import Path

CONFIG_DIR = ".marbles"
CONFIG_FILE = "config"


class NotAMarblesProjectError(RuntimeError):
    """Raised when a command runs outside any marbles project."""


def find_project_root(start: Path | None = None) -> Path | None:
    """Walk up from `start` (default cwd) looking for .marbles/config.

    Returns the directory containing .marbles/, or None if no project
    config exists anywhere up to the filesystem root.
    """
    here = (start if start is not None else Path.cwd()).resolve()
    for parent in [here, *here.parents]:
        if (parent / CONFIG_DIR / CONFIG_FILE).is_file():
            return parent
    return None


def load_config(start: Path | None = None) -> dict | None:
    """Find and load the nearest .marbles/config JSON. None if absent."""
    root = find_project_root(start)
    if root is None:
        return None
    return _read_config(root)


def _read_config(root: Path) -> dict:
    path = root / CONFIG_DIR / CONFIG_FILE
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Malformed marbles config at {path}: {exc}") from exc


def write_config(root: Path, project: str) -> None:
    """Write .marbles/config under `root` for the given project name."""
    config_dir = root / CONFIG_DIR
    config_dir.mkdir(parents=True, exist_ok=True)
    payload = {"project": project, "version": 1}
    (config_dir / CONFIG_FILE).write_text(json.dumps(payload, indent=2) + "\n")


def current_project(start: Path | None = None) -> str:
    """Return the current project name, or raise NotAMarblesProjectError."""
    config = load_config(start)
    if config is None:
        raise NotAMarblesProjectError(
            "Not inside a marbles project (no .marbles/config in this "
            "directory or any parent). Run `marbles init <name>` to create one."
        )
    project = config.get("project")
    if not project:
        raise RuntimeError(
            f"Marbles config at {find_project_root(start)}/{CONFIG_DIR}/{CONFIG_FILE} "
            "is missing the 'project' field."
        )
    return project
