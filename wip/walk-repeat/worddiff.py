"""Boots traced with `words` (method_c.py): python3 worddiff.py FILE.jsonl [LABEL_PREFIX]
For each boot: the frame counter when the game paused on the first frame of control (held_at), the walk's start,
and Link's animation fields on the walk's first traced frame: m3 the clip frame, m4 frames in the animation state,
m5 the clip's phase, m6 the animation clock. Then the first walk frame on which any boot's exact position (m0-m2,
f32 bits) differs from another's, and the fields there."""
import json, re, struct, sys, itertools

NAMES = {"m0": "x", "m1": "y", "m2": "z", "m3": "clip_frame", "m4": "state_frames", "m5": "phase", "m6": "anim_clock"}


def f(h):
    return struct.unpack("<f", bytes.fromhex(h)[::-1])[0] if h not in (None, "-") else None


B = []
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("error") or "words" not in r.get("mode", []):
        continue
    if len(sys.argv) > 2 and not (r.get("label") or "").startswith(sys.argv[2]):
        continue
    rows = [dict(re.findall(r"(\w+)=(\S+)", t)) for t in r["script"] if re.match(r"\d+ t ", t)]
    B.append((r["label"], r, rows))
print(f"{len(B)} boots")
for lab, r, rows in B:
    w = {NAMES[k]: f(rows[0].get(k)) for k in NAMES}
    print(f"{lab}: control at counter {r.get('held_at')}, walk start {r['mem_start']['frame']}; first traced frame: "
          + " ".join(f"{k}={v:.4f}" for k, v in w.items() if k not in "xyz"))
n = min(len(rows) for _, _, rows in B)
for i in range(n):
    pos = [tuple(rows[i].get(k) for k in ("m0", "m1", "m2")) for _, _, rows in B]
    if len(set(pos)) > 1:
        print(f"first exact position difference at walk frame {i}")
        for (lab, _, rows) in B:
            print("  " + lab + ": " + " ".join(f"{NAMES[k]}={f(rows[i].get(k)):.6f}" for k in NAMES)
                  + f" hs={rows[i].get('hs')} vy={rows[i].get('vy')} act={rows[i].get('act')}")
        break
else:
    print("exact positions identical on every traced frame")
for (a, _, ra), (b, _, rb) in itertools.combinations(B, 2):
    d = next((i for i in range(n) if any(ra[i].get(k) != rb[i].get(k) for k in ("m0", "m1", "m2"))), None)
    print(f"  {a} vs {b}: first position difference at walk frame {d}")
