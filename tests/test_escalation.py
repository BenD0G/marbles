"""Tests for `marbles raise`, `marbles escalations`, `marbles escalation close`,
and the integration of open escalations into `marbles list`.
"""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class EscTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestRaise(EscTestBase):
    def test_minimal(self) -> None:
        exit_code, stdout, _ = self.run_cli("raise", "Need a decision on X")
        self.assertEqual(exit_code, 0)
        self.assertIn("esc-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT * FROM escalations").fetchone()
        finally:
            conn.close()
        self.assertEqual(row["description"], "Need a decision on X")
        self.assertEqual(row["status"], "open")
        self.assertEqual(row["project"], "demo")
        self.assertIsNone(row["marble_id"])

    def test_with_marble_link(self) -> None:
        self.run_cli("create", "T")
        exit_code, _, _ = self.run_cli(
            "raise", "Need decision", "--marble", "demo-1"
        )
        self.assertEqual(exit_code, 0)

        from marbles import db

        conn = db.connect()
        try:
            marble_row = conn.execute(
                "SELECT rowid FROM marbles WHERE project='demo' AND local_id=1"
            ).fetchone()
            esc_row = conn.execute("SELECT marble_id FROM escalations").fetchone()
        finally:
            conn.close()
        self.assertEqual(esc_row["marble_id"], marble_row["rowid"])

    def test_marble_must_exist(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "raise", "X", "--marble", "demo-99"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_cross_project_marble_rejected(self) -> None:
        self.run_cli("create", "T")
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli(
            "raise", "X", "--marble", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong", stderr)

    def test_empty_description_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("raise", "")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("description", stderr.lower())

    def test_description_flag_form(self) -> None:
        exit_code, stdout, _ = self.run_cli(
            "raise", "--description", "Need a decision on X"
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("Raised escalation esc-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT description FROM escalations WHERE rowid = 1"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["description"], "Need a decision on X")

    def test_positional_and_flag_together_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "raise", "Pos text", "--description", "Flag text"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not both", stderr.lower())

    def test_neither_positional_nor_flag_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("raise")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("required", stderr.lower())


class TestEscalationsList(EscTestBase):
    def test_empty(self) -> None:
        _, stdout, _ = self.run_cli("escalations")
        self.assertIn("(none)", stdout)

    def test_lists_open(self) -> None:
        self.run_cli("raise", "First")
        self.run_cli("raise", "Second")
        _, stdout, _ = self.run_cli("escalations")
        self.assertIn("esc-1", stdout)
        self.assertIn("esc-2", stdout)

    def test_excludes_closed(self) -> None:
        self.run_cli("raise", "First")
        self.run_cli("raise", "Second")
        self.run_cli("escalation", "close", "esc-1")
        _, stdout, _ = self.run_cli("escalations")
        self.assertNotIn("esc-1", stdout)
        self.assertIn("esc-2", stdout)

    def test_project_isolation_by_default(self) -> None:
        self.run_cli("raise", "demo escalation")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("raise", "other escalation")

        _, stdout, _ = self.run_cli("escalations")
        self.assertIn("other escalation", stdout)
        self.assertNotIn("demo escalation", stdout)

    def test_all_projects(self) -> None:
        self.run_cli("raise", "demo escalation")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("raise", "other escalation")

        _, stdout, _ = self.run_cli("escalations", "--all-projects")
        self.assertIn("demo escalation", stdout)
        self.assertIn("other escalation", stdout)
        self.assertIn("[demo]", stdout)
        self.assertIn("[other]", stdout)


class TestEscalationClose(EscTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("raise", "X")

    def test_close(self) -> None:
        exit_code, stdout, _ = self.run_cli("escalation", "close", "esc-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Closed esc-1", stdout)

    def test_already_closed_errors(self) -> None:
        self.run_cli("escalation", "close", "esc-1")
        exit_code, _, stderr = self.run_cli("escalation", "close", "esc-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already closed", stderr)

    def test_nonexistent_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("escalation", "close", "esc-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_cross_project_rejected(self) -> None:
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli("escalation", "close", "esc-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong", stderr)


class TestListIntegration(EscTestBase):
    def test_no_escalations_unchanged(self) -> None:
        self.run_cli("create", "T")
        _, stdout, _ = self.run_cli("list")
        self.assertNotIn("Open escalations", stdout)
        self.assertIn("demo-1", stdout)

    def test_open_escalations_prefix_list(self) -> None:
        self.run_cli("create", "T")
        self.run_cli("raise", "Need decision on X")

        _, stdout, _ = self.run_cli("list")
        # Header comes before the marble list
        idx_header = stdout.find("Open escalations:")
        idx_esc = stdout.find("esc-1: Need decision on X")
        idx_marble = stdout.find("demo-1")
        self.assertNotEqual(idx_header, -1)
        self.assertNotEqual(idx_esc, -1)
        self.assertLess(idx_header, idx_marble)
        self.assertLess(idx_esc, idx_marble)

    def test_closed_escalations_not_shown_in_list(self) -> None:
        self.run_cli("create", "T")
        self.run_cli("raise", "Need decision")
        self.run_cli("escalation", "close", "esc-1")

        _, stdout, _ = self.run_cli("list")
        self.assertNotIn("Open escalations", stdout)


if __name__ == "__main__":
    unittest.main()
