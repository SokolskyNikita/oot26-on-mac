"""Link, from memory through the debug server: his object, his position, and walking him along a route."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import debug_server as dbg  # noqa: E402
import games  # noqa: E402
from debug_server import call  # noqa: E402


def find_link():
    """Link's physics actor, through the player vtable (Kabosune's docs/structures.md,
    https://github.com/Kabosune/oot-remake-modding); the vtable's place is the booted build's (games.py)."""
    pat = struct.pack("<Q", dbg.MAIN + games.build["player_vtable"]).hex(); start = None
    while True:
        p = dict(pattern=pat, regions="all", max_hits=256, budget_ms=10000)
        if start:
            p["start"] = start
        r = call("search_memory", **p)
        for h in r["hits"]:
            a = int(h, 16)
            try:
                res = int(call("read_memory", address=hex(a + 0x10), size=8, **{"as": "u64"})["u64"][0], 16)
                name = bytes.fromhex(call("read_memory", address=hex(res + 0x58), size=8)["hex"]).split(b"\0")[0]
                if name == b"Player":
                    return int(call("read_memory", address=hex(a + 0x1d68), size=8, **{"as": "u64"})["u64"][0], 16)
            except Exception:
                pass
        if r.get("complete", True):
            return None
        start = r["next"]


def pos(actor):
    return [round(float(v), 3) for v in call("read_memory", address=hex(actor + 0x31c), size=12, **{"as": "f32"})["f32"]]


def steer_route(drive, actor, points, radius=1.5, leg_frames=900, chunk=10):
    """Run Link to each [x, z] of points in turn. The left stick is relative to the camera, whose direction is not
    read; it turns slowly while he runs. So the stick angle is corrected, not recomputed: after every chunk of
    frames the direction he actually moved is compared with the bearing of the target, and the stick angle is
    turned by the difference. Which way a stick turn moves his heading is measured at the start (forward, then
    forward-right). A leg ends within radius metres of its point, after leg_frames, or when he stays blocked (then
    the stick is swung aside, the other side each time). Returns the path and, per leg, whether he arrived, the
    frames it took and the distance left."""
    import math
    wrap = lambda a: (a + math.pi) % (2 * math.pi) - math.pi
    def push(phi, frames):
        drive.seq([{"left_stick": [round(math.sin(phi), 3), round(math.cos(phi), 3)], "frames": frames}],
             timeout_s=120, keep=True)
    def moved(a, b):
        return math.atan2(b[0] - a[0], b[2] - a[2]), math.hypot(b[0] - a[0], b[2] - a[2])
    drive.seq([{"buttons": ["StickR"], "frames": 4}, {"frames": 6}], timeout_s=60)   # camera behind him
    p0 = pos(actor); push(0.0, 12); p1 = pos(actor); push(0.6, 12); p2 = pos(actor)
    h0, d0 = moved(p0, p1); h1, d1 = moved(p1, p2)
    sign = (1 if wrap(h1 - h0) > 0 else -1) if d0 > 0.15 and d1 > 0.15 else 1
    phi, heading = (0.6, h1) if d1 > 0.15 else (0.0, h0)
    path = [[round(v, 2) for v in p] for p in (p0, p1, p2)]; legs = []; frames = 34
    for tx, tz in points:
        used = stalls = blocked = 0; side = 1; arrived = False; here = pos(actor)
        while used < leg_frames:
            left = math.hypot(tx - here[0], tz - here[2])
            if left < radius:
                arrived = True; break
            phi = wrap(phi + sign * 0.8 * wrap(math.atan2(tx - here[0], tz - here[2]) - heading))
            push(phi, chunk); used += chunk
            new = pos(actor); h, d = moved(here, new); here = new; path.append([round(v, 2) for v in new])
            if d > 0.12:
                heading = h; stalls = 0
            else:
                stalls += 1
            if stalls >= 3:                 # blocked: swing the stick aside for a moment
                push(phi + side * 1.2, 20); used += 20; side = -side; stalls = 0; blocked += 1
                new = pos(actor); h, d = moved(here, new); here = new; path.append([round(v, 2) for v in new])
                if d > 0.12:
                    heading = h; phi = wrap(phi - side * 1.2)
                if blocked >= 6:
                    break
        frames += used
        legs.append({"to": [tx, tz], "arrived": arrived, "frames": used, "blocked": blocked,
                     "left_m": round(math.hypot(tx - here[0], tz - here[2]), 2), "end": [round(v, 2) for v in here]})
    drive.release()
    return {"mode": "waypoints", "stick_sign": sign, "frames": frames, "legs": legs, "path": path}
