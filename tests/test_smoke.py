"""Smoke tests verifying the CLI shell is wired up."""

from __future__ import annotations

import unittest

from tests._base import MarblesTestCase


class TestSmoke(MarblesTestCase):
    def test_help_succeeds(self) -> None:
        exit_code, stdout, _stderr = self.run_cli("--help")
        self.assertEqual(exit_code, 0)
        self.assertIn("usage:", stdout)

    def test_version_succeeds(self) -> None:
        exit_code, stdout, _stderr = self.run_cli("--version")
        self.assertEqual(exit_code, 0)
        self.assertIn("marbles", stdout)

    def test_no_args_prints_help(self) -> None:
        exit_code, stdout, _stderr = self.run_cli()
        self.assertEqual(exit_code, 0)
        self.assertIn("usage:", stdout)

    def test_run_cli_captures_stderr_on_unknown_subcommand(self) -> None:
        exit_code, _stdout, stderr = self.run_cli("does-not-exist")
        self.assertNotEqual(exit_code, 0)
        self.assertTrue(stderr)


if __name__ == "__main__":
    unittest.main()
