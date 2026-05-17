"""Tests for `marbles list`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class ListTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")

    def _set_status(self, local_id: int, status: str) -> None:
        from marbles import db

        conn = db.connect()
        try:
            conn.execute(
                "UPDATE marbles SET status = ? WHERE project = 'demo' AND local_id = ?",
                (status, local_id),
            )
            conn.commit()
        finally:
            conn.close()


class TestListEmpty(ListTestBase):
    def test_empty_project_prints_none(self) -> None:
        exit_code, stdout, _ = self.run_cli("list")
        self.assertEqual(exit_code, 0)
        self.assertIn("(none)", stdout)


class TestListDefault(ListTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "open one")
        self.run_cli("create", "in progress one")
        self.run_cli("create", "closed one")
        self._set_status(2, "in_progress")
        self._set_status(3, "closed")

    def test_default_shows_open_and_in_progress(self) -> None:
        _, stdout, _ = self.run_cli("list")
        self.assertIn("demo-1", stdout)
        self.assertIn("demo-2", stdout)
        self.assertNotIn("demo-3", stdout)

    def test_default_includes_status_column(self) -> None:
        _, stdout, _ = self.run_cli("list")
        self.assertIn("STATUS", stdout)
        self.assertIn("open", stdout)
        self.assertIn("in_progress", stdout)


class TestListFiltered(ListTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "o")
        self.run_cli("create", "ip")
        self.run_cli("create", "c")
        self._set_status(2, "in_progress")
        self._set_status(3, "closed")

    def test_status_open(self) -> None:
        _, stdout, _ = self.run_cli("list", "--status", "open")
        self.assertIn("demo-1", stdout)
        self.assertNotIn("demo-2", stdout)
        self.assertNotIn("demo-3", stdout)

    def test_status_in_progress(self) -> None:
        _, stdout, _ = self.run_cli("list", "--status", "in_progress")
        self.assertNotIn("demo-1", stdout)
        self.assertIn("demo-2", stdout)
        self.assertNotIn("demo-3", stdout)

    def test_status_closed(self) -> None:
        _, stdout, _ = self.run_cli("list", "--status", "closed")
        self.assertNotIn("demo-1", stdout)
        self.assertNotIn("demo-2", stdout)
        self.assertIn("demo-3", stdout)

    def test_status_all(self) -> None:
        _, stdout, _ = self.run_cli("list", "--status", "all")
        self.assertIn("demo-1", stdout)
        self.assertIn("demo-2", stdout)
        self.assertIn("demo-3", stdout)


class TestListCrossProjectIsolation(ListTestBase):
    def test_does_not_show_other_project_marbles(self) -> None:
        self.run_cli("create", "demo marble")

        # Init another project in another dir
        other = self.tmp_path / "other_work"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("create", "other marble")

        # In other project's dir
        _, stdout, _ = self.run_cli("list")
        self.assertIn("other-1", stdout)
        self.assertIn("other marble", stdout)
        self.assertNotIn("demo-1", stdout)
        self.assertNotIn("demo marble", stdout)

        # Move back to demo project
        os.chdir(self.work_path)
        _, stdout, _ = self.run_cli("list")
        self.assertIn("demo-1", stdout)
        self.assertIn("demo marble", stdout)
        self.assertNotIn("other-1", stdout)


class TestListOutsideProject(MarblesTestCase):
    def test_errors_when_not_in_project(self) -> None:
        exit_code, _, stderr = self.run_cli("list")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


if __name__ == "__main__":
    unittest.main()
