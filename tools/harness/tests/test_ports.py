#!/usr/bin/env python3
"""Offline tests of ports.py: a boot takes the usual port when it is free and the next free one when something holds
it, and every client reads the boot's choice.

    python3 -m unittest discover -s tools/harness/tests -v
"""
import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import ports  # noqa: E402


def free_run(kind, length):
    """The first of `length` consecutive ports nothing listens on, well away from the real ones."""
    for start in range(47000, 60000, 97):
        socks = []
        try:
            for n in range(start, start + length):
                s = socket.socket(socket.AF_INET, kind); s.bind(("127.0.0.1", n)); socks.append(s)
            return start
        except OSError:
            continue
        finally:
            for s in socks:
                s.close()
    raise unittest.SkipTest("no run of free ports")


class Ports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.saved = (ports.FILE, dict(ports.USUAL))
        ports.FILE = Path(self.dir.name) / "state" / "ports.json"
        ports.USUAL.update(debug=free_run(socket.SOCK_STREAM, 4), hook=free_run(socket.SOCK_DGRAM, 4))
        self.held = []

    def tearDown(self):
        for s in self.held:
            s.close()
        ports.FILE = self.saved[0]
        ports.USUAL.clear(); ports.USUAL.update(self.saved[1])
        self.dir.cleanup()

    def hold(self, name, number):
        s = socket.socket(socket.AF_INET, ports.KIND[name])
        s.bind(("127.0.0.1", number))
        if ports.KIND[name] == socket.SOCK_STREAM:
            s.listen(1)
        self.held.append(s)

    def test_no_file_means_the_usual_ports(self):
        self.assertEqual(ports.port("debug"), ports.USUAL["debug"])
        self.assertEqual(ports.port("hook"), ports.USUAL["hook"])

    def test_free_ports_are_taken_as_they_are(self):
        chosen, notes = ports.pick()
        self.assertEqual(chosen, ports.USUAL)
        self.assertEqual(notes, [])
        self.assertEqual(json.loads(ports.FILE.read_text()), ports.USUAL)

    def test_a_held_debug_port_moves_only_that_one(self):
        usual = ports.USUAL["debug"]
        self.hold("debug", usual)
        chosen, notes = ports.pick()
        self.assertEqual(chosen, {"debug": usual + 1, "hook": ports.USUAL["hook"]})
        self.assertEqual(len(notes), 1)
        self.assertIn(f"debug port {usual} is held by", notes[0])
        self.assertIn(f"pid {os.getpid()}", notes[0])            # lsof names this test as the holder
        self.assertTrue(notes[0].endswith(f"using {usual + 1}"))
        self.assertEqual(ports.port("debug"), usual + 1)         # what every client then connects to

    def test_held_ports_in_a_row_are_skipped(self):
        usual = ports.USUAL["hook"]
        self.hold("hook", usual); self.hold("hook", usual + 1)
        chosen, notes = ports.pick()
        self.assertEqual(chosen["hook"], usual + 2)
        self.assertEqual(ports.port("hook"), usual + 2)

    def test_the_next_boot_goes_back_once_the_port_is_free(self):
        usual = ports.USUAL["debug"]
        self.hold("debug", usual)
        self.assertEqual(ports.pick()[0]["debug"], usual + 1)
        self.held.pop().close()
        self.assertEqual(ports.pick(), (ports.USUAL, []))
        self.assertEqual(ports.port("debug"), usual)

    def test_nothing_free_in_the_span_stops_the_boot(self):
        usual, span = ports.USUAL["hook"], ports.SPAN
        ports.SPAN = 2
        try:
            self.hold("hook", usual); self.hold("hook", usual + 1)
            with self.assertRaises(SystemExit) as stop:
                ports.pick()
            self.assertIn(f"no free hook port from {usual} to {usual + 1}", str(stop.exception))
        finally:
            ports.SPAN = span

    def test_a_broken_file_reads_as_the_usual_ports(self):
        ports.FILE.parent.mkdir(parents=True)
        ports.FILE.write_text("{not json")
        self.assertEqual(ports.port("debug"), ports.USUAL["debug"])


if __name__ == "__main__":
    unittest.main()
