"""Tests for `marbles create`."""

from __future__ import annotations

import json
import os
import unittest

from tests._base import MarblesTestCase


class CreateTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestCreateBasic(CreateTestBase):
    def test_minimal_create(self) -> None:
        exit_code, stdout, _ = self.run_cli("create", "First marble")
        self.assertEqual(exit_code, 0)
        self.assertIn("Created demo-1: First marble", stdout)

    def test_row_in_db(self) -> None:
        self.run_cli("create", "First marble")

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM marbles WHERE project = ? AND local_id = ?",
                ("demo", 1),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["title"], "First marble")
        self.assertEqual(row["description"], "")
        self.assertEqual(row["filepaths"], "[]")
        self.assertEqual(row["status"], "open")

    def test_sequential_local_ids(self) -> None:
        for n in range(1, 5):
            _, stdout, _ = self.run_cli("create", f"Marble #{n}")
            self.assertIn(f"Created demo-{n}", stdout)

    def test_local_ids_are_per_project(self) -> None:
        """Two projects get independent local_id counters."""
        self.run_cli("create", "demo first")  # demo-1

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        _, stdout, _ = self.run_cli("create", "other first")
        self.assertIn("Created other-1", stdout)


class TestCreateDescription(CreateTestBase):
    def test_description_set(self) -> None:
        self.run_cli("create", "A title", "--description", "A longer body")

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT description FROM marbles").fetchone()
        finally:
            conn.close()
        self.assertEqual(row["description"], "A longer body")


class TestCreateFilepaths(CreateTestBase):
    def test_single_filepath(self) -> None:
        self.run_cli("create", "T", "--filepath", "src/foo.py")

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT filepaths FROM marbles").fetchone()
        finally:
            conn.close()
        self.assertEqual(json.loads(row["filepaths"]), ["src/foo.py"])

    def test_multiple_filepaths(self) -> None:
        self.run_cli(
            "create",
            "T",
            "--filepath",
            "a.py",
            "--filepath",
            "b.py",
            "--filepath",
            "c.py",
        )

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT filepaths FROM marbles").fetchone()
        finally:
            conn.close()
        self.assertEqual(json.loads(row["filepaths"]), ["a.py", "b.py", "c.py"])


class TestCreateBlockedBy(CreateTestBase):
    def test_single_blocker(self) -> None:
        self.run_cli("create", "first")  # demo-1
        exit_code, _, _ = self.run_cli(
            "create", "second", "--blocked-by", "demo-1"
        )
        self.assertEqual(exit_code, 0)

        from marbles import db

        conn = db.connect()
        try:
            rows = conn.execute(
                "SELECT marble_local_id, blocks_local_id FROM deps"
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["marble_local_id"], 2)
        self.assertEqual(rows[0]["blocks_local_id"], 1)

    def test_multiple_blockers(self) -> None:
        self.run_cli("create", "a")  # demo-1
        self.run_cli("create", "b")  # demo-2
        self.run_cli(
            "create", "c", "--blocked-by", "demo-1", "--blocked-by", "demo-2"
        )

        from marbles import db

        conn = db.connect()
        try:
            rows = conn.execute(
                "SELECT blocks_local_id FROM deps WHERE marble_local_id = 3 ORDER BY blocks_local_id"
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual([r["blocks_local_id"] for r in rows], [1, 2])

    def test_nonexistent_blocker_errors_before_insert(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "create", "first", "--blocked-by", "demo-99"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("demo-99", stderr)
        self.assertIn("does not exist", stderr)

        # And no marble was created.
        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS n FROM marbles").fetchone()
        finally:
            conn.close()
        self.assertEqual(row["n"], 0)

    def test_cross_project_blocker_rejected(self) -> None:
        self.run_cli("create", "first")  # demo-1

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli(
            "create", "x", "--blocked-by", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("different project", stderr)

    def test_malformed_blocked_by_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "create", "first", "--blocked-by", "not-an-id"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not a valid marble ID", stderr)


class TestCreateValidation(MarblesTestCase):
    def test_outside_project_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("create", "title")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


class TestCreateCounter(CreateTestBase):
    """The next local_id is read from `projects.next_marble_id`, not from
    `MAX(marbles.local_id)`. Deleting a row never lets its id be reused."""

    def test_counter_bumped_on_create(self) -> None:
        from marbles import db

        self.run_cli("create", "first")
        conn = db.connect()
        try:
            (val,) = conn.execute(
                "SELECT next_marble_id FROM projects WHERE name = ?",
                ("demo",),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(val, 2)

    def test_id_not_reused_after_raw_delete(self) -> None:
        """Hard-deleting the top marble must not let its id be re-issued."""
        from marbles import db

        for n in range(1, 4):
            self.run_cli("create", f"m{n}")  # demo-1, demo-2, demo-3

        # Simulate a raw deletion (what `marbles delete` will do later).
        conn = db.connect()
        try:
            with conn:
                conn.execute(
                    "DELETE FROM marbles WHERE project = ? AND local_id = ?",
                    ("demo", 3),
                )
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("create", "next")
        self.assertIn("demo-4", stdout)
        self.assertNotIn("demo-3", stdout)

    def test_id_not_reused_after_all_deleted(self) -> None:
        """Even if every marble is deleted, the next id is N+1, not 1."""
        from marbles import db

        for n in range(1, 4):
            self.run_cli("create", f"m{n}")

        conn = db.connect()
        try:
            with conn:
                conn.execute(
                    "DELETE FROM marbles WHERE project = ?",
                    ("demo",),
                )
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("create", "next")
        self.assertIn("demo-4", stdout)

    def test_counter_independent_across_projects(self) -> None:
        """Each project has its own monotonic counter."""
        self.run_cli("create", "demo-a")
        self.run_cli("create", "demo-b")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        _, stdout, _ = self.run_cli("create", "other-a")
        self.assertIn("other-1", stdout)


class TestCreateEmptyTitle(CreateTestBase):
    def test_empty_title_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("create", "")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("title", stderr.lower())


if __name__ == "__main__":
    unittest.main()
