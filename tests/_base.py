"""Base test case for marbles.

Every test gets its own temp directory used both as the DB location (via the
`MARBLES_DB` env var) and as the working directory (so `.marbles/config`
created by tests doesn't leak between cases). The CLI is invoked in-process
to keep tests fast and to surface stack traces directly.
"""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


class MarblesTestCase(unittest.TestCase):
    """Test case with isolated DB and working directory."""

    def setUp(self) -> None:
        self._orig_cwd = os.getcwd()
        self._orig_marbles_db = os.environ.get("MARBLES_DB")

        self._tempdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tempdir.name)

        self.db_path = self.tmp_path / "marbles.db"
        self.work_path = self.tmp_path / "work"
        self.work_path.mkdir()

        os.environ["MARBLES_DB"] = str(self.db_path)
        os.chdir(self.work_path)

    def tearDown(self) -> None:
        os.chdir(self._orig_cwd)
        if self._orig_marbles_db is None:
            os.environ.pop("MARBLES_DB", None)
        else:
            os.environ["MARBLES_DB"] = self._orig_marbles_db
        self._tempdir.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        """Invoke the CLI in-process. Returns (exit_code, stdout, stderr)."""
        from marbles.cli import main

        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                exit_code = main(list(args))
            except SystemExit as exc:
                if isinstance(exc.code, int):
                    exit_code = exc.code
                elif exc.code is None:
                    exit_code = 0
                else:
                    exit_code = 1
        return exit_code, stdout.getvalue(), stderr.getvalue()
