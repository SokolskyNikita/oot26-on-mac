"""games.py: the version table, reading the booted build from a log, and the config's update switch."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import games  # noqa: E402
import runplan  # noqa: E402

INI = """[Core]
use_multi_core=true


[DisabledAddOns]
size=1
1\\title_id\\default=false
1\\title_id=288309953924349952
1\\disabled\\1\\d\\default=false
1\\disabled\\1\\d=Max Resolution (built-in)
1\\disabled\\2\\d\\default=false
1\\disabled\\2\\d=FPS Unlock (built-in)
1\\disabled\\size=2


[Controls]
vibration_enabled=true
""".splitlines()


class Games(unittest.TestCase):
    def tearDown(self):
        games.use(games.DEFAULT)

    def test_table_and_spec_values_agree(self):
        self.assertEqual(set(games.GAMES), set(runplan.GAME_VERSIONS))
        self.assertEqual(games.TITLE_ID, 288309953924349952)
        for g in games.GAMES.values():
            self.assertEqual(set(g), {"build_id", "ui_mgr", "scene_mgr", "player_vtable", "loading"})

    def test_use(self):
        games.use("1.0.0")
        self.assertEqual((games.version, games.build["loading"]), ("1.0.0", 54))
        with self.assertRaises(ValueError):
            games.use("1.2.0")

    def test_of_log(self):
        new = "PatchNSO: Patching NSO for name=main, build_id=E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348\n"
        old = ("HasNSOPatch: Querying NSO patch existence for build_id=33FA6C2C23848282A77E8B88A0A93F4887C5592, name=main\n")
        other = "HasNSOPatch: Querying NSO patch existence for build_id=1643A838814F9C10C696F930ED681E7FA3FB9AF8, name=sdk\n"
        self.assertEqual(games.of_log(other + new), "1.1.1")
        self.assertEqual(games.of_log(other + old), "1.0.0")      # Lichii drops the id's trailing zero
        self.assertIsNone(games.of_log(other))

    def test_switching_the_update_off_and_on(self):
        self.assertEqual(games.of_config(INI), "1.1.1")
        off = games.set_game(INI, "1.0.0")
        self.assertEqual(games.of_config(off), "1.0.0")
        self.assertEqual(games.disabled_addons(off)[games.TITLE_ID],
                         ["Max Resolution (built-in)", "FPS Unlock (built-in)", "Update"])
        self.assertIn("1\\disabled\\size=3", off)
        self.assertEqual(off[:4], INI[:4]); self.assertEqual(off[-2:], INI[-2:])     # the other sections stay
        self.assertEqual(games.set_game(off, "1.0.0"), off)                         # once is enough
        self.assertEqual(games.set_game(off, "1.1.1"), INI)                         # and it goes back exactly
        self.assertEqual(games.set_game(INI, "1.1.1"), INI)

    def test_single_update_entries_go_for_1_1_1(self):
        one = games.set_game([l.replace("FPS Unlock (built-in)", "Update@131072") for l in INI], "1.1.1")
        self.assertEqual(games.disabled_addons(one)[games.TITLE_ID], ["Max Resolution (built-in)"])

    def test_a_config_without_the_title_or_the_section(self):
        bare = ["[Core]", "use_multi_core=true"]
        self.assertEqual(games.set_game(bare, "1.1.1"), bare)
        off = games.set_game(bare, "1.0.0")
        self.assertEqual(games.disabled_addons(off), {games.TITLE_ID: ["Update"]})
        other = [l.replace("288309953924349952", "5") for l in INI]
        both = games.set_game(other, "1.0.0")
        self.assertEqual(games.disabled_addons(both), {5: ["Max Resolution (built-in)", "FPS Unlock (built-in)"],
                                                       games.TITLE_ID: ["Update"]})
        self.assertIn("size=2", both)

    def test_spec_key(self):
        self.assertEqual(runplan.check({"label": "a", "game": "1.0.0"}), [])
        self.assertTrue(runplan.check({"label": "a", "game": "1.0"}))
        steps = [t for t, _ in runplan.plan({"label": "a", "game": "1.0.0", "profile": "boot"}, {})]
        self.assertTrue(any("game 1.0.0" in t for t in steps))


if __name__ == "__main__":
    unittest.main()
