"""Tests for `marbles search`."""

from __future__ import annotations

import os
import unittest

from tests._base import MarblesTestCase


class SearchTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli("init", "demo")


class TestSearch(SearchTestBase):
    def test_finds_title_match(self) -> None:
        self.run_cli("create", "Implement the parser")
        _, stdout, _ = self.run_cli("search", "parser")
        self.assertIn("demo-1", stdout)

    def test_finds_description_match(self) -> None:
        self.run_cli(
            "create", "T", "--description", "Refactor the auth module"
        )
        _, stdout, _ = self.run_cli("search", "auth")
        self.assertIn("demo-1", stdout)

    def test_case_insensitive(self) -> None:
        self.run_cli("create", "Implement the PARSER")
        _, stdout, _ = self.run_cli("search", "parser")
        self.assertIn("demo-1", stdout)

        self.run_cli("create", "Refactor module")
        _, stdout, _ = self.run_cli("search", "REFACTOR")
        self.assertIn("demo-2", stdout)

    def test_no_match_returns_none(self) -> None:
        self.run_cli("create", "Anything")
        _, stdout, _ = self.run_cli("search", "doesnotexist")
        self.assertIn("(none)", stdout)

    def test_project_isolation(self) -> None:
        self.run_cli("create", "demo parser")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("create", "other parser")

        _, stdout, _ = self.run_cli("search", "parser")
        self.assertIn("other-1", stdout)
        self.assertNotIn("demo-1", stdout)


class TestFilepathsGrepRemoved(SearchTestBase):
    """`filepaths-grep` was removed; the subcommand should no longer exist."""

    def test_subcommand_no_longer_registered(self) -> None:
        exit_code, _, stderr = self.run_cli("filepaths-grep", "x")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("invalid choice", stderr)


class TestSearchOutsideProject(MarblesTestCase):
    def test_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("search", "x")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


if __name__ == "__main__":
    unittest.main()
