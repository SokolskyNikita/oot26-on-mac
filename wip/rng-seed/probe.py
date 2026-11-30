"""On one held boot, sample the game's global sead::Random state six times, half a second apart.
The generator: xorshift128, four u32 at *(main+0x4E7F788) (inlined getU32 in QueryMathRandomF32, main+0x2A58760).
Frame counter: main+0x4E84BA0. One line per boot in local/samples.jsonl.

    ../../tools/harness/harness.py each --root gold --spec spec.json -- python3 probe.py
"""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "harness"))
import debug_server as dbg, session
HERE = Path(__file__).resolve().parent
OUT = HERE / "local" / "samples.jsonl"
def u32s(a, n): return [(int(v, 16) if isinstance(v, str) else int(v)) for v in dbg.call("read_memory", address=hex(a), size=4*n, **{"as": "u32"})["u32"]]
s = session.attach(); main = s.main
rec = {"run": str(s.run), "label": s.info.get("label"), "main": s.info["main"], "samples": []}
ptr = dbg.u64(main + 0x4E7F788); rec["rng_obj"] = hex(ptr)
for k in range(6):
    fc = u32s(main + 0x4E84BA0, 2); st = u32s(ptr, 4)
    rec["samples"].append({"t": time.time(), "frame": fc, "state": [hex(x) for x in st]})
    time.sleep(0.5)
OUT.parent.mkdir(exist_ok=True)
with OUT.open("a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps(rec), flush=True)
