"""Tests for the database layer."""

from __future__ import annotations

import os
import sqlite3
import unittest

from tests._base import MarblesTestCase


class TestGetDbPath(MarblesTestCase):
    def test_env_var_takes_priority(self) -> None:
        from marbles.db import get_db_path

        target = self.tmp_path / "explicit.db"
        os.environ["MARBLES_DB"] = str(target)
        self.assertEqual(get_db_path(), target)

    def test_xdg_fallback(self) -> None:
        from marbles.db import get_db_path

        os.environ.pop("MARBLES_DB", None)
        prev_xdg = os.environ.get("XDG_DATA_HOME")
        xdg = self.tmp_path / "xdg"
        os.environ["XDG_DATA_HOME"] = str(xdg)
        try:
            self.assertEqual(get_db_path(), xdg / "marbles" / "marbles.db")
        finally:
            if prev_xdg is None:
                os.environ.pop("XDG_DATA_HOME", None)
            else:
                os.environ["XDG_DATA_HOME"] = prev_xdg

    def test_home_fallback(self) -> None:
        from marbles.db import get_db_path

        os.environ.pop("MARBLES_DB", None)
        prev_xdg = os.environ.pop("XDG_DATA_HOME", None)
        prev_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.tmp_path / "home")
        try:
            self.assertEqual(
                get_db_path(),
                self.tmp_path / "home" / ".local" / "share" / "marbles" / "marbles.db",
            )
        finally:
            if prev_xdg is not None:
                os.environ["XDG_DATA_HOME"] = prev_xdg
            if prev_home is not None:
                os.environ["HOME"] = prev_home

    def test_no_side_effects(self) -> None:
        """get_db_path should not create any directories or files."""
        from marbles.db import get_db_path

        target = self.tmp_path / "deeply" / "nested" / "marbles.db"
        os.environ["MARBLES_DB"] = str(target)
        _ = get_db_path()
        self.assertFalse(target.parent.exists())


class TestConnect(MarblesTestCase):
    def test_creates_db_file(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            self.assertTrue(self.db_path.exists())
        finally:
            conn.close()

    def test_creates_parent_dir(self) -> None:
        from marbles.db import connect

        deep = self.tmp_path / "deeply" / "nested" / "marbles.db"
        os.environ["MARBLES_DB"] = str(deep)
        conn = connect()
        try:
            self.assertTrue(deep.parent.is_dir())
        finally:
            conn.close()

    def test_wal_mode_enabled(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertEqual(mode.lower(), "wal")
        finally:
            conn.close()

    def test_foreign_keys_enabled(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            (fk,) = conn.execute("PRAGMA foreign_keys").fetchone()
            self.assertEqual(fk, 1)
        finally:
            conn.close()

    def test_user_version_advanced_to_head(self) -> None:
        from marbles.db import SCHEMA_VERSION, connect

        conn = connect()
        try:
            (version,) = conn.execute("PRAGMA user_version").fetchone()
            self.assertEqual(version, SCHEMA_VERSION)
        finally:
            conn.close()

    def test_all_tables_created(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            tables = {row["name"] for row in rows}
        finally:
            conn.close()
        for expected in ("projects", "marbles", "deps", "improvements", "escalations"):
            self.assertIn(expected, tables)

    def test_idempotent_second_connect(self) -> None:
        from marbles.db import connect

        conn1 = connect()
        conn1.close()
        conn2 = connect()
        try:
            (version,) = conn2.execute("PRAGMA user_version").fetchone()
            self.assertEqual(version, 1)
        finally:
            conn2.close()

    def test_row_factory_is_sqlite_row(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            row = conn.execute("SELECT 1 AS x").fetchone()
            self.assertEqual(row["x"], 1)
            self.assertIsInstance(row, sqlite3.Row)
        finally:
            conn.close()

    def test_marbles_status_check_constraint(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO marbles (project, local_id, title, status, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    ("p", 1, "t", "bogus", "now", "now"),
                )
        finally:
            conn.close()

    def test_deps_foreign_keys_enforced(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO deps (project, marble_local_id, blocks_local_id) "
                    "VALUES (?, ?, ?)",
                    ("p", 1, 2),
                )
        finally:
            conn.close()

    def test_marbles_unique_project_local_id(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            conn.execute(
                "INSERT INTO marbles (project, local_id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                ("p", 1, "t", "now", "now"),
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO marbles (project, local_id, title, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    ("p", 1, "other", "now", "now"),
                )
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
