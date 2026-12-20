#!/usr/bin/env python3
"""Offline tests of the held-game clients' time limit and failures: debug_server.call against a server that never
answers, Session.do against an SD card folder no game reads, and harness.py's exit codes. Needs sloperinaGZ's
remote.py (session.find_remote: $SLOPERINA_REPO/tools); those tests are skipped without it.

    python3 -m unittest discover -s tools/harness/tests -v
"""
import argparse
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import debug_server as dbg  # noqa: E402
import harness  # noqa: E402
import session  # noqa: E402


class Limit(unittest.TestCase):
    def tearDown(self):
        dbg.DEADLINE = dbg.LIMIT_S = None


class DebugServer(Limit):
    def setUp(self):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)                          # accepts, never answers
        self.port = mock.patch.object(dbg.ports, "port", return_value=self.server.getsockname()[1])
        self.port.start()

    def tearDown(self):
        self.port.stop()
        self.server.close()
        super().tearDown()

    def test_the_limit_cuts_a_long_call_short(self):
        dbg.set_deadline(0.6)
        t0 = time.monotonic()
        with self.assertRaises(dbg.OutOfTime):
            dbg.call("status", timeout=120)
        self.assertLess(time.monotonic() - t0, 2)

    def test_without_a_limit_a_silent_server_is_no_answer(self):
        with self.assertRaises(ConnectionError):
            dbg.call("status", timeout=0.3)

    def test_no_time_left_fails_before_calling(self):
        dbg.set_deadline(0)
        with self.assertRaises(dbg.OutOfTime):
            dbg.call("status")

    def test_grace_gives_time_back_and_restores_the_limit(self):
        dbg.set_deadline(0)
        before = dbg.DEADLINE
        with dbg.grace(5):
            self.assertGreater(dbg.left(10, "x"), 4)
        self.assertEqual(dbg.DEADLINE, before)


@unittest.skipUnless(session.find_remote(), "no remote.py (set SLOPERINA_REPO)")
class Do(Limit):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sd = Path(self.tmp.name)
        self.remote_dir = self.sd / "sloperinaGZ/remote"
        self.remote_dir.mkdir(parents=True)
        self.s = object.__new__(session.Session)
        self.s.sd, self.s.info, self.s.dbg = self.sd, {}, dbg

    def tearDown(self):
        self.tmp.cleanup()
        super().tearDown()

    def game(self, answers, end):
        """A stand-in for the plugin: takes the script, writes `answers` and maybe its end."""
        def take():
            cmd = self.remote_dir / "cmd.txt"
            while not cmd.exists():
                time.sleep(0.01)
            tag = cmd.read_text().split("\n")[0].split()[1]
            cmd.unlink()
            with open(self.remote_dir / "out.txt", "a") as f:
                for k, text in enumerate(answers):
                    f.write(f"{100 + k} {tag} {text}\n")
                if end:
                    f.write(f"200 {tag} end\n")
        threading.Thread(target=take, daemon=True).start()

    def test_a_script_never_taken_is_removed(self):
        with self.assertRaises(session.NoAnswer) as e:
            self.s.do("status", timeout=0.3, wait_free=0.1)
        self.assertIn("wasn't taken", str(e.exception))
        self.assertFalse((self.remote_dir / "cmd.txt").exists())

    def test_under_the_limit_it_is_out_of_time(self):
        dbg.set_deadline(0.4)
        with self.assertRaises(dbg.OutOfTime) as e:
            self.s.do("status", timeout=40)
        self.assertIn("wasn't taken", str(e.exception))

    def test_another_clients_script_is_left_alone(self):
        (self.remote_dir / "cmd.txt").write_text("id abc\nwait 10\n")
        with self.assertRaises(session.NoAnswer) as e:
            self.s.do("status", timeout=0.3, wait_free=0.1)
        self.assertIn("another client's", str(e.exception))
        self.assertTrue((self.remote_dir / "cmd.txt").exists())

    def test_a_script_still_running_says_how_far_it_got(self):
        self.game(["1 ok"], end=False)
        shown = []
        with self.assertRaises(session.NoAnswer) as e:
            self.s.do("wait 30", "status", timeout=0.5, show=shown.append)
        self.assertIn("still running in the game after 1 answered", str(e.exception))
        self.assertEqual(e.exception.texts, ["1 ok"])
        self.assertEqual(shown, ["1 ok"])

    def test_a_refused_line(self):
        self.game(["1 err no such item"], end=True)
        with self.assertRaises(session.Refused):
            self.s.do("get nothing", timeout=2)

    def test_answers_without_check(self):
        self.game(["1 ok", "2 err no"], end=True)
        self.assertEqual(self.s.do("a", "b", timeout=2, check=False), ["1 ok", "2 err no"])


class ExitCodes(Limit):
    def code(self, exc, cmd="do"):
        def boom(a):
            raise exc
        with mock.patch.object(harness, "session_cmd", boom), mock.patch("sys.stderr"):
            return harness.client_cmd(argparse.Namespace(cmd=cmd, within=5, words=[]))

    def test_codes(self):
        self.assertEqual(self.code(dbg.OutOfTime("x")), 124)
        self.assertEqual(self.code(session.Refused("x")), 1)
        self.assertEqual(self.code(session.NoAnswer("x")), 2)
        self.assertEqual(self.code(ConnectionError("x")), 2)
        self.assertEqual(self.code(ValueError("bad json")), 2)

    def test_within_is_taken_out_of_menu_words(self):
        self.assertEqual(harness.within(["goto", "a", "--within", "90", "--", "shot", "x.png"]),
                         (["goto", "a", "--", "shot", "x.png"], 90.0))
        self.assertEqual(harness.within(["state"]), (["state"], harness.CLIENT_S))


if __name__ == "__main__":
    unittest.main()
