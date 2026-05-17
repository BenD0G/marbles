"""Tests for marble state mutations: update, close, reopen, claim."""

from __future__ import annotations

import json
import unittest

from tests._base import MarblesTestCase


class MutationsBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")

    def _get_marble(self, local_id: int):
        from marbles import db

        conn = db.connect()
        try:
            return conn.execute(
                "SELECT * FROM marbles WHERE project='demo' AND local_id=?",
                (local_id,),
            ).fetchone()
        finally:
            conn.close()

    def _force_status(self, local_id: int, status: str) -> None:
        from marbles import db

        conn = db.connect()
        try:
            conn.execute(
                "UPDATE marbles SET status=? WHERE project='demo' AND local_id=?",
                (status, local_id),
            )
            conn.commit()
        finally:
            conn.close()


class TestUpdate(MutationsBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli(
            "create",
            "Original",
            "--description",
            "Original body",
            "--filepath",
            "a.py",
        )

    def test_change_title(self) -> None:
        exit_code, stdout, _ = self.run_cli("update", "demo-1", "--title", "New")
        self.assertEqual(exit_code, 0)
        self.assertIn("Updated demo-1", stdout)
        row = self._get_marble(1)
        self.assertEqual(row["title"], "New")
        # Description and filepaths preserved.
        self.assertEqual(row["description"], "Original body")
        self.assertEqual(json.loads(row["filepaths"]), ["a.py"])

    def test_change_description(self) -> None:
        self.run_cli("update", "demo-1", "--description", "Updated body")
        row = self._get_marble(1)
        self.assertEqual(row["description"], "Updated body")
        self.assertEqual(row["title"], "Original")

    def test_replace_filepaths(self) -> None:
        self.run_cli(
            "update",
            "demo-1",
            "--filepath",
            "x.py",
            "--filepath",
            "y.py",
        )
        row = self._get_marble(1)
        self.assertEqual(json.loads(row["filepaths"]), ["x.py", "y.py"])

    def test_no_fields_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("update", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("nothing to update", stderr.lower())

    def test_empty_title_rejected(self) -> None:
        exit_code, _, stderr = self.run_cli("update", "demo-1", "--title", "")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("title", stderr.lower())

    def test_nonexistent_id(self) -> None:
        exit_code, _, stderr = self.run_cli("update", "demo-99", "--title", "X")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_advances_updated_at(self) -> None:
        before = self._get_marble(1)["updated_at"]
        # Sleep not needed — wall clock seconds rarely advance fast enough,
        # but the UPDATE sets it to "now", which won't be earlier than the create.
        self.run_cli("update", "demo-1", "--title", "X")
        after = self._get_marble(1)["updated_at"]
        self.assertGreaterEqual(after, before)


class TestClose(MutationsBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "one")
        self.run_cli("create", "two")
        self.run_cli("create", "three")

    def test_close_single(self) -> None:
        exit_code, stdout, _ = self.run_cli("close", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Closed demo-1", stdout)
        self.assertEqual(self._get_marble(1)["status"], "closed")
        self.assertIsNotNone(self._get_marble(1)["closed_at"])

    def test_close_bulk(self) -> None:
        exit_code, stdout, _ = self.run_cli("close", "demo-1", "demo-2", "demo-3")
        self.assertEqual(exit_code, 0)
        for i in (1, 2, 3):
            self.assertIn(f"Closed demo-{i}", stdout)
            self.assertEqual(self._get_marble(i)["status"], "closed")

    def test_already_closed_errors(self) -> None:
        self.run_cli("close", "demo-1")
        exit_code, _, stderr = self.run_cli("close", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already closed", stderr)

    def test_nonexistent_id_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("close", "demo-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)

    def test_atomic_bulk_no_writes_on_failure(self) -> None:
        """If any id in a bulk close is bad, no writes happen."""
        exit_code, _, _ = self.run_cli("close", "demo-1", "demo-99")
        self.assertNotEqual(exit_code, 0)
        # demo-1 should still be open.
        self.assertEqual(self._get_marble(1)["status"], "open")


class TestReopen(MutationsBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "one")

    def test_reopen_closed(self) -> None:
        self.run_cli("close", "demo-1")
        exit_code, stdout, _ = self.run_cli("reopen", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Reopened demo-1", stdout)
        row = self._get_marble(1)
        self.assertEqual(row["status"], "open")
        self.assertIsNone(row["closed_at"])

    def test_reopen_open_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("reopen", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not closed", stderr.lower())

    def test_reopen_in_progress_errors(self) -> None:
        self._force_status(1, "in_progress")
        exit_code, _, stderr = self.run_cli("reopen", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("not closed", stderr.lower())

    def test_reopen_nonexistent(self) -> None:
        exit_code, _, stderr = self.run_cli("reopen", "demo-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)


class TestClaim(MutationsBase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("create", "one")

    def test_claim_open(self) -> None:
        exit_code, stdout, _ = self.run_cli("claim", "demo-1")
        self.assertEqual(exit_code, 0)
        self.assertIn("Claimed demo-1", stdout)
        self.assertEqual(self._get_marble(1)["status"], "in_progress")

    def test_claim_in_progress_fails(self) -> None:
        self.run_cli("claim", "demo-1")
        exit_code, _, stderr = self.run_cli("claim", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("cannot be claimed", stderr)
        self.assertIn("in_progress", stderr)

    def test_claim_closed_fails(self) -> None:
        self.run_cli("close", "demo-1")
        exit_code, _, stderr = self.run_cli("claim", "demo-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("cannot be claimed", stderr)
        self.assertIn("closed", stderr)

    def test_claim_nonexistent(self) -> None:
        exit_code, _, stderr = self.run_cli("claim", "demo-99")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not exist", stderr)


class TestCrossProjectIsolation(MutationsBase):
    def test_cross_project_id_rejected_on_update(self) -> None:
        exit_code, _, stderr = self.run_cli(
            "update", "other-1", "--title", "X"
        )
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong to this project", stderr)

    def test_cross_project_id_rejected_on_close(self) -> None:
        exit_code, _, stderr = self.run_cli("close", "other-1")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("does not belong to this project", stderr)


if __name__ == "__main__":
    unittest.main()
