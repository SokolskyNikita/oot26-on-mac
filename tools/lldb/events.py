"""events.py [MARKTEXT | --since SECONDS] [--no-frames]: print logged events, one compact line each.

MARKTEXT: events after the last MARK containing it.  --since N: events of the last N seconds (wall clock).
"""
import json, os, sys, time
D = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
noframes = "--no-frames" in args
if noframes:
    args.remove("--no-frames")
sys.path.insert(0, D)
import paths  # noqa: E402
rows = [json.loads(l) for l in open(paths.log_path())]
if args and args[0] == "--since":
    cut = time.time() - float(args[1])
    rows = [d for d in rows if d.get("w", 0) >= cut]
elif args:
    idx = [i for i, d in enumerate(rows) if d.get("event") == "MARK" and args[0] in d["text"]]
    rows = rows[idx[-1]:] if idx else []
f = lambda v: "None" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))
last_w, n = None, 0
for d in rows:
    e = d.get("event")
    if e == "MARK":
        print("==", d["text"], d.get("hits")); continue
    if e in ("bp", "cmd", "attached", "bp_deleted"):
        continue
    if e in ("FAULT", "FAULT_THREAD", "HELD", "exited", "detached"):
        print("!!", json.dumps(d)[:1500]); continue
    isframe = e in ("ja_frame", "fall_frame")
    w = d.get("w")
    gap = f"+{w - last_w:.2f}" if (w and last_w and w - last_w > 0.2) else ""
    if isframe or e != "snapshot":
        last_w = w
    if isframe:
        n += 1
        if noframes:
            continue
    a = d.get("act") or {}
    md = d.get("move_dir") or [None] * 3
    extra = {k: d[k] for k in ("height", "g_ctx", "dt", "lr") if k in d}
    print(f"{d.get('t', '')!s:>8} {gap:6} {('#%d' % n) if isframe else '':5} {e:10} y={f(d.get('y'))} vy={f(d.get('vy'))} vxz=({f(d.get('vx'))},{f(d.get('vz'))}) "
          f"gnd={d.get('ground')} lock={d.get('lock')} main={a.get('main')} wpn={a.get('weapon')} kind={d.get('weapon_kind')} "
          f"buf={d.get('atk_buf')} btn={d.get('buttons')} held={d.get('held')} ncd={(d.get('node_cd') or [None])[0]} n30={d.get('node_30')} "
          f"dir=({f(md[0])},{f(md[1])},{f(md[2])}) spd={f(d.get('req_speed'))} hf={d.get('hand_flags')} cap={d.get('cap')} cdn={d.get('cooldowns')} {extra if extra else ''}")
