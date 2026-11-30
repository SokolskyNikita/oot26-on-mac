#!/usr/bin/env python3
"""Offline tests of the held-game commands' spec building (harness.py each --spec) and of the play root's plugin.

    python3 -m unittest discover -s tools/harness/tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS))
import harness  # noqa: E402
import roots  # noqa: E402

TOOL = "share/lichii/" + roots.TOOL_DIR


def root_with_plugin(base, name, build=b"installed"):
    home = Path(base) / name
    (home / TOOL).mkdir(parents=True)
    (home / TOOL / "subsdk9").write_bytes(build)
    (home / "share/lichii/sdmc/sloperinaGZ").mkdir(parents=True)
    return home


class EachSpec(unittest.TestCase):
    def test_entry_with_its_own_root_is_booted_as_that_root(self):
        with tempfile.TemporaryDirectory() as d:
            play, own, bare = root_with_plugin(d, "play"), root_with_plugin(d, "own"), Path(d) / "bare"
            bare.mkdir()
            build = Path(d) / "build"; build.mkdir()
            (build / "subsdk9").write_bytes(b"test build")
            common = {"home": str(play.resolve()), "app": "/apps/play/lichii.app", "tool": {"remote_control": 1},
                      "plugin": str(build)}
            a, b, c, e = harness.entry_specs(common, [
                {"label": "a"}, {"label": "b", "home": str(own)}, {"label": "c", "home": str(own), "app": "/x.app"},
                {"label": "e", "home": str(bare), "tool": {"remote_control": 0}}], None)
            self.assertEqual((a["home"], a["app"]), (common["home"], common["app"]))
            self.assertEqual(b["home"], str(own.resolve()))
            self.assertNotIn("app", b)                          # the pinned app, not the play root's test app
            self.assertEqual(b["tool"], {"remote_control": 1})  # that root has the plugin
            self.assertEqual(c["app"], "/x.app")
            self.assertEqual(e["tool"], {"remote_control": 0})  # the entry's own word stands
            self.assertTrue(all(s["profile"] == "load" and s["hold"] and s["after_hold"] == "stop" for s in (a, b, c, e)))
            self.assertEqual((own / TOOL / "subsdk9").read_bytes(), b"installed")    # no --plugin: untouched
            harness.entry_specs(common, [{"label": "b", "home": str(own)}], build)
            self.assertEqual((own / TOOL / "subsdk9").read_bytes(), b"test build")   # --plugin goes where it boots
            self.assertEqual((play / TOOL / "subsdk9").read_bytes(), b"installed")

    def test_a_root_without_the_plugin_gets_no_remote_control(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "bare").mkdir()
            s, = harness.entry_specs({"home": "/play", "tool": {"remote_control": 1}},
                                     [{"label": "x", "home": str(Path(d) / "bare")}], None)
            self.assertNotIn("tool", s)


class PlayPlugin(unittest.TestCase):
    def test_same_plugin_compares_the_build_and_its_patches(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a", Path(d) / "b"
            for x in (a, b):
                x.mkdir(); (x / "subsdk9").write_bytes(b"one"); (x / "p.ips").write_bytes(b"patch")
            self.assertTrue(roots.same_plugin(a, b))
            (b / "subsdk9").write_bytes(b"two")
            self.assertFalse(roots.same_plugin(a, b))
            (b / "subsdk9").write_bytes(b"one"); (b / "p.ips").unlink()
            self.assertFalse(roots.same_plugin(a, b))


if __name__ == "__main__":
    unittest.main()
