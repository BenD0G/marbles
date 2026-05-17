"""Tests for output formatting."""

from __future__ import annotations

import unittest

from marbles.output import (
    confirm,
    render_error,
    render_escalation,
    render_escalation_list,
    render_improvement,
    render_improvement_list,
    render_marble,
    render_marble_list,
)

SAMPLE_MARBLE = {
    "id": "marbles-1",
    "title": "Build the CLI",
    "description": "A Python CLI for marble issue tracking.",
    "filepaths": ["src/cli.py", "src/db.py"],
    "status": "open",
    "created_at": "2026-05-17T10:30:00Z",
    "updated_at": "2026-05-17T10:30:00Z",
    "closed_at": None,
}


class TestRenderMarble(unittest.TestCase):
    def test_header_line(self) -> None:
        result = render_marble(SAMPLE_MARBLE)
        self.assertTrue(result.startswith("marbles-1 [open] Build the CLI"))

    def test_description_block(self) -> None:
        result = render_marble(SAMPLE_MARBLE)
        self.assertIn("Description:\n  A Python CLI for marble issue tracking.", result)

    def test_filepaths_block(self) -> None:
        result = render_marble(SAMPLE_MARBLE)
        self.assertIn("Filepaths:\n  src/cli.py\n  src/db.py", result)

    def test_empty_description_shows_none_inline(self) -> None:
        result = render_marble({**SAMPLE_MARBLE, "description": ""})
        self.assertIn("Description: (none)", result)

    def test_empty_filepaths_shows_none_inline(self) -> None:
        result = render_marble({**SAMPLE_MARBLE, "filepaths": []})
        self.assertIn("Filepaths: (none)", result)

    def test_no_deps_shows_none(self) -> None:
        result = render_marble(SAMPLE_MARBLE)
        self.assertIn("Blocked by: (none)", result)
        self.assertIn("Blocks: (none)", result)

    def test_blocked_by_list(self) -> None:
        result = render_marble(SAMPLE_MARBLE, blocked_by=["marbles-2", "marbles-3"])
        self.assertIn("Blocked by:\n  marbles-2\n  marbles-3", result)

    def test_blocks_list(self) -> None:
        result = render_marble(SAMPLE_MARBLE, blocks=["marbles-4"])
        self.assertIn("Blocks:\n  marbles-4", result)

    def test_timestamps(self) -> None:
        result = render_marble(SAMPLE_MARBLE)
        self.assertIn("Created: 2026-05-17T10:30:00Z", result)
        self.assertIn("Updated: 2026-05-17T10:30:00Z", result)

    def test_closed_at_only_when_closed(self) -> None:
        open_result = render_marble(SAMPLE_MARBLE)
        self.assertNotIn("Closed:", open_result)

        closed_result = render_marble({
            **SAMPLE_MARBLE,
            "status": "closed",
            "closed_at": "2026-05-18T00:00:00Z",
        })
        self.assertIn("[closed]", closed_result)
        self.assertIn("Closed:  2026-05-18T00:00:00Z", closed_result)

    def test_escalations_section_appears_when_present(self) -> None:
        escs = [{"id": "esc-1", "description": "Need decision on X"}]
        result = render_marble(SAMPLE_MARBLE, escalations=escs)
        self.assertIn("Open escalations:\n  esc-1: Need decision on X", result)

    def test_improvements_section_appears_when_present(self) -> None:
        imps = [{"id": "imp-3", "description": "Test setup confusing"}]
        result = render_marble(SAMPLE_MARBLE, improvements=imps)
        self.assertIn("Open improvements:\n  imp-3: Test setup confusing", result)

    def test_multiline_description_indented(self) -> None:
        result = render_marble({**SAMPLE_MARBLE, "description": "Line one\nLine two"})
        self.assertIn("Description:\n  Line one\n  Line two", result)


class TestRenderMarbleList(unittest.TestCase):
    def test_empty_returns_none(self) -> None:
        self.assertEqual(render_marble_list([]), "(none)")

    def test_header_present(self) -> None:
        result = render_marble_list([SAMPLE_MARBLE])
        self.assertIn("ID", result)
        self.assertIn("STATUS", result)
        self.assertIn("TITLE", result)

    def test_data_row(self) -> None:
        result = render_marble_list([SAMPLE_MARBLE])
        self.assertIn("marbles-1", result)
        self.assertIn("open", result)
        self.assertIn("Build the CLI", result)

    def test_alignment_consistent_across_rows(self) -> None:
        marbles = [
            {**SAMPLE_MARBLE, "id": "x-1", "status": "open", "title": "A"},
            {**SAMPLE_MARBLE, "id": "longer-100", "status": "in_progress", "title": "B"},
        ]
        lines = render_marble_list(marbles).split("\n")
        self.assertEqual(len(lines), 3)
        # Status column should start at the same position on every line.
        status_starts = [line.index("STATUS") if i == 0 else None for i, line in enumerate(lines)]
        header_status_pos = lines[0].index("STATUS")
        # Verify the status value sits at the same column in each data row.
        self.assertTrue(lines[1][header_status_pos:].startswith("open"))
        self.assertTrue(lines[2][header_status_pos:].startswith("in_progress"))


class TestRenderImprovement(unittest.TestCase):
    def test_unlinked(self) -> None:
        imp = {
            "id": "imp-1",
            "description": "Test setup was confusing",
            "status": "open",
            "marble_id_external": None,
            "created_at": "2026-05-17T10:30:00Z",
        }
        result = render_improvement(imp)
        self.assertIn("imp-1 [open]", result)
        self.assertIn("Description: Test setup was confusing", result)
        self.assertIn("Marble: (none)", result)

    def test_linked(self) -> None:
        imp = {
            "id": "imp-1",
            "description": "X",
            "status": "open",
            "marble_id_external": "marbles-3",
            "created_at": "2026-05-17T10:30:00Z",
        }
        result = render_improvement(imp)
        self.assertIn("Marble: marbles-3", result)

    def test_closed_at_shown(self) -> None:
        imp = {
            "id": "imp-1",
            "description": "X",
            "status": "closed",
            "marble_id_external": None,
            "created_at": "2026-05-17T10:30:00Z",
            "closed_at": "2026-05-18T00:00:00Z",
        }
        result = render_improvement(imp)
        self.assertIn("Closed:  2026-05-18T00:00:00Z", result)


class TestRenderImprovementList(unittest.TestCase):
    def test_empty(self) -> None:
        self.assertEqual(render_improvement_list([]), "(none)")

    def test_columns(self) -> None:
        items = [{"id": "imp-1", "created_at": "2026-05-17", "description": "X"}]
        result = render_improvement_list(items)
        for header in ("ID", "CREATED", "DESCRIPTION"):
            self.assertIn(header, result)
        self.assertIn("imp-1", result)


class TestRenderEscalation(unittest.TestCase):
    def test_unlinked(self) -> None:
        esc = {
            "id": "esc-1",
            "description": "Need decision",
            "status": "open",
            "marble_id_external": None,
            "created_at": "2026-05-17T10:30:00Z",
        }
        result = render_escalation(esc)
        self.assertIn("esc-1 [open]", result)
        self.assertIn("Description: Need decision", result)
        self.assertIn("Marble: (none)", result)


class TestRenderEscalationList(unittest.TestCase):
    def test_empty(self) -> None:
        self.assertEqual(render_escalation_list([]), "(none)")

    def test_columns(self) -> None:
        result = render_escalation_list([
            {"id": "esc-1", "created_at": "2026-05-17", "description": "X"}
        ])
        self.assertIn("esc-1", result)


class TestRenderError(unittest.TestCase):
    def test_prefix(self) -> None:
        self.assertEqual(render_error("oops"), "Error: oops")


class TestConfirm(unittest.TestCase):
    def test_verb_target(self) -> None:
        self.assertEqual(confirm("Closed", "marbles-3"), "Closed marbles-3")

    def test_with_suffix(self) -> None:
        self.assertEqual(
            confirm("Created", "marbles-3", "Add tests"),
            "Created marbles-3: Add tests",
        )


if __name__ == "__main__":
    unittest.main()
