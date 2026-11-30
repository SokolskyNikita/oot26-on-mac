"""Find Link's animation playback time in memory, on a held game (harness.py hold).

Reads Link's animation component ([[actor+0x270]+0x40], Kabosune's ragdoll-and-animation.md) and every object it
points to, two levels deep, on consecutive game frames (the game held, `step 1` between reads): standing, then
running. Prints the f32 fields that move by the same nonzero amount every standing frame (an animation clock:
+1.0 or +1/60 per frame), and what they do once Link runs. Output also in local/animprobe.json.

    python3 animprobe.py
"""
import json, struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools" / "harness"))
import session, debug_server as dbg   # noqa: E402

SPAN = 0x400


def raw(a, n):
    try:
        return bytes.fromhex(dbg.call("read_memory", address=hex(a), size=n)["hex"])
    except Exception:
        return None


def heap_ptr(v):
    return 0x2000000000 <= v < 0x2200000000 and v % 8 == 0


def objects(root):
    """root and the heap objects it points to, two levels deep: {name: address}."""
    found = {"anim": root}
    level = [("anim", root)]
    for _ in range(2):
        nxt = []
        for name, a in level:
            b = raw(a, SPAN)
            if not b:
                continue
            for o in range(0, SPAN, 8):
                v = struct.unpack_from("<Q", b, o)[0]
                if heap_ptr(v) and v not in found.values() and len(found) < 300:
                    found[f"{name}+{o:#x}"] = v; nxt.append((f"{name}+{o:#x}", v))
        level = nxt
    return found


s = session.attach()
comp = dbg.u64(s.actor + 0x270); anim = dbg.u64(comp + 0x40)
print("actor", hex(s.actor), "components", hex(comp), "anim", hex(anim))
s.do("pause")
objs = objects(anim)
print(len(objs), "objects")
snaps = []
plan = ["stand"] * 6 + ["run"] * 6
for i, what in enumerate(plan):
    if what == "run" and plan[i - 1] == "stand":
        s.do("input - ls 0 32767 for 0")             # full forward stick until `input off`
    s.do("step 1")
    snaps.append({n: raw(a, SPAN) for n, a in objs.items()})
s.do("input off", "run")
out = []
for n in objs:
    if any(sn[n] is None for sn in snaps):
        continue
    for o in range(0, SPAN, 4):
        v = [struct.unpack_from("<f", sn[n], o)[0] for sn in snaps]
        d = [round(v[k + 1] - v[k], 6) for k in range(len(v) - 1)]
        stand = d[:5]
        if all(x == x for x in v) and len(set(stand)) == 1 and stand[0] != 0 and abs(stand[0]) < 100:
            out.append({"obj": n, "addr": hex(objs[n] + o), "off": hex(o), "stand_step": stand[0],
                        "values": [round(x, 5) for x in v], "run_steps": d[5:]})
for r in out:
    print(f"{r['obj']:>28} {r['off']:>6} step {r['stand_step']:+.6f}  values {r['values'][:3]}..  run steps {r['run_steps']}")
(HERE / "local" / "animprobe.json").write_text(json.dumps({"anim": hex(anim), "objects": {k: hex(v) for k, v in objs.items()}, "hits": out}, indent=1))
