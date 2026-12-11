"""Tests for `marbles show`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


def _insert_history(table: str, description: str, *, marble: str | None, closed: bool, prefix: str) -> str:
    """Improvements and escalations are retired: tests put history rows in directly."""
    from marbles import db

    conn = db.connect()
    try:
        marble_rowid = None
        if marble is not None:
            local = int(marble.rpartition("-")[2])
            marble_rowid = conn.execute(
                "SELECT rowid FROM marbles WHERE project = 'demo' AND local_id = ?", (local,)
            ).fetchone()[0]
        cur = conn.execute(
            f"INSERT INTO {table} (project, marble_id, description, status, created_at, closed_at) "
            "VALUES ('demo', ?, ?, ?, '2026-01-01T00:00:00+00:00', ?)",
            (marble_rowid, description, "closed" if closed else "open", "2026-01-02T00:00:00+00:00" if closed else None),
        )
        conn.commit()
        return f"{prefix}-{cur.lastrowid}"
    finally:
        conn.close()


class ShowTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestShowBasic(ShowTestBase):
    def test_shows_title_and_status(self) -> None:
        self.run_cli("create", "First marble")
        exit_code, stdout, _ = self.run_cli("show", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("demo-1 [open] First marble", stdout)

    def test_shows_description(self) -> None:
        self.run_cli(
            "create",
            "T",
            "--description",
            "Long body",
        )
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Long body", stdout)

    def test_shows_empty_description_as_none(self) -> None:
        self.run_cli("create", "T")
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Description: (none)", stdout)
        self.assertIn("Blocked by: (none)", stdout)
        self.assertIn("Blocks: (none)", stdout)

    def test_shows_created_and_updated_timestamps(self) -> None:
        self.run_cli("create", "T")
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Created:", stdout)
        self.assertIn("Updated:", stdout)


class TestShowDependencies(ShowTestBase):
    def test_shows_blocked_by(self) -> None:
        self.run_cli("create", "first")  # demo-1
        self.run_cli("create", "second", "--blocked-by", "demo-1")  # demo-2

        _, stdout, _ = self.run_cli("show", "demo-2")
        self.assertIn("Blocked by:\n  demo-1", stdout)

    def test_shows_blocks_reverse(self) -> None:
        self.run_cli("create", "first")
        self.run_cli("create", "second", "--blocked-by", "demo-1")

        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Blocks:\n  demo-2", stdout)

    def test_shows_multiple_blockers_sorted(self) -> None:
        self.run_cli("create", "a")
        self.run_cli("create", "b")
        self.run_cli("create", "c", "--blocked-by", "demo-2", "--blocked-by", "demo-1")

        _, stdout, _ = self.run_cli("show", "demo-3")
        # Sorted ascending by local_id
        idx_d1 = stdout.find("demo-1")
        idx_d2 = stdout.find("demo-2")
        self.assertGreater(idx_d2, idx_d1)


class TestShowRetiredHistory(ShowTestBase):
    def test_marble_view_leaves_out_retired_items(self) -> None:
        self.run_cli("create", "host marble")
        _insert_history("improvements", "old friction", marble="demo-1", closed=False, prefix="imp")
        _insert_history("escalations", "old question", marble="demo-1", closed=False, prefix="esc")
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertNotIn("old friction", stdout)
        self.assertNotIn("old question", stdout)
        self.assertIn("Step: (none)", stdout)

    def test_moved_escalation_names_its_marble(self) -> None:
        from marbles import db

        esc_id = _insert_history("escalations", "Need a key", marble=None, closed=True, prefix="esc")
        conn = db.connect()
        conn.execute("UPDATE escalations SET moved_to = 'demo-7' WHERE rowid = ?", (int(esc_id[4:]),))
        conn.commit()
        conn.close()
        _, stdout, _ = self.run_cli("show", esc_id)
        self.assertIn("Moved to: demo-7", stdout)
        self.assertIn("retired", stdout)


class TestShowImprovement(ShowTestBase):
    def _create_improvement(
        self, description: str, *, marble: str | None = None, closed: bool = False
    ) -> str:
        return _insert_history("improvements", description, marble=marble, closed=closed, prefix="imp")

    def test_show_unlinked_open(self) -> None:
        imp_id = self._create_improvement("Test setup was confusing")
        exit_code, stdout, _ = self.run_cli("show", imp_id)
        self.assertEqual(exit_code, 0)
        self.assertIn(f"{imp_id} [open]", stdout)
        self.assertIn("Description: Test setup was confusing", stdout)
        self.assertIn("Marble: (none)", stdout)

    def test_show_linked_marble(self) -> None:
        self.run_cli("create", "host marble")
        imp_id = self._create_improvement("Friction", marble="demo-1")
        _, stdout, _ = self.run_cli("show", imp_id)
        self.assertIn("Marble: demo-1", stdout)

    def test_show_closed(self) -> None:
        imp_id = self._create_improvement("X", closed=True)
        _, stdout, _ = self.run_cli("show", imp_id)
        self.assertIn(f"{imp_id} [closed]", stdout)
        self.assertIn("Closed:", stdout)

    def test_nonexistent_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("show", "imp-9999")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_malformed_imp_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("show", "imp-")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not a valid imp ID", stderr)

    def test_wrong_project_improvement_rejected(self) -> None:
        imp_id = self._create_improvement("note in demo")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        exit_code, _, stderr = self.run_cli("show", imp_id)
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong to this project", stderr)


class TestShowEscalation(ShowTestBase):
    def _create_escalation(
        self, description: str, *, marble: str | None = None, closed: bool = False
    ) -> str:
        return _insert_history("escalations", description, marble=marble, closed=closed, prefix="esc")

    def test_show_unlinked_open(self) -> None:
        esc_id = self._create_escalation("Need decision")
        exit_code, stdout, _ = self.run_cli("show", esc_id)
        self.assertEqual(exit_code, 0)
        self.assertIn(f"{esc_id} [open]", stdout)
        self.assertIn("Description: Need decision", stdout)
        self.assertIn("Marble: (none)", stdout)

    def test_show_linked_marble(self) -> None:
        self.run_cli("create", "host marble")
        esc_id = self._create_escalation("Hmm", marble="demo-1")
        _, stdout, _ = self.run_cli("show", esc_id)
        self.assertIn("Marble: demo-1", stdout)

    def test_show_closed(self) -> None:
        esc_id = self._create_escalation("X", closed=True)
        _, stdout, _ = self.run_cli("show", esc_id)
        self.assertIn(f"{esc_id} [closed]", stdout)

    def test_nonexistent_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("show", "esc-9999")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)


class TestShowErrors(ShowTestBase):
    def test_nonexistent_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("show", "demo-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("demo-99", stderr)
        self.assertIn("does not exist", stderr)

    def test_wrong_project_id_errors(self) -> None:
        self.run_cli("create", "T")
        exit_code, _, stderr = self.run_cli("show", "other-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong to this project", stderr)

    def test_malformed_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("show", "not-an-id")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not a valid marble ID", stderr)

    def test_outside_project_errors(self) -> None:
        other = self.tmp_path / "fresh"
        other.mkdir()
        os.chdir(other)
        exit_code, _, stderr = self.run_cli("show", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


if __name__ == "__main__":
    unittest.main()
