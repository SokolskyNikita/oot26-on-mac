"""Driver: Lichii's debug server. The fallback, and the only one for a data root without sloperinaGZ.

Both drivers take the same steps, the debug server's own form:

    seq([{"buttons": ["A"], "frames": 4}, {"left_stick": [0, 1], "frames": 30}, {"frames": 8}])

Buttons are named as the debug server names them (A, B, X, Y, L, R, ZL, ZR, Plus, Minus, Up, Down, Left, Right,
StickL, StickR); sticks are -1..1, y up. A step with neither is a wait. seq() returns when the last step is over.
keep=True leaves the last step's buttons and sticks on until the next seq() or release(), where the driver can
(for a walk made of several calls: Link does not stop between them).

Here the steps go to `input_sequence`, which adds them to player 1's state by presented frame: they reach the
game as a controller's would, so they also work sloperinaGZ's own button binds (hotkey()).
"""
import debug_server as dbg

NAME = "dbg"


def seq(steps, timeout_s=120, keep=False):
    # the debug server lets go at the end of a call; the next call follows within about a frame
    return dbg.call("input_sequence", steps=steps, timeout=timeout_s + 30, timeout_s=timeout_s)


def release():
    pass


hotkey = seq          # presses meant for sloperinaGZ's binds (R + D-pad up, ...): they must come from the pad
