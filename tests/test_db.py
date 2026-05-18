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
        from marbles.db import SCHEMA_VERSION, connect

        conn1 = connect()
        conn1.close()
        conn2 = connect()
        try:
            (version,) = conn2.execute("PRAGMA user_version").fetchone()
            self.assertEqual(version, SCHEMA_VERSION)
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


class TestMigrationV2(MarblesTestCase):
    """Schema v2 adds `projects.next_marble_id`, backfilled from existing
    marbles. The counter is the only source of truth for the next local_id."""

    def _seed_v1(self, projects_with_max: dict[str, int | None]) -> None:
        """Build a v1-schema DB at self.db_path, seeded with the given projects.

        Maps project name -> max local_id (or None for an empty project).
        """
        import sqlite3 as _sqlite

        from marbles.db import MIGRATIONS

        conn = _sqlite.connect(self.db_path)
        try:
            conn.executescript(MIGRATIONS[1])
            conn.execute("PRAGMA user_version = 1")
            for name, max_id in projects_with_max.items():
                conn.execute(
                    "INSERT INTO projects (name, created_at) VALUES (?, 'now')",
                    (name,),
                )
                if max_id is not None:
                    for n in range(1, max_id + 1):
                        conn.execute(
                            "INSERT INTO marbles "
                            "(project, local_id, title, created_at, updated_at) "
                            "VALUES (?, ?, 't', 'now', 'now')",
                            (name, n),
                        )
            conn.commit()
        finally:
            conn.close()

    def test_backfill_from_dense_marbles(self) -> None:
        from marbles.db import connect

        self._seed_v1({"a": 3, "b": 7})
        conn = connect()
        try:
            rows = dict(conn.execute(
                "SELECT name, next_marble_id FROM projects"
            ).fetchall())
        finally:
            conn.close()
        self.assertEqual(rows["a"], 4)
        self.assertEqual(rows["b"], 8)

    def test_backfill_empty_project_starts_at_1(self) -> None:
        from marbles.db import connect

        self._seed_v1({"empty": None})
        conn = connect()
        try:
            (val,) = conn.execute(
                "SELECT next_marble_id FROM projects WHERE name = 'empty'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(val, 1)

    def test_backfill_with_sparse_local_ids(self) -> None:
        """Even if local_ids are non-contiguous, next is MAX+1."""
        import sqlite3 as _sqlite

        from marbles.db import MIGRATIONS, connect

        conn = _sqlite.connect(self.db_path)
        try:
            conn.executescript(MIGRATIONS[1])
            conn.execute("PRAGMA user_version = 1")
            conn.execute(
                "INSERT INTO projects (name, created_at) VALUES ('sparse', 'now')"
            )
            for n in (1, 5, 9):
                conn.execute(
                    "INSERT INTO marbles "
                    "(project, local_id, title, created_at, updated_at) "
                    "VALUES ('sparse', ?, 't', 'now', 'now')",
                    (n,),
                )
            conn.commit()
        finally:
            conn.close()

        conn = connect()
        try:
            (val,) = conn.execute(
                "SELECT next_marble_id FROM projects WHERE name = 'sparse'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(val, 10)

    def test_migration_idempotent(self) -> None:
        from marbles.db import SCHEMA_VERSION, connect

        self._seed_v1({"a": 3})
        connect().close()
        # Second connect should be a no-op.
        connect().close()

        import sqlite3 as _sqlite

        conn = _sqlite.connect(self.db_path)
        try:
            (val,) = conn.execute(
                "SELECT next_marble_id FROM projects WHERE name = 'a'"
            ).fetchone()
            (version,) = conn.execute("PRAGMA user_version").fetchone()
        finally:
            conn.close()
        self.assertEqual(val, 4)
        self.assertEqual(version, SCHEMA_VERSION)


class TestMigrationV3(MarblesTestCase):
    """Schema v3 drops the `filepaths` column from the marbles table."""

    def test_filepaths_column_removed_on_fresh_db(self) -> None:
        from marbles.db import connect

        conn = connect()
        try:
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(marbles)")
            }
        finally:
            conn.close()
        self.assertNotIn("filepaths", cols)

    def test_v2_db_migrates_filepaths_away(self) -> None:
        """A DB sitting at v2 with rows containing filepaths gets migrated."""
        import sqlite3 as _sqlite

        from marbles.db import MIGRATIONS, connect

        conn = _sqlite.connect(self.db_path)
        try:
            conn.executescript(MIGRATIONS[1])
            conn.executescript(MIGRATIONS[2])
            conn.execute("PRAGMA user_version = 2")
            conn.execute(
                "INSERT INTO projects (name, created_at, next_marble_id) "
                "VALUES ('p', 'now', 2)"
            )
            conn.execute(
                "INSERT INTO marbles "
                "(project, local_id, title, description, filepaths, "
                "created_at, updated_at) "
                "VALUES ('p', 1, 't', 'd', '[\"a.py\"]', 'now', 'now')"
            )
            conn.commit()
        finally:
            conn.close()

        conn = connect()
        try:
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(marbles)")
            }
            row = conn.execute(
                "SELECT title, description FROM marbles WHERE project='p' "
                "AND local_id=1"
            ).fetchone()
        finally:
            conn.close()
        self.assertNotIn("filepaths", cols)
        self.assertEqual(row["title"], "t")
        self.assertEqual(row["description"], "d")


if __name__ == "__main__":
    unittest.main()
