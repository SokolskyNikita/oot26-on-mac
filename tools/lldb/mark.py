"""mark.py [--interrupt] TEXT [commands...]: send a mark (+ commands) to jsdbg and print the snapshot it logs.

Default: jsdbg.cmd, taken at the next breakpoint stop (needs something firing: a slash or a fall in progress).
--interrupt: jsdbg.int, forces an lldb interrupt (works when idle; interrupts have hung the guest before).
"""
import json, os, sys, time
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
import paths  # noqa: E402
INT = "--interrupt" in sys.argv
if INT:
    sys.argv.remove("--interrupt")
CMD, LOG = D + ("/jsdbg.int" if INT else "/jsdbg.cmd"), str(paths.log_path())
n0 = sum(1 for _ in open(LOG))
while os.path.exists(CMD):
    time.sleep(0.02)
open(CMD + ".tmp", "w").write("\n".join([f"mark {sys.argv[1]}"] + sys.argv[2:]) + "\n")
os.rename(CMD + ".tmp", CMD)
end = time.time() + 15
while time.time() < end:
    lines = open(LOG).read().splitlines()[n0:]
    rows = [json.loads(l) for l in lines]
    snaps = [d for d in rows if d.get("event") == "snapshot"]
    if snaps:
        for d in rows:
            if d.get("event") == "cmd":
                print("CMD", d["cmd"], "->", d["out"].strip()[-1500:], d["err"].strip())
        d = snaps[-1]
        a = d.get("act") or {}
        print(f"y={d.get('y')} vy={d.get('vy')} x={d.get('x')} z={d.get('z')} cap={d.get('cap')} gnd={d.get('ground')} lock={d.get('lock')} "
              f"main={a.get('main')} weapon={a.get('weapon')} prev={a.get('prev')} kind={d.get('weapon_kind')} cd={d.get('cooldowns')} "
              f"buf={d.get('atk_buf')} btn={d.get('buttons')} held={d.get('held')} node_cd={d.get('node_cd')}")
        break
    time.sleep(0.05)
else:
    print("no snapshot (nothing firing? use --interrupt)")
