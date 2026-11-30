"""Link's object graph from memory, for diffing boots at one game frame (the game held).

dump(actor, path): from Link's physics actor, his components ([actor+0x270]) and his player object (vtable
0x84b6c460, movement - 0x1d50), every heap object they point to, breadth first, DEPTH levels deep, at most MAX
objects of SPAN bytes each. Each object is keyed by its first pointer path from a root ("actor+0x270+0x40"), so two
boots compare even where addresses differ. Written gzipped as JSON {path: [address, hex]}.

diff.py-style comparison: python3 graphdump.py A.json.gz B.json.gz [C.json.gz D.json.gz ...] — see compare()."""
import gzip, json, struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "harness"))
import debug_server as dbg   # noqa: E402

SPAN, DEPTH, MAX = 0x800, 3, 5000


def raw(a, n):
    try:
        return bytes.fromhex(dbg.call("read_memory", address=hex(a), size=n)["hex"])
    except Exception:
        return None


def heap_ptr(v):
    return 0x2000000000 <= v < 0x2200000000 and v % 8 == 0


def dump(actor, path):
    t0 = time.time()
    comp = dbg.u64(actor + 0x270)
    roots = {"actor": actor, "comp": comp}
    mv = dbg.u64(comp + 0x320)
    if heap_ptr(mv):
        roots["player"] = mv - 0x1d50
    seen = {a: n for n, a in roots.items()}
    out, level = {}, list(roots.items())
    for depth in range(DEPTH + 1):
        nxt = []
        for name, a in level:
            b = raw(a, SPAN)
            if b is None:
                continue
            out[name] = [hex(a), b.hex()]
            if depth == DEPTH:
                continue
            for o in range(0, SPAN, 8):
                v = struct.unpack_from("<Q", b, o)[0]
                if heap_ptr(v) and v not in seen and len(seen) < MAX:
                    seen[v] = f"{name}+{o:#x}"; nxt.append((seen[v], v))
        level = nxt
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt") as f:
        json.dump(out, f)
    return {"objects": len(out), "seconds": round(time.time() - t0, 1), "file": str(path)}


def load(p):
    with gzip.open(p, "rt") as f:
        return json.load(f)


def compare(groups):
    """groups: {name: [dump, ...]}. A 4-byte word is reported when it is the same within every group and differs
    between groups (with its f32 and u32 readings), skipping words that look like heap pointers."""
    names = list(groups)
    paths = set.intersection(*[set(d) for g in groups.values() for d in g])
    hits = []
    for p in sorted(paths):
        blobs = {n: [bytes.fromhex(d[p][1]) for d in groups[n]] for n in names}
        size = min(len(b) for bs in blobs.values() for b in bs)
        for o in range(0, size, 4):
            per = {n: {b[o:o + 4] for b in bs} for n, bs in blobs.items()}
            if all(len(v) == 1 for v in per.values()) and len({next(iter(v)) for v in per.values()}) > 1:
                q = o - (o % 8)
                if any(heap_ptr(struct.unpack_from("<Q", b, q)[0]) for bs in blobs.values() for b in bs if q + 8 <= len(b)):
                    continue
                vals = {n: next(iter(v)) for n, v in per.items()}
                hits.append((p, o, {n: (round(struct.unpack("<f", v)[0], 7), v[::-1].hex()) for n, v in vals.items()}))
    return hits


if __name__ == "__main__":
    # python3 graphdump.py GROUP1=a.json.gz,b.json.gz GROUP2=c.json.gz,d.json.gz
    groups = {}
    for arg in sys.argv[1:]:
        n, files = arg.split("=", 1)
        groups[n] = [load(f) for f in files.split(",")]
    hits = compare(groups)
    print(f"{len(hits)} words differ between the groups and agree within each")
    for p, o, v in hits[:300]:
        print(f"  {p:>40} +{o:#06x}  " + "  ".join(f"{n}: {f} ({h})" for n, (f, h) in v.items()))
