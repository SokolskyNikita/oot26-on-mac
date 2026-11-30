"""show.py SECONDS: compact per-stop dump of the last N seconds (for the Y/ZR tests)."""
import json, sys, time
cut = time.time() - float(sys.argv[1])
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import paths  # noqa: E402
for l in open(paths.log_path()):
    d = json.loads(l)
    if d.get("w", 0) < cut or d.get("event") in ("snapshot", "MARK", "bp", "cmd", "patched"):
        continue
    a = d.get("act") or {}
    print("%-10s y=%.3f vy=%.3f gnd=%s main=%s wpn=%s kind=%s buf=%s btn=%s held=%s ncd=%s hf=%s cdn=%s %s" % (
        d["event"], d.get("y") or 0, d.get("vy") or 0, d.get("ground"), a.get("main"), a.get("weapon"), d.get("weapon_kind"),
        d.get("atk_buf"), d.get("buttons"), d.get("held"), (d.get("node_cd") or [None])[0], d.get("hand_flags"),
        d.get("cooldowns"), ("h=%s" % d["height"]) if "height" in d else ""))
