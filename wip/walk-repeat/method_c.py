"""Method C: method B with the start controlled. One held boot, options in MODE (comma-separated):

  loaded  the game is already paused on the first frame Link can move after the save loads (the spec's
          boot_script: wait until map, wait until control, pause); everything counts from there
  align   hold the game, read the frame counter, and run it to one fixed counter value (ALIGN_TO) first
  trace   sloperinaGZ's per-frame trace of Link through the walk and the wait (in the script's answers)
  words   with trace: Link's position as exact f32 bits (m0-m2) and his animation fields (m3 the clip frame,
          m4 frames in the animation state, m5 the clip's phase, m6 the animation clock) on every traced frame
          (needs a plugin with traceaddr: local/plugin-poke2)
  dump28  hold the stick DUMP_AT (28) frames, pause, dump Link's object graph (graphdump.py) and Havok's body tables
          (hkbodies.py) to local/dump28/, then 11 more frames with the trace on; no full walk
  poke    at the walk's start, write one fixed state into the game's global random generator (needs a plugin with
          `poke`)

then: wait 1000, pause (Link and the generator read from memory), [poke], run, full forward stick for WALK, wait
WALK + 200, pause, status. Everything after the first pause is on game frames inside sloperinaGZ scripts.

    ../../tools/harness/harness.py each --spec spec_c6.json --plugin local/plugin-poke2 -- \\
        python3 method_c.py 500 loaded,poke,trace,words

WALK first, then the modes: boot k runs mode k (counting round, so 6 boots of two modes interleave them).

Results: local/c.jsonl, one line per boot."""
import gzip, json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "local" / "c.jsonl"
sys.path.insert(0, str(HERE.parents[1] / "tools" / "harness"))
import plugin_checks as checks, session, debug_server as dbg   # noqa: E402
from linkstate import state, frame                               # noqa: E402

ALIGN_TO = int(os.environ.get("ALIGN_TO", "4000"))
DUMP_AT = int(os.environ.get("DUMP_AT", "28"))      # dump28: walk frames before the dump
RNG_PTR = 0x4E7F788                     # main + this: pointer to the global sead::Random (four u32)
RNG_FIXED = (0x12345678, 0x9ABCDEF0, 0x0FEDCBA9, 0x87654321)
walk = int(sys.argv[1]); modes = sys.argv[2:]
mode = set(modes[(int(os.environ.get("OOT26_BOOT", "1")) - 1) % len(modes)].split(",")) - {"", "none"}


def u32s(a, n):
    return [(int(v, 16) if isinstance(v, str) else int(v))
            for v in dbg.call("read_memory", address=hex(a), size=4 * n, **{"as": "u32"})["u32"]]


def dump28(rec, walk_lines):
    """Stop one frame before the split, dump Link's object graph and the body tables, run 11 frames more."""
    import graphdump, hkbodies
    lines = [l for l in walk_lines if l.startswith(("poke", "traceaddr"))]
    texts = checks.ok(*lines, "run", "trace 40", "input - ls 0 32767 for 0", f"wait {DUMP_AT}", "pause", timeout=300)
    rec["dump"] = graphdump.dump(s.actor, HERE / "local" / "dump28" / f"{rec['label']}.json.gz")
    tables = [hkbodies.world_bodies(w) for w in hkbodies.worlds(s.main)]
    with gzip.open(HERE / "local" / "dump28" / f"{rec['label']}.bodies.json.gz", "wt") as f:
        json.dump(tables, f)
    rec["bodies"] = [{"world": t["world"], "pages": t["pages"]} for t in tables]
    texts += checks.ok("run", "wait 11", "pause", "input off", "status", timeout=300)
    rec["script"] = texts; rec["status"] = checks.statuses(texts)
    rec["mem_end"] = state(s.main, s.actor)
    checks.ok("run")


s = checks.S = session.attach()
rng = dbg.u64(s.main + RNG_PTR)
rec = {"boot": int(os.environ.get("OOT26_BOOT", "1")), "label": os.environ.get("OOT26_LABEL"), "mode": sorted(mode),
       "walk": walk, "run": str(s.run), "hold": s.info, "rng_obj": hex(rng)}
try:
    pre = []
    if "loaded" in mode:                                 # the spec's boot_script paused it on the first frame of control
        rec["held_at"] = frame(s.main); pre += ["run"]
    if "align" in mode:
        checks.ok("pause", timeout=60)
        f0 = frame(s.main); rec["held_at"] = f0
        if f0 >= ALIGN_TO - 10:
            raise RuntimeError(f"counter {f0} is past ALIGN_TO {ALIGN_TO}")
        pre += ["run", f"wait {ALIGN_TO - f0}"]
    checks.ok(*pre, "wait 1000", "pause", "status", timeout=1500)
    rec["mem_start"] = state(s.main, s.actor); rec["rng_start"] = [hex(v) for v in u32s(rng, 4)]
    walk_lines = ["run", f"input - ls 0 32767 for {walk}", f"wait {walk}", "wait 200", "pause", "status"]
    if "trace" in mode:                                  # one line per frame of the walk and the wait after it
        walk_lines.insert(1, f"trace {walk + 205}")
    if "words" in mode:                                  # exact words on each trace line (a plugin with traceaddr)
        c = s.actor + 0x270
        walk_lines.insert(0, "traceaddr " + " ".join([hex(s.actor + o) for o in (0x31C, 0x320, 0x324)] +
                                                     [f"{c:x}>40>70>198>{o:x}" for o in (0x118, 0x10C, 0x1F4)] +
                                                     [f"{c:x}>40>70>1e0>200"]))
    if "poke" in mode:
        walk_lines.insert(0, "poke %x %s" % (rng, " ".join("%x" % v for v in RNG_FIXED)))
    if "dump28" in mode:
        dump28(rec, walk_lines)
    else:
        texts = checks.ok(*walk_lines, timeout=900)
        rec["script"] = texts; rec["status"] = checks.statuses(texts)
        rec["mem_end"] = state(s.main, s.actor); rec["rng_end"] = [hex(v) for v in u32s(rng, 4)]
        time.sleep(1); rec["mem_end_1s"] = state(s.main, s.actor)
        checks.ok("run")
except Exception as e:
    rec["error"] = repr(e)
with OUT.open("a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps({k: rec.get(k) for k in ("boot", "mode", "held_at", "mem_start", "rng_start", "mem_end", "error")}),
      flush=True)
