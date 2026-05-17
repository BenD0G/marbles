"""Tests for ID parsing and formatting."""

from __future__ import annotations

import unittest

from marbles.ids import (
    format_escalation_id,
    format_improvement_id,
    format_marble_id,
    parse_escalation_id,
    parse_improvement_id,
    parse_marble_id,
)


class TestMarbleIds(unittest.TestCase):
    def test_format(self) -> None:
        self.assertEqual(format_marble_id("marbles", 1), "marbles-1")
        self.assertEqual(format_marble_id("seventh-chronicle", 42), "seventh-chronicle-42")

    def test_parse_simple(self) -> None:
        self.assertEqual(parse_marble_id("marbles-1"), ("marbles", 1))

    def test_parse_with_dashed_project(self) -> None:
        self.assertEqual(
            parse_marble_id("seventh-chronicle-42"), ("seventh-chronicle", 42)
        )

    def test_round_trip(self) -> None:
        for project, n in (("a", 1), ("a-b-c", 42), ("x123", 999)):
            self.assertEqual(parse_marble_id(format_marble_id(project, n)), (project, n))

    def test_parse_rejects_no_dash(self) -> None:
        with self.assertRaises(ValueError):
            parse_marble_id("marbles")

    def test_parse_rejects_no_digits(self) -> None:
        with self.assertRaises(ValueError):
            parse_marble_id("marbles-abc")

    def test_parse_rejects_empty_project(self) -> None:
        with self.assertRaises(ValueError):
            parse_marble_id("-5")

    def test_parse_rejects_zero(self) -> None:
        with self.assertRaises(ValueError):
            parse_marble_id("marbles-0")


class TestImprovementIds(unittest.TestCase):
    def test_format(self) -> None:
        self.assertEqual(format_improvement_id(7), "imp-7")

    def test_parse(self) -> None:
        self.assertEqual(parse_improvement_id("imp-7"), 7)

    def test_parse_rejects_wrong_prefix(self) -> None:
        with self.assertRaises(ValueError):
            parse_improvement_id("esc-7")

    def test_parse_rejects_no_int(self) -> None:
        with self.assertRaises(ValueError):
            parse_improvement_id("imp-foo")


class TestEscalationIds(unittest.TestCase):
    def test_format(self) -> None:
        self.assertEqual(format_escalation_id(3), "esc-3")

    def test_parse(self) -> None:
        self.assertEqual(parse_escalation_id("esc-3"), 3)

    def test_parse_rejects_wrong_prefix(self) -> None:
        with self.assertRaises(ValueError):
            parse_escalation_id("imp-3")


if __name__ == "__main__":
    unittest.main()
