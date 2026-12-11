"""Tests for streams, stations, steps, ideas, needs-you, the plain-English check and the board."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import textwrap

from tests._base import MarblesTestCase


def _set_status(local_id: int, status: str) -> None:
    from marbles import db

    conn = db.connect()
    try:
        closed = "2026-12-01T00:00:00+00:00" if status == "closed" else None
        conn.execute(
            "UPDATE marbles SET status = ?, closed_at = ? WHERE project = 'demo' AND local_id = ?",
            (status, closed, local_id),
        )
        conn.commit()
    finally:
        conn.close()


NOW = [
    "--now", "paper trading v2 since 10 December.",
    "--result", "4 to 9 December, 31% a year above today's model at $40k.",
    "--blocking", "restarts lose some inputs for up to 2 hours.",
    "--next", "a week of paper trading, then a full re-test.",
    "--needs-you", "nothing yet; your go comes after the re-test.",
]


def _now(**lines: str) -> list[str]:
    """NOW with some lines replaced, by flag name without dashes (needs_you for --needs-you)."""
    out = list(NOW)
    for name, text in lines.items():
        out[out.index("--" + name.replace("_", "-")) + 1] = text
    return out


class StreamTestBase(MarblesTestCase):
    def setUp(self) -> None:
        super().setUp()
        os.environ["XDG_STATE_HOME"] = str(self.tmp_path / "state")
        self.run_cli("init", "demo")
        self.ok("words", "add", "v2")
        self.ok("stream", "add", "five-minute", "--name", "Five-minute model v2", "--goal", "Trade v2 with real money.")
        self.ok("station", "add", "five-minute", "Build the inputs")  # stn-1
        self.ok("station", "add", "five-minute", "Real money")  # stn-2

    def tearDown(self) -> None:
        os.environ.pop("XDG_STATE_HOME", None)
        super().tearDown()

    def ok(self, *args: str) -> str:
        code, out, err = self.run_cli(*args)
        self.assertEqual(code, 0, f"{args}: {err}")
        return out

    def refused(self, *args: str) -> str:
        code, _, err = self.run_cli(*args)
        self.assertNotEqual(code, 0, f"{args} should have been refused")
        return err

    def data(self) -> dict:
        return json.loads(self.ok("board", "--json"))

    def step(self, data: dict, step_id: str) -> dict:
        for stream in data["streams"]:
            for station in stream["stations"]:
                for step in station["steps"]:
                    if step["id"] == step_id:
                        return step
        raise AssertionError(f"{step_id} not on the board")


class TestPlainCheck(MarblesTestCase):
    def check(self, text: str, kind: str = "step", allowed=()) -> list[str]:
        from marbles.plain import check

        return check(text, kind, frozenset(allowed))

    def test_plain_text_passes(self) -> None:
        self.assertEqual(self.check("Switch the live account on the hour"), [])
        self.assertEqual(self.check("Profit of $40k in the 2nd week", "idea"), [])

    def test_flags_what_agents_leak(self) -> None:
        cases = {
            "Finish den-1909 first": "task ids",
            "See PR #504": "pull request",
            "Edit research/live/unidesk.py": "file paths",
            "Fix the m5_cols table": "code symbols",
            "Wire UnifiedLiveModel in": "code names",
            "Pin build 6a15144c": "hashes",
            "Compare R0 and V0": "letters and digits",
            "Check the KKT margin": "acronyms",
        }
        for text, what in cases.items():
            problems = self.check(text, "idea")
            self.assertTrue(any(what in p for p in problems), f"{text!r}: {problems}")

    def test_length_and_sentence_limits(self) -> None:
        self.assertTrue(any("words" in p for p in self.check("one two three four five six seven eight nine ten eleven")))
        long_sentence = " ".join(["word"] * 22) + "."
        self.assertTrue(any("sentence" in p for p in self.check(long_sentence, "now")))

    def test_allowed_words_pass(self) -> None:
        self.assertNotEqual(self.check("Trade HIP-3 stocks with v2"), [])
        self.assertEqual(self.check("Trade HIP-3 stocks with v2", allowed={"HIP", "v2"}), [])


class TestStreamCommands(StreamTestBase):
    def test_list_and_show(self) -> None:
        out = self.ok("stream", "list")
        self.assertIn("five-minute", out)
        self.assertIn("0/0", out)
        out = self.ok("stream", "show", "five-minute")
        self.assertIn("stn-1 Build the inputs", out)
        self.assertIn("Where we are: (not written", out)

    def test_bad_key_and_jargon_refused(self) -> None:
        self.assertIn("stream key", self.refused("stream", "add", "x1", "--name", "A", "--goal", "B"))
        err = self.refused("stream", "add", "risk", "--name", "Risk dial", "--goal", "Raise risk_mult in den-12")
        self.assertIn("plain-English check", err)

    def test_now_is_five_checked_lines_and_stamped(self) -> None:
        err = self.refused("stream", "now", "five-minute", "Paper trading started last night.")
        self.assertIn("five labelled lines", err)
        self.assertIn("five labelled lines", self.refused("stream", "now", "five-minute", *NOW[:-2]))
        err = self.refused("stream", "now", "five-minute", *_now(result="Paper runs bundle 653aa928"))
        self.assertIn("Result: hashes", err)
        long_line = " ".join(["word"] * 17)
        self.assertIn("Next: 17 words", self.refused("stream", "now", "five-minute", *_now(next=long_line)))
        fifteen = " ".join(["word"] * 15)
        err = self.refused("stream", "now", "five-minute", *_now(now=fifteen, result=fifteen, blocking=fifteen, next=fifteen))
        self.assertIn("in all", err)
        self.ok("stream", "now", "five-minute", *NOW)
        stream = self.data()["streams"][0]
        self.assertEqual(
            stream["now_lines"],
            [
                ["Now", "paper trading v2 since 10 December."],
                ["Result", "4 to 9 December, 31% a year above today's model at $40k."],
                ["Blocking", "restarts lose some inputs for up to 2 hours."],
                ["Next", "a week of paper trading, then a full re-test."],
                ["Needs you", "nothing yet; your go comes after the re-test."],
            ],
        )
        self.assertTrue(stream["now"].startswith("Now: paper trading"))
        self.assertTrue(stream["now_at"])
        out = self.ok("stream", "show", "five-minute")
        self.assertIn("\n  Blocking: restarts lose some inputs", out)

    def test_older_free_text_now_still_shows(self) -> None:
        from marbles import db

        conn = db.connect()
        try:
            conn.execute("UPDATE streams SET now = 'Paper trading started.', now_at = '2026-12-01T00:00:00+00:00'")
            conn.commit()
        finally:
            conn.close()
        stream = self.data()["streams"][0]
        self.assertIsNone(stream["now_lines"])
        self.assertEqual(stream["now"], "Paper trading started.")
        self.assertIn("marbles closed since): Paper trading started.", self.ok("stream", "show", "five-minute"))

    def test_needs_you_line_up_to_twenty_words(self) -> None:
        twenty = "Decide whether old close-everything commands re-run at each restart. If one exists, a restart closes every open position at once."
        self.assertEqual(len(twenty.split()), 20)
        self.ok("create", "Flatten commands at restart", "--needs-you", twenty)
        self.assertIn("21 words", self.refused("create", "Another", "--needs-you", twenty + " Today."))

    def test_station_order_and_removal(self) -> None:
        self.ok("station", "add", "five-minute", "Paper trading", "--before", "stn-2")  # stn-3
        names = [s["name"] for s in self.data()["streams"][0]["stations"]]
        self.assertEqual(names, ["Build the inputs", "Paper trading", "Real money"])
        self.ok("step", "add", "stn-3", "Daily checks for a week")
        self.assertIn("still has 1 steps", self.refused("station", "rm", "stn-3"))
        self.ok("station", "rm", "stn-2")


class TestStepState(StreamTestBase):
    def test_states_follow_the_marbles(self) -> None:
        self.ok("create", "Inputs A")  # demo-1
        self.ok("create", "Inputs B", "--blocked-by", "demo-1")  # demo-2
        self.ok("step", "add", "stn-1", "Build the new inputs", "--marble", "demo-2")  # step-1
        self.ok("step", "add", "stn-1", "Write the release notes")  # step-2, no marbles
        data = self.data()
        step = self.step(data, "step-1")
        self.assertEqual(step["status"], "next")
        self.assertEqual(step["rolled_up"], ["demo-1"])  # an unplaced blocker rolls up
        self.assertEqual(step["total"], 2)
        self.assertEqual(self.step(data, "step-2")["status"], "next")

        self.ok("claim", "demo-1")
        self.assertEqual(self.step(self.data(), "step-1")["status"], "doing")

        _set_status(1, "closed")
        _set_status(2, "closed")
        data = self.data()
        self.assertEqual(self.step(data, "step-1")["status"], "done")
        self.assertTrue(self.step(data, "step-1")["done_at"])
        self.assertEqual(data["streams"][0]["stations"][0]["status"], "next")  # step-2 still to do
        self.ok("step", "update", "step-2", "--state", "done")
        data = self.data()
        self.assertEqual(data["streams"][0]["stations"][0]["status"], "done")
        self.assertEqual(data["streams"][0]["lately"][0]["text"], "Write the release notes")

    def test_wait_on_another_step_and_needs_you_later(self) -> None:
        self.ok("create", "Paper week")  # demo-1
        self.ok("step", "add", "stn-1", "Paper trading for a week", "--marble", "demo-1")  # step-1
        self.ok("create", "Ben's go", "--blocked-by", "demo-1", "--needs-you", "Say go for real money.")  # demo-2
        self.ok("create", "Switch", "--blocked-by", "demo-1")  # demo-3
        self.ok("step", "add", "stn-2", "Your go", "--marble", "demo-2")  # step-2
        self.ok("step", "add", "stn-2", "Switch the live account", "--marble", "demo-3")  # step-3
        data = self.data()
        go = self.step(data, "step-2")
        self.assertEqual(go["status"], "wait")  # blocked: the human's later, not now
        self.assertTrue(go["yours_later"])
        self.assertEqual(go["waits_on"], ["Paper trading for a week"])
        self.assertEqual(data["streams"][0]["needs"], [])
        self.assertEqual([n["id"] for n in data["streams"][0]["later"]], ["demo-2"])
        self.assertEqual(data["streams"][0]["later"][0]["after"], ["Paper trading for a week"])
        self.assertIn("later", self.ok("needs"))

        _set_status(1, "closed")
        data = self.data()
        self.assertEqual(self.step(data, "step-2")["status"], "you")
        self.assertEqual([n["id"] for n in data["streams"][0]["needs"]], ["demo-2"])
        self.assertEqual(data["streams"][0]["stations"][1]["status"], "you")
        self.assertIn("Needs the human:", self.ok("list"))

    def test_closed_needs_you_shows_as_answered(self) -> None:
        self.ok("create", "Key", "--needs-you", "Make the access key.")  # demo-1
        self.ok("step", "add", "stn-1", "Get access", "--marble", "demo-1")
        self.ok("close", "demo-1")
        lately = self.data()["streams"][0]["lately"]
        self.assertTrue(any(e["text"] == "Answered: Make the access key." for e in lately))

    def test_update_step_and_needs_you(self) -> None:
        self.ok("create", "Thing")  # demo-1
        self.ok("step", "add", "stn-1", "Do the thing")  # step-1
        self.refused("update", "demo-1", "--needs-you", "Approve the KKT change in den-4")
        self.ok("update", "demo-1", "--step", "step-1", "--needs-you", "Approve the change.")
        out = self.ok("show", "demo-1")
        self.assertIn("Step: step-1 Do the thing", out)
        self.assertIn("Needs the human: Approve the change.", out)
        self.ok("update", "demo-1", "--step", "none", "--needs-you", "")
        out = self.ok("show", "demo-1")
        self.assertIn("Step: (none)", out)
        self.assertNotIn("Needs the human", out)

    def test_dropped_step_and_loose_followups(self) -> None:
        self.ok("create", "Core")  # demo-1
        self.ok("step", "add", "stn-1", "Core work", "--marble", "demo-1")  # step-1
        self.ok("create", "Follow-up", "--blocked-by", "demo-1")  # demo-2: waits on a member, under no step
        self.assertEqual(self.data()["streams"][0]["loose"], 1)
        self.assertIn("demo-2: Follow-up", self.ok("stream", "show", "five-minute"))
        # one filed before the stream started was left out on purpose: the page doesn't count it
        conn = sqlite3.connect(os.environ["MARBLES_DB"])
        conn.execute("UPDATE streams SET created_at = '2999-01-01T00:00:00+00:00'")
        conn.commit()
        conn.close()
        self.assertEqual(self.data()["streams"][0]["loose"], 0)
        self.assertIn("demo-2: Follow-up", self.ok("stream", "show", "five-minute"))
        self.ok("step", "add", "stn-1", "Old plan")  # step-2
        self.ok("step", "update", "step-2", "--state", "dropped")
        self.assertEqual(self.step(self.data(), "step-2")["status"], "dropped")
        self.ok("step", "rm", "step-1")
        self.assertIn("Step: (none)", self.ok("show", "demo-1"))


class TestIdeas(StreamTestBase):
    def test_fates(self) -> None:
        self.ok("idea", "add", "Coinbase data is poor", "--stream", "five-minute", "--from", "Ben")  # idea-1
        self.ok("idea", "add", "Find a live source for liquidations")  # idea-2, unsorted
        data = self.data()
        self.assertEqual([i["id"] for i in data["unsorted"]], ["idea-2"])
        self.assertEqual(data["streams"][0]["ideas"][0]["fate"], "new")

        self.ok("idea", "move", "idea-2", "--stream", "five-minute")
        self.ok("idea", "park", "idea-2", "--why", "No source found yet.")
        self.ok("step", "add", "stn-1", "Better Coinbase prices")  # step-1
        self.ok("idea", "take", "idea-1", "--why", "Now a step.", "--step", "step-1")
        out = self.ok("ideas", "--all")
        self.assertIn("parked", out)
        self.assertIn("taken", out)
        lately = [e["text"] for e in self.data()["streams"][0]["lately"]]
        self.assertIn("Taken on: Coinbase data is poor", lately)
        self.ok("idea", "reopen", "idea-1")
        self.assertIn("idea-1", self.ok("ideas"))

    def test_plain_check_verbatim_and_repeats(self) -> None:
        self.refused("idea", "add", "Port m5_cols to Rust")
        self.ok("idea", "add", "Releasing the big new model was messy, and warranted a lot more of my attention than it got",
                "--verbatim", "--from", "Ben", "--source", "inbox:01ABC")
        out = self.ok("idea", "add", "anything", "--verbatim", "--source", "inbox:01ABC")
        self.assertIn("Already recorded idea-1", out)
        self.refused("idea", "park", "idea-1", "--why", "See den-3")


class TestRetired(StreamTestBase):
    def test_retired_commands_say_what_to_do(self) -> None:
        for args in (("raise", "Need a key"), ("improve", "slow test"), ("escalations",), ("improvement", "close", "imp-1")):
            err = self.refused(*args)
            self.assertIn("retired", err)
        self.assertIn("--needs-you", self.refused("raise", "x"))


class TestBoard(StreamTestBase):
    def test_page_embeds_the_data_safely(self) -> None:
        self.ok("idea", "add", "Watch for </script> in text", "--verbatim")
        path = self.tmp_path / "board.html"
        self.ok("board", "--out", str(path))
        html = path.read_text()
        self.assertIn('"key": "five-minute"', html)
        self.assertNotIn("Watch for </script>", html)
        self.assertIn("Watch for <\\/script>", html)
        self.assertNotIn("/*BOARD_DATA*/null", html)

    def _configure(self, script_body: str) -> None:
        script = self.tmp_path / "pub.py"
        script.write_text(textwrap.dedent(script_body))
        cfg_path = self.work_path / ".marbles" / "config"
        cfg = json.loads(cfg_path.read_text())
        cfg["board"] = {"publish": f"{sys.executable} {script}"}
        cfg_path.write_text(json.dumps(cfg))

    def test_publish_runs_the_command_and_skips_unchanged(self) -> None:
        from marbles import publish

        out_file = self.tmp_path / "published.txt"
        self._configure(f"""
            import sys, os
            with open({str(out_file)!r}, "a") as f:
                f.write(os.environ.get("MARBLES_NO_PUBLISH", "") + " " + open(sys.argv[1]).read()[:15] + "\\n")
        """)
        self.ok("board", "--publish")
        self.assertEqual(out_file.read_text().count("<!DOCTYPE html>"), 1)
        self.assertTrue(out_file.read_text().startswith("1 "))
        self.assertEqual(publish.publish("demo", only_if_changed=True), 0)
        self.assertEqual(out_file.read_text().count("<!DOCTYPE html>"), 1)  # unchanged: not sent again
        os.environ["MARBLES_NO_PUBLISH"] = "1"  # no detached run from the CLI call
        try:
            self.ok("stream", "now", "five-minute", *NOW)
        finally:
            os.environ.pop("MARBLES_NO_PUBLISH")
        publish.publish("demo", only_if_changed=True)
        self.assertEqual(out_file.read_text().count("<!DOCTYPE html>"), 2)

    def test_schedule_is_off_without_config_or_when_suppressed(self) -> None:
        from marbles import publish

        pending = publish.state_dir() / "board-demo.pending"
        publish.schedule("demo")
        self.assertFalse(pending.exists())
        self._configure("pass\n")
        os.environ["MARBLES_NO_PUBLISH"] = "1"
        try:
            publish.schedule("demo")
        finally:
            os.environ.pop("MARBLES_NO_PUBLISH")
        self.assertFalse(pending.exists())
