"""Tests for `marbles ready`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class ReadyTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestReadyBasic(ReadyTestBase):
    def test_empty_returns_none(self) -> None:
        _, stdout, _ = self.run_cli("ready")
        self.assertIn("(none)", stdout)

    def test_open_marble_with_no_deps_is_ready(self) -> None:
        self.run_cli("create", "T")
        _, stdout, _ = self.run_cli("ready")
        self.assertIn("demo-1", stdout)


class TestReadyWithDeps(ReadyTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "blocker")  # demo-1
        self.run_cli("create", "blocked", "--blocked-by", "demo-1")  # demo-2

    def test_blocked_marble_hidden_while_blocker_open(self) -> None:
        _, stdout, _ = self.run_cli("ready")
        self.assertIn("demo-1", stdout)  # blocker is open and unblocked
        self.assertNotIn("demo-2", stdout)  # blocked, hidden

    def test_blocked_marble_hidden_while_blocker_in_progress(self) -> None:
        self.run_cli("claim", "demo-1")
        _, stdout, _ = self.run_cli("ready")
        self.assertNotIn("demo-1", stdout)  # in_progress, not "open"
        self.assertNotIn("demo-2", stdout)  # blocker is in_progress

    def test_blocked_marble_shown_when_blocker_closed(self) -> None:
        self.run_cli("close", "demo-1")
        _, stdout, _ = self.run_cli("ready")
        self.assertNotIn("demo-1", stdout)  # closed
        self.assertIn("demo-2", stdout)  # now ready

    def test_marble_with_multiple_blockers_hidden_until_all_closed(self) -> None:
        self.run_cli("create", "another-blocker")  # demo-3
        # Add another blocker to demo-2: demo-2 also blocked by demo-3
        self.run_cli("dep", "add", "demo-2", "demo-3")
        self.run_cli("close", "demo-1")

        _, stdout, _ = self.run_cli("ready")
        self.assertNotIn("demo-2", stdout)  # still blocked by demo-3

        self.run_cli("close", "demo-3")
        _, stdout, _ = self.run_cli("ready")
        self.assertIn("demo-2", stdout)  # now all blockers closed


class TestReadyExcludesNonOpen(ReadyTestBase):
    def test_in_progress_not_ready(self) -> None:
        self.run_cli("create", "T")
        self.run_cli("claim", "demo-1")
        _, stdout, _ = self.run_cli("ready")
        self.assertNotIn("demo-1", stdout)

    def test_closed_not_ready(self) -> None:
        self.run_cli("create", "T")
        self.run_cli("close", "demo-1")
        _, stdout, _ = self.run_cli("ready")
        self.assertNotIn("demo-1", stdout)


class TestReadyProjectIsolation(ReadyTestBase):
    def test_other_project_marbles_excluded(self) -> None:
        self.run_cli("create", "demo work")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("create", "other work")

        # In other project's dir
        _, stdout, _ = self.run_cli("ready")
        self.assertIn("other-1", stdout)
        self.assertNotIn("demo-1", stdout)


class TestReadyOutsideProject(MarblesTestCase):
    def test_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("ready")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


if __name__ == "__main__":
    unittest.main()
