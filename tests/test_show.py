"""Tests for `marbles show`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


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

    def test_shows_description_and_filepaths(self) -> None:
        self.run_cli(
            "create",
            "T",
            "--description",
            "Long body",
            "--filepath",
            "a.py",
            "--filepath",
            "b.py",
        )
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Long body", stdout)
        self.assertIn("a.py", stdout)
        self.assertIn("b.py", stdout)

    def test_shows_empty_description_as_none(self) -> None:
        self.run_cli("create", "T")
        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Description: (none)", stdout)
        self.assertIn("Filepaths: (none)", stdout)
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


class TestShowLinkedItems(ShowTestBase):
    def test_shows_open_improvement(self) -> None:
        self.run_cli("create", "T")

        from marbles import db

        conn = db.connect()
        try:
            marble_row = conn.execute(
                "SELECT rowid FROM marbles WHERE project='demo' AND local_id=1"
            ).fetchone()
            conn.execute(
                "INSERT INTO improvements (project, marble_id, description, "
                "status, created_at) VALUES (?, ?, ?, 'open', ?)",
                ("demo", marble_row["rowid"], "Test setup was confusing", "2026-05-17"),
            )
            conn.commit()
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Open improvements:", stdout)
        self.assertIn("Test setup was confusing", stdout)

    def test_does_not_show_closed_improvement(self) -> None:
        self.run_cli("create", "T")

        from marbles import db

        conn = db.connect()
        try:
            marble_row = conn.execute(
                "SELECT rowid FROM marbles WHERE project='demo' AND local_id=1"
            ).fetchone()
            conn.execute(
                "INSERT INTO improvements (project, marble_id, description, "
                "status, created_at, closed_at) VALUES (?, ?, ?, 'closed', ?, ?)",
                ("demo", marble_row["rowid"], "Old note", "2026-05-17", "2026-05-18"),
            )
            conn.commit()
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertNotIn("Old note", stdout)

    def test_shows_open_escalation(self) -> None:
        self.run_cli("create", "T")

        from marbles import db

        conn = db.connect()
        try:
            marble_row = conn.execute(
                "SELECT rowid FROM marbles WHERE project='demo' AND local_id=1"
            ).fetchone()
            conn.execute(
                "INSERT INTO escalations (project, marble_id, description, "
                "status, created_at) VALUES (?, ?, ?, 'open', ?)",
                ("demo", marble_row["rowid"], "Need decision on X", "2026-05-17"),
            )
            conn.commit()
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("show", "demo-1")
        self.assertIn("Open escalations:", stdout)
        self.assertIn("Need decision on X", stdout)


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
