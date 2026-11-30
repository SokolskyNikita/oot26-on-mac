"""Where traced boots part: python3 tracediff.py FILE.jsonl [LABEL_PREFIX...]
For each group of boots (label without its -N), the per-frame trace of the walk (sloperinaGZ's `trace`, mm
resolution): the first frame at which any field differs between boots, and the spread of x/z every 50 frames."""
import collections, json, math, re, sys

groups = collections.defaultdict(list)
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("error") or "trace" not in r.get("mode", []):
        continue
    lab = (r.get("label") or "-").rsplit("-", 1)[0]
    if len(sys.argv) > 2 and lab not in sys.argv[2:]:
        continue
    rows = [dict(re.findall(r"(\w+)=(\S+)", t)) for t in r["script"] if re.match(r"\d+ t ", t)]
    groups[lab].append((r["boot"], rows))
for lab, boots in groups.items():
    n = min(len(rows) for _, rows in boots)
    print(f"{lab}: {len(boots)} boots, {n} traced frames (boots {[b for b, _ in boots]})")
    first = None
    for i in range(n):
        vals = [rows[i] for _, rows in boots]
        diff = [k for k in vals[0] if len({v.get(k) for v in vals}) > 1]
        if diff and first is None:
            first = i
            print(f"  first difference at walk frame {i}: {diff}")
            for b, rows in boots:
                print(f"    boot {b}: " + " ".join(f"{k}={rows[i].get(k)}" for k in ["x", "y", "z", "hs", "vy", "act", "ground"]))
        if i % 50 == 0 or i == n - 1:
            xs = [(float(v["x"]), float(v["z"])) for v in vals]
            sp = max(math.dist(a, b) for a in xs for b in xs) * 1000
            acts = sorted({v.get("act") for v in vals})
            print(f"  frame {i:4d}: x/z spread {sp:8.1f} mm, act {acts}, x {xs[0][0]:.3f} z {xs[0][1]:.3f}")
    if first is None:
        print("  identical at mm resolution throughout")
