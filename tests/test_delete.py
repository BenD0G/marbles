"""Tests for `marbles delete`, `marbles improvement delete`,
`marbles escalation delete`.

Delete is hard delete (row gone). It refuses any marble with dep edges in
either direction; the agent must run `marbles dep rm` first. Improvements
and escalations have no deps to consider.
"""

from __future__ import annotations

import unittest

from tests._base import MarblesTestCase


class DeleteTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


# ----- marbles delete -----


class TestMarblesDeleteHappy(DeleteTestBase):
    def test_delete_single_leaf(self) -> None:
        self.run_cli("create", "Build the parser")
        exit_code, stdout, _ = self.run_cli("delete", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Deleted demo-1", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
                ("demo", 1),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNone(row)

    def test_delete_bulk(self) -> None:
        for n in range(1, 4):
            self.run_cli("create", f"m{n}")
        exit_code, stdout, _ = self.run_cli(
            "delete", "demo-1", "demo-2", "demo-3"
        )
        self.assertEqual(exit_code, 0)
        self.assertIn("Deleted demo-1", stdout)
        self.assertIn("Deleted demo-2", stdout)
        self.assertIn("Deleted demo-3", stdout)

        from marbles import db

        conn = db.connect()
        try:
            (n,) = conn.execute(
                "SELECT COUNT(*) FROM marbles WHERE project = ?", ("demo",)
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(n, 0)

    def test_delete_works_for_in_progress(self) -> None:
        self.run_cli("create", "Build the parser")
        self.run_cli("claim", "demo-1")
        exit_code, _, _ = self.run_cli("delete", "demo-1")
        self.assertEqual(exit_code, 0)

    def test_delete_works_for_closed(self) -> None:
        self.run_cli("create", "Build the parser")
        self.run_cli("close", "demo-1")
        exit_code, _, _ = self.run_cli("delete", "demo-1")
        self.assertEqual(exit_code, 0)

    def test_confirmation_includes_title_and_stats(self) -> None:
        self.run_cli(
            "create",
            "Build the parser",
            "--description",
            "A longer body about the parser",
            "--filepath",
            "src/foo.py",
            "--filepath",
            "src/bar.py",
        )
        _, stdout, _ = self.run_cli("delete", "demo-1")
        self.assertIn("Build the parser", stdout)
        # description length and filepath count should be visible
        self.assertIn("30", stdout)  # len("A longer body about the parser") == 30
        self.assertIn("2", stdout)  # 2 filepaths

    def test_id_not_reused_after_delete(self) -> None:
        """Cross-check with marbles-11: delete then create gets a new id."""
        self.run_cli("create", "m1")
        self.run_cli("delete", "demo-1")
        _, stdout, _ = self.run_cli("create", "m2")
        self.assertIn("demo-2", stdout)
        self.assertNotIn("demo-1", stdout)


class TestMarblesDeleteRefusesOnDeps(DeleteTestBase):
    def _build_chain(self) -> None:
        self.run_cli("create", "blocker")  # demo-1
        self.run_cli("create", "middle", "--blocked-by", "demo-1")  # demo-2
        self.run_cli("create", "tip", "--blocked-by", "demo-2")  # demo-3

    def test_refuses_if_blocks_something(self) -> None:
        self._build_chain()
        exit_code, stdout, stderr = self.run_cli("delete", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("demo-1", stderr)
        self.assertIn("demo-2", stderr)  # the dependent
        # Marble must still exist.
        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
                ("demo", 1),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)

    def test_refuses_if_blocked_by_something(self) -> None:
        self._build_chain()
        exit_code, _, stderr = self.run_cli("delete", "demo-3")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("demo-3", stderr)
        self.assertIn("demo-2", stderr)  # the blocker

    def test_refuses_middle_with_both_edges(self) -> None:
        self._build_chain()
        exit_code, _, stderr = self.run_cli("delete", "demo-2")
        self.assertNotEqual(exit_code, 0)
        # error mentions both directions
        self.assertIn("demo-1", stderr)
        self.assertIn("demo-3", stderr)

    def test_error_mentions_dep_rm(self) -> None:
        self._build_chain()
        _, _, stderr = self.run_cli("delete", "demo-1")
        self.assertIn("dep rm", stderr)

    def test_bulk_all_or_nothing(self) -> None:
        """If any target has deps, none are deleted."""
        self._build_chain()
        # demo-3 is a leaf in the blocks sense (nothing depends on it) but
        # is blocked-by demo-2 — so it still has an edge.
        exit_code, _, _ = self.run_cli(
            "delete", "demo-3", "demo-1"  # demo-3 has an edge
        )
        self.assertNotEqual(exit_code, 0)
        # Both marbles should survive.
        from marbles import db

        conn = db.connect()
        try:
            (n,) = conn.execute(
                "SELECT COUNT(*) FROM marbles WHERE project = ?", ("demo",)
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(n, 3)

    def test_delete_after_dep_rm_succeeds(self) -> None:
        """After removing the edge, delete proceeds."""
        self._build_chain()
        self.run_cli("dep", "rm", "demo-2", "demo-1")
        self.run_cli("dep", "rm", "demo-3", "demo-2")
        exit_code, _, _ = self.run_cli("delete", "demo-1")
        self.assertEqual(exit_code, 0)


class TestMarblesDeleteErrors(DeleteTestBase):
    def test_unknown_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("delete", "demo-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("demo-99", stderr)
        self.assertIn("does not exist", stderr.lower())

    def test_unknown_id_in_bulk_aborts_all(self) -> None:
        """If any id is unknown, nothing is deleted."""
        self.run_cli("create", "m1")
        exit_code, _, _ = self.run_cli("delete", "demo-1", "demo-99")
        self.assertNotEqual(exit_code, 0)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM marbles WHERE project = ? AND local_id = ?",
                ("demo", 1),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)

    def test_cross_project_id_rejected(self) -> None:
        import os

        self.run_cli("create", "m1")
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        exit_code, _, stderr = self.run_cli("delete", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong to this project", stderr.lower())

    def test_outside_project_errors(self) -> None:
        import os

        os.chdir(self.tmp_path)  # no .marbles/config here
        exit_code, _, stderr = self.run_cli("delete", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


# ----- improvement delete -----


class TestImprovementDelete(DeleteTestBase):
    def test_delete_single(self) -> None:
        self.run_cli("improve", "Something is annoying")  # imp-1
        exit_code, stdout, _ = self.run_cli("improvement", "delete", "imp-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Deleted imp-1", stdout)
        self.assertIn("Something is annoying", stdout)

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT 1 FROM improvements WHERE rowid = 1"
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNone(row)

    def test_delete_bulk(self) -> None:
        for s in ("a", "b", "c"):
            self.run_cli("improve", s)
        exit_code, _, _ = self.run_cli(
            "improvement", "delete", "imp-1", "imp-2", "imp-3"
        )
        self.assertEqual(exit_code, 0)

        from marbles import db

        conn = db.connect()
        try:
            (n,) = conn.execute("SELECT COUNT(*) FROM improvements").fetchone()
        finally:
            conn.close()
        self.assertEqual(n, 0)

    def test_unknown_imp_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("improvement", "delete", "imp-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("imp-99", stderr)

    def test_cross_project_rejected(self) -> None:
        import os

        self.run_cli("improve", "demo's improvement")  # imp-1 (project=demo)

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")

        exit_code, _, stderr = self.run_cli("improvement", "delete", "imp-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("project", stderr.lower())


# ----- escalation delete -----


class TestEscalationDelete(DeleteTestBase):
    def test_delete_single(self) -> None:
        self.run_cli("raise", "Need a decision")  # esc-1
        exit_code, stdout, _ = self.run_cli("escalation", "delete", "esc-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Deleted esc-1", stdout)
        self.assertIn("Need a decision", stdout)

    def test_delete_bulk(self) -> None:
        for s in ("a", "b"):
            self.run_cli("raise", s)
        exit_code, _, _ = self.run_cli(
            "escalation", "delete", "esc-1", "esc-2"
        )
        self.assertEqual(exit_code, 0)

    def test_unknown_esc_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("escalation", "delete", "esc-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("esc-99", stderr)


if __name__ == "__main__":
    unittest.main()
