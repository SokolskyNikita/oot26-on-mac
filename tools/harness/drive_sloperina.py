"""Driver: sloperinaGZ's remote control. The default where the data root has the plugin.

The same steps as drive_debug_server.py's seq(), sent as one remote-control script ("input A for 4", "wait 4", ...): the
plugin applies them on the game's own frame counter, so a step lasts exactly its frames of game time however long
a frame takes to present. Script input goes to the game on top of the controller; it does not work the plugin's
own button binds, so hotkey() still presses through the debug server.

    d = drive_sloperina.Driver(sd, remote)     # the data root's SD card folder; sloperina's remote.py module
    d.seq([{"buttons": ["A"], "frames": 4}, {"frames": 8}])
"""
import re

import drive_debug_server

NAME = "sloperina"
BUTTONS = {"A": "A", "B": "B", "X": "X", "Y": "Y", "L": "L", "R": "R", "ZL": "ZL", "ZR": "ZR", "Plus": "plus",
           "Minus": "minus", "Up": "d-up", "Down": "d-down", "Left": "d-left", "Right": "d-right", "StickL": "L3",
           "StickR": "R3"}
STICK_MAX = 32767


def lines(steps, keep=False):
    """The script of a list of steps. keep: the last step's input stays on after its frames ("for 0": until the
    next input line), so a walk sent as several scripts has no pause between them."""
    out = []
    for i, st in enumerate(steps):
        n = int(st["frames"])
        words = ["+".join(BUTTONS[b] for b in st.get("buttons", [])) or "-"]
        for key, name in (("left_stick", "ls"), ("right_stick", "rs")):
            if key in st:
                x, y = (max(-STICK_MAX, min(STICK_MAX, round(float(v) * STICK_MAX))) for v in st[key])
                words.append(f"{name} {x} {y}")
        if len(words) > 1 or words[0] != "-":
            out.append(f"input {' '.join(words)} for {0 if keep and i == len(steps) - 1 else n}")
        out.append(f"wait {n}")
    return out


class Driver:
    NAME = NAME

    def __init__(self, sd, remote):
        self.sd, self.remote = sd, remote

    def seq(self, steps, timeout_s=120, keep=False):
        script = lines(steps, keep)
        results, ended = self.remote.send(self.sd, script, timeout_s, show=lambda s: None)
        texts = [t for _, t in results]
        bad = [t for t in texts if re.match(r"\d+ err ", t)]
        if not ended or bad:
            raise RuntimeError(f"sloperina script {'did not end' if not ended else 'failed'}: {bad or script[:3]}")
        return {"mode": "sloperina", "lines": len(script)}

    def release(self):
        self.remote.send(self.sd, ["input off"], 20, show=lambda s: None)

    hotkey = staticmethod(drive_debug_server.seq)
