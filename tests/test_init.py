"""Tests for `marbles init`."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests._base import MarblesTestCase


class TestInitHappyPath(MarblesTestCase):
    def test_creates_config_with_name(self) -> None:
        exit_code, stdout, _stderr = self.run_cli("init", "demo")
        self.assertEqual(exit_code, 0)
        self.assertIn("demo", stdout)

        config_path = self.work_path / ".marbles" / "config"
        self.assertTrue(config_path.is_file())
        data = json.loads(config_path.read_text())
        self.assertEqual(data["project"], "demo")

    def test_registers_in_projects_table(self) -> None:
        self.run_cli("init", "demo")

        from marbles import db

        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT name FROM projects WHERE name = ?", ("demo",)
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["name"], "demo")


class TestInitCollision(MarblesTestCase):
    def test_collides_across_different_dirs(self) -> None:
        # First init succeeds.
        exit_code, _, _ = self.run_cli("init", "shared")
        self.assertEqual(exit_code, 0)

        # Move to a fresh dir and try again with the same name.
        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)

        exit_code, _stdout, stderr = self.run_cli("init", "shared")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already exists", stderr)
        self.assertIn("marbles init shared-worktree", stderr)
        self.assertIn("set once", stderr)

    def test_re_init_in_same_dir_errors(self) -> None:
        exit_code, _, _ = self.run_cli("init", "demo")
        self.assertEqual(exit_code, 0)

        exit_code, _stdout, stderr = self.run_cli("init", "demo")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("already exists in this directory", stderr)


class TestInitNameValidation(MarblesTestCase):
    def _expect_invalid(self, name: str) -> None:
        # Use `--` so argparse passes names starting with `-` as positional.
        exit_code, _stdout, stderr = self.run_cli("init", "--", name)
        self.assertNotEqual(exit_code, 0, f"name {name!r} should be invalid")
        self.assertIn("invalid", stderr.lower())

    def test_rejects_empty(self) -> None:
        # argparse will treat "" as a valid string positional, so this hits validation.
        self._expect_invalid("")

    def test_rejects_uppercase(self) -> None:
        self._expect_invalid("Demo")

    def test_rejects_leading_dash(self) -> None:
        self._expect_invalid("-demo")

    def test_rejects_spaces(self) -> None:
        self._expect_invalid("demo project")

    def test_rejects_special_chars(self) -> None:
        self._expect_invalid("demo!")

    def test_rejects_too_long(self) -> None:
        self._expect_invalid("a" * 65)

    def test_accepts_simple_name(self) -> None:
        exit_code, _, _ = self.run_cli("init", "demo")
        self.assertEqual(exit_code, 0)

    def test_accepts_dashed_name(self) -> None:
        exit_code, _, _ = self.run_cli("init", "demo-project")
        self.assertEqual(exit_code, 0)

    def test_accepts_alphanumeric(self) -> None:
        exit_code, _, _ = self.run_cli("init", "demo123")
        self.assertEqual(exit_code, 0)

    def test_accepts_leading_digit(self) -> None:
        exit_code, _, _ = self.run_cli("init", "2026-project")
        self.assertEqual(exit_code, 0)


class TestInitGitignore(MarblesTestCase):
    def test_adds_marbles_to_existing_gitignore(self) -> None:
        gitignore = self.work_path / ".gitignore"
        gitignore.write_text("*.pyc\nbuild/\n")

        self.run_cli("init", "demo")

        lines = gitignore.read_text().splitlines()
        self.assertIn(".marbles/", lines)

    def test_does_not_duplicate_marbles_entry(self) -> None:
        gitignore = self.work_path / ".gitignore"
        gitignore.write_text("*.pyc\n.marbles/\nbuild/\n")

        self.run_cli("init", "demo")

        content = gitignore.read_text()
        self.assertEqual(content.count(".marbles/"), 1)

    def test_handles_no_trailing_newline_in_gitignore(self) -> None:
        gitignore = self.work_path / ".gitignore"
        gitignore.write_text("*.pyc")  # no trailing newline

        self.run_cli("init", "demo")

        lines = gitignore.read_text().splitlines()
        self.assertIn("*.pyc", lines)
        self.assertIn(".marbles/", lines)

    def test_warns_when_no_gitignore(self) -> None:
        # No .gitignore at all.
        exit_code, _stdout, stderr = self.run_cli("init", "demo")
        self.assertEqual(exit_code, 0)
        self.assertIn("Warning", stderr)
        self.assertIn(".gitignore", stderr)

    def test_no_warning_when_gitignore_present(self) -> None:
        (self.work_path / ".gitignore").write_text("*.pyc\n")
        _, _, stderr = self.run_cli("init", "demo")
        self.assertNotIn("Warning", stderr)


class TestInitNoGitRepoRequired(MarblesTestCase):
    def test_works_without_git_repo(self) -> None:
        # The working dir contains no .git directory.
        self.assertFalse((self.work_path / ".git").exists())
        exit_code, _, _ = self.run_cli("init", "demo")
        self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
