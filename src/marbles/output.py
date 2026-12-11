"""Text formatters for marbles output.

One mode for everything — compact, label-rich text designed for LLM agents
reading bash transcripts. No JSON. Caller is responsible for writing the
returned strings to stdout/stderr.

See DESIGN.md section 8 for the format spec.
"""

from __future__ import annotations

from typing import Iterable, Sequence

_NONE = "(none)"


def render_marble(
    marble: dict,
    *,
    blocked_by: Iterable[str] = (),
    blocks: Iterable[str] = (),
    place: Iterable[str] = (),
) -> str:
    """Render a single marble's full state.

    `place` lines say where it sits on the board: its stream step, and the
    plain line if it needs the human.
    """
    parts: list[str] = []
    parts.append(f"{marble['id']} [{marble['status']}] {marble['title']}")
    parts.append("")
    parts.append(_text_block("Description", marble.get("description") or ""))
    parts.append("")
    parts.append(_list_block("Blocked by", blocked_by))
    parts.append(_list_block("Blocks", blocks))

    place = list(place)
    if place:
        parts.append("")
        parts.extend(place)

    parts.append("")
    parts.append(f"Created: {marble['created_at']}")
    parts.append(f"Updated: {marble['updated_at']}")
    if marble.get("closed_at"):
        parts.append(f"Closed:  {marble['closed_at']}")

    return "\n".join(parts)


def render_marble_list(marbles: Iterable[dict]) -> str:
    """Aligned columnar list of marbles (ID / STATUS / TITLE)."""
    marbles = list(marbles)
    if not marbles:
        return _NONE
    headers = ("ID", "STATUS", "TITLE")
    rows = [(m["id"], m["status"], m["title"]) for m in marbles]
    return _columnar(headers, rows)


def render_improvement(item: dict) -> str:
    return _render_attached_item(item)


def render_improvement_list(items: Iterable[dict]) -> str:
    return _render_attached_list(items)


def render_escalation(item: dict) -> str:
    return _render_attached_item(item)


def render_escalation_list(items: Iterable[dict]) -> str:
    return _render_attached_list(items)


def render_error(message: str) -> str:
    """One-line error message. Caller writes to stderr with exit != 0."""
    return f"Error: {message}"


def confirm(verb: str, target: str, suffix: str = "") -> str:
    """Confirmation line, e.g. confirm('Closed', 'marbles-3') -> 'Closed marbles-3'."""
    line = f"{verb} {target}"
    if suffix:
        line = f"{line}: {suffix}"
    return line


# ----- internal helpers -----


def _render_attached_item(item: dict) -> str:
    parts = [f"{item['id']} [{item['status']}] (retired: history only)"]
    parts.append(f"Description: {item['description']}")
    marble_ref = item.get("marble_id_external")
    parts.append(f"Marble: {marble_ref if marble_ref else _NONE}")
    if item.get("moved_to"):
        parts.append(f"Moved to: {item['moved_to']}")
    parts.append(f"Created: {item['created_at']}")
    if item.get("closed_at"):
        parts.append(f"Closed:  {item['closed_at']}")
    return "\n".join(parts)


def _render_attached_list(items: Iterable[dict]) -> str:
    items = list(items)
    if not items:
        return _NONE
    headers = ("ID", "CREATED", "DESCRIPTION")
    rows = [(i["id"], i["created_at"], i["description"]) for i in items]
    return _columnar(headers, rows)


def _text_block(label: str, body: str) -> str:
    if not body:
        return f"{label}: {_NONE}"
    indented = "\n".join("  " + line for line in body.splitlines())
    return f"{label}:\n{indented}"


def _list_block(label: str, items: Iterable[str]) -> str:
    items = list(items)
    if not items:
        return f"{label}: {_NONE}"
    indented = "\n".join("  " + item for item in items)
    return f"{label}:\n{indented}"


def _columnar(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    # Don't pad the last column — saves trailing whitespace on every row.
    cell_fmts = [f"{{:<{w}}}" for w in widths[:-1]] + ["{}"]
    fmt = "  ".join(cell_fmts)
    out = [fmt.format(*headers)]
    for row in rows:
        out.append(fmt.format(*[str(c) for c in row]))
    return "\n".join(out)
