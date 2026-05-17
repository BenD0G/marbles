"""Tests for `marbles status`."""

from __future__ import annotations

import unittest

from tests._base import MarblesTestCase


class TestStatusOutsideProject(MarblesTestCase):
    def test_errors_with_helpful_message(self) -> None:
        exit_code, _stdout, stderr = self.run_cli("status")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


class TestStatusInsideProject(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")

    def test_shows_project_name(self) -> None:
        exit_code, stdout, _ = self.run_cli("status")
        self.assertEqual(exit_code, 0)
        self.assertIn("Project: demo", stdout)

    def test_shows_db_path(self) -> None:
        _, stdout, _ = self.run_cli("status")
        self.assertIn(str(self.db_path), stdout)

    def test_zero_counts_when_no_marbles(self) -> None:
        _, stdout, _ = self.run_cli("status")
        self.assertIn("Open: 0", stdout)
        self.assertIn("In progress: 0", stdout)
        self.assertIn("Closed: 0", stdout)

    def test_counts_reflect_existing_marbles(self) -> None:
        from marbles import db

        conn = db.connect()
        try:
            now = "2026-05-17T10:00:00Z"
            for local_id, status in ((1, "open"), (2, "open"), (3, "in_progress"), (4, "closed")):
                conn.execute(
                    "INSERT INTO marbles (project, local_id, title, status, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ("demo", local_id, f"m{local_id}", status, now, now),
                )
            conn.commit()
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("status")
        self.assertIn("Open: 2", stdout)
        self.assertIn("In progress: 1", stdout)
        self.assertIn("Closed: 1", stdout)

    def test_isolated_from_other_projects(self) -> None:
        """Marbles in another project should NOT count toward this project's status."""
        from marbles import db

        conn = db.connect()
        try:
            now = "2026-05-17T10:00:00Z"
            conn.execute(
                "INSERT INTO projects (name, created_at) VALUES (?, ?)",
                ("other", now),
            )
            for local_id, status in ((1, "open"), (2, "closed")):
                conn.execute(
                    "INSERT INTO marbles (project, local_id, title, status, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ("other", local_id, f"o{local_id}", status, now, now),
                )
            conn.commit()
        finally:
            conn.close()

        _, stdout, _ = self.run_cli("status")
        self.assertIn("Open: 0", stdout)
        self.assertIn("Closed: 0", stdout)


if __name__ == "__main__":
    unittest.main()
