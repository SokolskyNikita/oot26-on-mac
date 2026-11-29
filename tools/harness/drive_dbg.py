"""Driver: Lichii's debug server. The fallback, and the only one for a data root without sloperinaGZ.

Both drivers take the same steps, the debug server's own form:

    seq([{"buttons": ["A"], "frames": 4}, {"left_stick": [0, 1], "frames": 30}, {"frames": 8}])

Buttons are named as the debug server names them (A, B, X, Y, L, R, ZL, ZR, Plus, Minus, Up, Down, Left, Right,
StickL, StickR); sticks are -1..1, y up. A step with neither is a wait. seq() returns when the last step is over.

Here the steps go to `input_sequence`, which adds them to player 1's state by presented frame: they reach the
game as a controller's would, so they also work sloperinaGZ's own button binds (hotkey()).
"""
import dbg

NAME = "dbg"


def seq(steps, timeout_s=120):
    return dbg.call("input_sequence", steps=steps, timeout=timeout_s + 30, timeout_s=timeout_s)


hotkey = seq          # presses meant for sloperinaGZ's binds (R + D-pad up, ...): they must come from the pad
