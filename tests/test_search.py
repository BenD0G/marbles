"""Tests for `marbles search` and `marbles filepaths-grep`."""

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

    def test_does_not_search_filepaths(self) -> None:
        self.run_cli("create", "T", "--filepath", "auth.py")
        _, stdout, _ = self.run_cli("search", "auth")
        # title doesn't contain "auth"; description doesn't; filepaths shouldn't match.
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


class TestFilepathsGrep(SearchTestBase):
    def test_finds_path_substring(self) -> None:
        self.run_cli("create", "T", "--filepath", "src/auth/login.py")
        _, stdout, _ = self.run_cli("filepaths-grep", "auth")
        self.assertIn("demo-1", stdout)

    def test_finds_extension(self) -> None:
        self.run_cli("create", "T1", "--filepath", "foo.py")
        self.run_cli("create", "T2", "--filepath", "bar.js")
        _, stdout, _ = self.run_cli("filepaths-grep", ".py")
        self.assertIn("demo-1", stdout)
        self.assertNotIn("demo-2", stdout)

    def test_no_match_returns_none(self) -> None:
        self.run_cli("create", "T", "--filepath", "a.py")
        _, stdout, _ = self.run_cli("filepaths-grep", "nope")
        self.assertIn("(none)", stdout)

    def test_does_not_search_title(self) -> None:
        # Title contains "auth" but filepaths do not.
        self.run_cli("create", "auth module")
        _, stdout, _ = self.run_cli("filepaths-grep", "auth")
        self.assertIn("(none)", stdout)

    def test_project_isolation(self) -> None:
        self.run_cli("create", "T", "--filepath", "demo.py")

        other = self.tmp_path / "other"
        other.mkdir()
        os.chdir(other)
        self.run_cli("init", "other")
        self.run_cli("create", "T", "--filepath", "other.py")

        _, stdout, _ = self.run_cli("filepaths-grep", ".py")
        self.assertIn("other-1", stdout)
        self.assertNotIn("demo-1", stdout)


class TestSearchOutsideProject(MarblesTestCase):
    def test_errors(self) -> None:
        exit_code, _, stderr = self.run_cli("search", "x")
        self.assertNotEqual(exit_code, 0)
        self.assertIn("marbles init", stderr.lower())


if __name__ == "__main__":
    unittest.main()
