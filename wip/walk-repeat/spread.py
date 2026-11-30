"""Spread of Link's end state between boots, per walk length (and mode): python3 spread.py FILE.jsonl"""
import json, math, sys, itertools, collections
g = collections.defaultdict(list)
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("error") or "mem_end" not in r: print("skip", r.get("boot"), r.get("error")); continue
    lab = (r.get("label") or "").rsplit("-", 1)[0] if r.get("label") and not r["label"].startswith("each") else ""
    g[(r["walk"], ",".join(r.get("mode", [])) + (" " + lab if lab else "") or "-")].append(r)
for k, rs in sorted(g.items()):
    print(f"walk {k[0]} mode {k[1]}: {len(rs)} boots")
    for r in rs:
        m = r["mem_end"]; st = r.get("mem_start", {})
        print(f"  boot {r['boot']} start {st.get('frame', r['status'][0]['frame'] if r.get('status') else '?')} "
              f"end {m['frame']} pos {m['pos'][0]:.6f} {m['pos'][1]:.6f} {m['pos'][2]:.6f} yaw {m['yaw_a']:.6f}"
              + (f" rng_start {r['rng_start'][0]}" if r.get('rng_start') else ""))
    d = [1000 * math.dist(a["mem_end"]["pos"], b["mem_end"]["pos"]) for a, b in itertools.combinations(rs, 2)]
    y = [abs(a["mem_end"]["yaw_a"] - b["mem_end"]["yaw_a"]) for a, b in itertools.combinations(rs, 2)]
    if d: print(f"  pairwise distance mm: min {min(d):.3f} max {max(d):.3f}; yaw max diff {max(y):.7f} deg; "
                f"bit-identical rot: {len({tuple(r['mem_end']['rot']) for r in rs}) == 1}")
