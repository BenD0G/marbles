"""Tests for `marbles improve`, `marbles improvements`, `marbles improvement close`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class ImpTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestImproveCreate(ImpTestBase):
    def test_minimal(self) -> None:
        exit_code, stdout, _ = self.run_cli("improve", "Test setup was confusing")
        self.assertEqual(exit_code, 0)
        self.assertIn("imp-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM improvements WHERE rowid = 1"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["project"], "demo")
        self.assertEqual(row["description"], "Test setup was confusing")
        self.assertEqual(row["status"], "open")
        self.assertIsNone(row["marble_id"])

    def test_with_marble_link(self) -> None:
        self.run_cli("create", "T")  # demo-1
        exit_code, _, _ = self.run_cli(
            "improve", "I noticed something", "--marble", "demo-1"
        )
        self.assertEqual(exit_code, 0)

        from marbles import db

        conn = db.connect()
        try:
            marble_row = conn.execute(
                "SELECT rowid FROM marbles WHERE project='demo' AND local_id=1"
            ).fetchone()
            imp_row = conn.execute("SELECT marble_id FROM improvements").fetchone()
        finally:
            conn.close()
        self.assertEqual(imp_row["marble_id"], marble_row["rowid"])

    def test_marble_must_exist(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "improve", "X", "--marble", "demo-99"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_cross_project_marble_rejected(self) -> None:
        self.run_cli("create", "T")  # demo-1

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli(
            "improve", "X", "--marble", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong", stderr)

    def test_empty_description_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("improve", "")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("description", stderr.lower())

    def test_description_flag_form(self) -> None:
        exit_code, stdout, _ = self.run_cli(
            "improve", "--description", "Tests were confusing"
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("Recorded improvement imp-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT description FROM improvements WHERE rowid = 1"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["description"], "Tests were confusing")

    def test_positional_and_flag_together_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "improve", "Pos text", "--description", "Flag text"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not both", stderr.lower())

    def test_neither_positional_nor_flag_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("improve")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("required", stderr.lower())

    def test_outside_project_errors(self) -> None:
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        exit_code, _, stderr = self.run_cli("improve", "X")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


class TestImprovementsList(ImpTestBase):
    def test_empty(self) -> None:
        _, stdout, _ = self.run_cli("improvements")
        self.assertIn("(none)", stdout)

    def test_lists_open(self) -> None:
        self.run_cli("improve", "First note")
        self.run_cli("improve", "Second note")
        _, stdout, _ = self.run_cli("improvements")
        self.assertIn("imp-1", stdout)
        self.assertIn("imp-2", stdout)
        self.assertIn("First note", stdout)
        self.assertIn("Second note", stdout)

    def test_excludes_closed(self) -> None:
        self.run_cli("improve", "First")
        self.run_cli("improve", "Second")
        self.run_cli("improvement", "close", "imp-1")
        _, stdout, _ = self.run_cli("improvements")
        self.assertNotIn("imp-1", stdout)
        self.assertIn("imp-2", stdout)

    def test_project_isolation_by_default(self) -> None:
        self.run_cli("improve", "demo improvement")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("improve", "other improvement")

        _, stdout, _ = self.run_cli("improvements")
        self.assertIn("other improvement", stdout)
        self.assertNotIn("demo improvement", stdout)

    def test_all_projects_shows_everything(self) -> None:
        self.run_cli("improve", "demo improvement")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("improve", "other improvement")

        _, stdout, _ = self.run_cli("improvements", "--all-projects")
        self.assertIn("demo improvement", stdout)
        self.assertIn("other improvement", stdout)
        # All-projects view should annotate project name
        self.assertIn("[demo]", stdout)
        self.assertIn("[other]", stdout)


class TestImprovementClose(ImpTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("improve", "Note")

    def test_close(self) -> None:
        exit_code, stdout, _ = self.run_cli("improvement", "close", "imp-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Closed imp-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT status, closed_at FROM improvements").fetchone()
        finally:
            conn.close()
        self.assertEqual(row["status"], "closed")
        self.assertIsNotNone(row["closed_at"])

    def test_already_closed_errors(self) -> None:
        self.run_cli("improvement", "close", "imp-1")
        exit_code, _, stderr = self.run_cli("improvement", "close", "imp-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already closed", stderr)

    def test_nonexistent_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("improvement", "close", "imp-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_cross_project_close_rejected(self) -> None:
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli("improvement", "close", "imp-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong", stderr)

    def test_malformed_id_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("improvement", "close", "not-an-imp-id")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not a valid imp id", stderr.lower())


class TestImprovementNoAction(ImpTestBase):
    def test_improvement_alone_prints_help(self) -> None:
        exit_code, stdout, _ = self.run_cli("improvement")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("close", stdout)


if __name__ == "__main__":
    unittest.main()
