"""Method B, sloperinaGZ remote control: one script per boot, timed on the game's frame counter: status, wait 1000,
input full forward stick for WALK, wait WALK + 200, pause, status; Link read from memory while the script holds
the game. One boot each, the walk lengths in order:

    ../../tools/harness/harness.py each --root gold --boots 6 --title "Repeatability, sloperina script" -- \\
        python3 method_b.py 500 750 500 750 500 750

Results: local/b.jsonl."""
import json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE / "local" / "b.jsonl"
sys.path.insert(0, str(HERE.parents[1] / "tools" / "harness"))
import plugin_checks as checks, session                 # noqa: E402  (checks: its helpers ok and statuses)
from linkstate import state            # noqa: E402
boot = int(os.environ.get("OOT26_BOOT", "1")); walk = int(sys.argv[boot])
s = checks.S = session.attach()
rec = {"boot": boot, "walk": walk, "run": str(s.run), "hold": s.info, "mem_start": state(s.main, s.actor)}
try:
    texts = checks.ok("status", "wait 1000", "status", f"input - ls 0 32767 for {walk}", f"wait {walk}", "wait 200",
                      "pause", "status", timeout=180)
    rec["script"] = texts; rec["status"] = checks.statuses(texts)
    rec["mem_end"] = state(s.main, s.actor)          # the game is held by the script's pause
    time.sleep(1); rec["mem_end_1s"] = state(s.main, s.actor)
    checks.ok("run")
except Exception as e:
    rec["error"] = repr(e)
with OUT.open("a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps({k: rec.get(k) for k in ("boot", "walk", "status", "mem_end", "error")}), flush=True)
