"""Compare Havok body indices between boots dumped on walk frame 28 (method_c.py dump28): python3 bodycmp.py PREFIX
Each boot's group is its frame-29 ground speed (sloperinaGZ trace). A body is keyed by its transform's exact bits
(three rotation columns and the translation, +0x00..+0x3c), which a body that has not moved keeps from boot to boot.
For every key found in all boots: the index (or indices, for bodies sharing a transform) in each boot. Prints how
many keys keep one index in every boot, how many differ, and whether the differences follow the groups."""
import collections, gzip, json, re, struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
prefix = sys.argv[1] if len(sys.argv) > 1 else "dumpb-"

boots = []
for l in open(HERE / "local" / "c.jsonl"):
    r = json.loads(l)
    lab = r.get("label") or ""
    f = HERE / "local" / "dump28" / f"{lab}.bodies.json.gz"
    if not lab.startswith(prefix) or not f.exists():
        continue
    rows = [dict(re.findall(r"(\w+)=(\S+)", t)) for t in r.get("script", []) if re.match(r"\d+ t ", t)]
    group = rows[29]["hs"] if len(rows) > 29 else "?"
    with gzip.open(f, "rt") as fh:
        tables = json.load(fh)
    boots.append((lab, group, tables))
print(len(boots), "boots:", [(l, g) for l, g, _ in boots])


def keyed(table):
    k = collections.defaultdict(list)
    live = 0
    for b in table["bodies"]:
        raw = bytes.fromhex(b["raw"])
        if raw[:0x3c].count(0) > 0x30:          # an empty slot
            continue
        live += 1
        k[raw[:0x3c].hex()].append(b["index"])
    return k, live


# worlds: match by size of overlap of keys with boot 0's worlds
ref = [keyed(t)[0] for t in boots[0][2]]
for wi, rk in enumerate(ref):
    per = []
    for lab, group, tables in boots:
        ks = [keyed(t) for t in tables]
        best = max(ks, key=lambda kl: len(set(kl[0]) & set(rk)))
        per.append((lab, group, best[0], best[1]))
    common = set.intersection(*[set(k) for _, _, k, _ in per])
    same = diff = 0
    by_group = collections.Counter()
    examples = []
    for key in common:
        idx = [tuple(sorted(k[key])) for _, _, k, _ in per]
        if len(set(idx)) == 1:
            same += 1
            continue
        diff += 1
        groups = collections.defaultdict(set)
        for (lab, g, _, _), i in zip(per, idx):
            groups[g].add(i)
        follows = all(len(v) == 1 for v in groups.values()) and len({next(iter(v)) for v in groups.values()}) > 1
        by_group["follows the groups" if follows else "varies within a group"] += 1
        if len(examples) < 12:
            t = struct.unpack_from("<3f", bytes.fromhex(key), 0x30)
            examples.append((t, [(lab, g, i) for (lab, g, _, _), i in zip(per, idx)]))
    print(f"world {wi}: live bodies per boot {[n for _, _, _, n in per]}; transforms in every boot {len(common)}: "
          f"same index {same}, different {diff} {dict(by_group)}")
    for t, rows in examples:
        print(f"   at {tuple(round(x, 3) for x in t)}: " + "  ".join(f"{lab}[{g}]={i}" for lab, g, i in rows))
