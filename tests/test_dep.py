"""Tests for `marbles dep add` and `marbles dep rm` (with cycle detection)."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class DepTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")
        # Create a handful of marbles for testing.
        for i in range(1, 6):
            self.run_cli("create", f"m{i}")

    def _deps(self) -> list[tuple[int, int]]:
        from marbles import db

        conn = db.connect()
        try:
            rows = conn.execute(
                "SELECT marble_local_id, blocks_local_id FROM deps "
                "WHERE project = 'demo' ORDER BY marble_local_id, blocks_local_id"
            ).fetchall()
        finally:
            conn.close()
        return [(r["marble_local_id"], r["blocks_local_id"]) for r in rows]


class TestDepAdd(DepTestBase):
    def test_add_creates_edge(self) -> None:
        exit_code, stdout, _ = self.run_cli(
            "dep", "add", "demo-2", "demo-1"
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("demo-2", stdout)
        self.assertIn("demo-1", stdout)
        self.assertEqual(self._deps(), [(2, 1)])

    def test_add_self_blocking_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-1", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("cannot block itself", stderr)

    def test_add_duplicate_rejected(self) -> None:
        self.run_cli("dep", "add", "demo-2", "demo-1")
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-2", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already blocked by", stderr)

    def test_add_nonexistent_marble(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-99", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_add_nonexistent_blocker(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-1", "demo-99"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_add_direct_cycle_rejected(self) -> None:
        self.run_cli("dep", "add", "demo-1", "demo-2")  # 1 blocked by 2
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-2", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("cycle", stderr.lower())
        self.assertEqual(self._deps(), [(1, 2)])  # second edge not added

    def test_add_indirect_cycle_rejected(self) -> None:
        # Chain: 1 blocked_by 2, 2 blocked_by 3
        self.run_cli("dep", "add", "demo-1", "demo-2")
        self.run_cli("dep", "add", "demo-2", "demo-3")
        # Adding 3 blocked_by 1 would close the loop.
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "demo-3", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("cycle", stderr.lower())

    def test_add_long_chain_no_cycle(self) -> None:
        # 1->2->3->4 should be allowed (no cycle).
        self.run_cli("dep", "add", "demo-1", "demo-2")
        self.run_cli("dep", "add", "demo-2", "demo-3")
        exit_code, _, _ = self.run_cli("dep", "add", "demo-3", "demo-4")
        self.assertEqual(exit_code, 0)

    def test_add_cross_project_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "dep", "add", "other-1", "demo-1"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong", stderr)


class TestDepRm(DepTestBase):
    def test_rm_existing_edge(self) -> None:
        self.run_cli("dep", "add", "demo-2", "demo-1")
        exit_code, stdout, _ = self.run_cli("dep", "rm", "demo-2", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("demo-2", stdout)
        self.assertEqual(self._deps(), [])

    def test_rm_nonexistent_edge(self) -> None:
        exit_code, _, stderr = self.run_cli("dep", "rm", "demo-2", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("no dependency exists", stderr.lower())

    def test_rm_does_not_remove_other_edges(self) -> None:
        self.run_cli("dep", "add", "demo-2", "demo-1")
        self.run_cli("dep", "add", "demo-3", "demo-1")
        self.run_cli("dep", "rm", "demo-2", "demo-1")
        self.assertEqual(self._deps(), [(3, 1)])


class TestDepHelp(DepTestBase):
    def test_dep_no_action_prints_help(self) -> None:
        exit_code, stdout, _ = self.run_cli("dep")
        # Returns 1 when no subaction given; help printed.
        self.assertNotEqual(exit_code, 0)
        self.assertIn("add", stdout)
        self.assertIn("rm", stdout)


if __name__ == "__main__":
    unittest.main()
