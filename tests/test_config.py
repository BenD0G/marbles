"""Tests for config resolution and walk-up-tree behavior."""

from __future__ import annotations

import json
import os
import unittest

from tests._base import MarblesTestCase


class TestFindProjectRoot(MarblesTestCase):
    def test_returns_none_in_empty_dir(self) -> None:
        from marbles.config import find_project_root

        self.assertIsNone(find_project_root())

    def test_finds_config_in_cwd(self) -> None:
        from marbles.config import find_project_root, write_config

        write_config(self.work_path, "test-project")
        self.assertEqual(find_project_root(), self.work_path.resolve())

    def test_walks_up_to_parent(self) -> None:
        from marbles.config import find_project_root, write_config

        write_config(self.work_path, "test-project")
        nested = self.work_path / "sub" / "deeper"
        nested.mkdir(parents=True)
        os.chdir(nested)
        self.assertEqual(find_project_root(), self.work_path.resolve())

    def test_explicit_start_arg(self) -> None:
        from marbles.config import find_project_root, write_config

        write_config(self.work_path, "test-project")
        nested = self.work_path / "sub"
        nested.mkdir()
        self.assertEqual(find_project_root(nested), self.work_path.resolve())

    def test_returns_none_at_filesystem_root(self) -> None:
        from marbles.config import find_project_root
        from pathlib import Path

        # Start from / — no .marbles/config should exist anywhere up to root.
        self.assertIsNone(find_project_root(Path("/")))


class TestLoadConfig(MarblesTestCase):
    def test_returns_none_when_no_config(self) -> None:
        from marbles.config import load_config

        self.assertIsNone(load_config())

    def test_parses_well_formed_config(self) -> None:
        from marbles.config import load_config, write_config

        write_config(self.work_path, "demo")
        config = load_config()
        assert config is not None
        self.assertEqual(config["project"], "demo")
        self.assertEqual(config["version"], 1)

    def test_raises_on_malformed_json(self) -> None:
        from marbles.config import CONFIG_DIR, CONFIG_FILE, load_config

        (self.work_path / CONFIG_DIR).mkdir()
        (self.work_path / CONFIG_DIR / CONFIG_FILE).write_text("{not json")
        with self.assertRaises(RuntimeError) as ctx:
            load_config()
        self.assertIn("Malformed", str(ctx.exception))


class TestWriteConfig(MarblesTestCase):
    def test_creates_dir_and_file(self) -> None:
        from marbles.config import CONFIG_DIR, CONFIG_FILE, write_config

        write_config(self.work_path, "abc")
        path = self.work_path / CONFIG_DIR / CONFIG_FILE
        self.assertTrue(path.is_file())

    def test_writes_valid_json_with_expected_fields(self) -> None:
        from marbles.config import CONFIG_DIR, CONFIG_FILE, write_config

        write_config(self.work_path, "abc")
        data = json.loads(
            (self.work_path / CONFIG_DIR / CONFIG_FILE).read_text()
        )
        self.assertEqual(data, {"project": "abc", "version": 1})

    def test_overwrites_existing(self) -> None:
        from marbles.config import CONFIG_DIR, CONFIG_FILE, write_config

        write_config(self.work_path, "first")
        write_config(self.work_path, "second")
        data = json.loads(
            (self.work_path / CONFIG_DIR / CONFIG_FILE).read_text()
        )
        self.assertEqual(data["project"], "second")


class TestCurrentProject(MarblesTestCase):
    def test_returns_project_name(self) -> None:
        from marbles.config import current_project, write_config

        write_config(self.work_path, "demo")
        self.assertEqual(current_project(), "demo")

    def test_raises_with_helpful_message_when_no_config(self) -> None:
        from marbles.config import NotAMarblesProjectError, current_project

        with self.assertRaises(NotAMarblesProjectError) as ctx:
            current_project()
        self.assertIn("marbles init", str(ctx.exception))

    def test_raises_when_config_missing_project_field(self) -> None:
        from marbles.config import CONFIG_DIR, CONFIG_FILE, current_project

        (self.work_path / CONFIG_DIR).mkdir()
        (self.work_path / CONFIG_DIR / CONFIG_FILE).write_text("{}")
        with self.assertRaises(RuntimeError):
            current_project()


if __name__ == "__main__":
    unittest.main()
