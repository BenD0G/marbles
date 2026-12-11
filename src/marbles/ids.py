"""External ID parsing and formatting.

- Marbles: ``<project>-<local_id>`` (e.g. ``marbles-1``,
  ``app-engine-42``). Project names may contain dashes, so we
  rpartition on the trailing dash and treat the suffix as the local id.
- Improvements: ``imp-<rowid>``.
- Escalations: ``esc-<rowid>`` (retired; shown as history only).
- Stations: ``stn-<rowid>``. Steps: ``step-<rowid>``. Ideas: ``idea-<rowid>``.
"""

from __future__ import annotations


def format_marble_id(project: str, local_id: int) -> str:
    return f"{project}-{local_id}"


def parse_marble_id(value: str) -> tuple[str, int]:
    """Parse '<project>-<n>' into (project, local_id). Raises ValueError."""
    project, sep, local_str = value.rpartition("-")
    if not sep or not project:
        raise ValueError(f"not a valid marble ID: {value!r}")
    try:
        local_id = int(local_str)
    except ValueError as exc:
        raise ValueError(f"not a valid marble ID: {value!r}") from exc
    if local_id < 1:
        raise ValueError(f"marble local ID must be positive: {value!r}")
    return project, local_id


def format_improvement_id(rowid: int) -> str:
    return f"imp-{rowid}"


def parse_improvement_id(value: str) -> int:
    return _parse_prefixed(value, "imp")


def format_escalation_id(rowid: int) -> str:
    return f"esc-{rowid}"


def parse_escalation_id(value: str) -> int:
    return _parse_prefixed(value, "esc")


def format_station_id(rowid: int) -> str:
    return f"stn-{rowid}"


def parse_station_id(value: str) -> int:
    return _parse_prefixed(value, "stn")


def format_step_id(rowid: int) -> str:
    return f"step-{rowid}"


def parse_step_id(value: str) -> int:
    return _parse_prefixed(value, "step")


def format_idea_id(rowid: int) -> str:
    return f"idea-{rowid}"


def parse_idea_id(value: str) -> int:
    return _parse_prefixed(value, "idea")


def _parse_prefixed(value: str, prefix: str) -> int:
    expected = f"{prefix}-"
    if not value.startswith(expected):
        raise ValueError(f"not a valid {prefix} ID: {value!r}")
    rest = value[len(expected):]
    try:
        rowid = int(rest)
    except ValueError as exc:
        raise ValueError(f"not a valid {prefix} ID: {value!r}") from exc
    if rowid < 1:
        raise ValueError(f"{prefix} rowid must be positive: {value!r}")
    return rowid
