"""Link's state from memory through the debug server: position (+0x31C), the rotation matrix copy (+0x328, 9 f32),
the game's frame counter (main+0x4E84BA0). Shared by both methods."""
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "harness"))
import debug_server as dbg
def f32(a, n): return [float(v) for v in dbg.call("read_memory", address=hex(a), size=4 * n, **{"as": "f32"})["f32"]]
def frame(main):
    v = dbg.call("read_memory", address=hex(main + 0x4E84BA0), size=4, **{"as": "u32"})["u32"][0]
    return int(v, 16) if isinstance(v, str) else int(v)
def state(main, actor):
    p = f32(actor + 0x31C, 3); m = f32(actor + 0x328, 9)
    return {"frame": frame(main), "pos": p, "rot": m,
            "yaw_a": math.degrees(math.atan2(m[2], m[8])), "yaw_b": math.degrees(math.atan2(m[6], m[8]))}
