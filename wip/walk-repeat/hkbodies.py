"""Havok (hknp) bodies of the running game, by body index (the low 24 bits of a body id).

From hknpWorld::addBodies (main+0x17c3040): body = pages[index / 42] + 0xC0 * (index % 42), pages = *(world + 72).
A body holds three f32 rotation columns (16 bytes each) from +0x00, its translation (three f32, the game's
coordinates) at +0x30 and its own id (0x01000000 | index) at +0x58; the u32 at +0x80 is a motion id or, in a free
slot, the next free index. The game has two hknpWorlds, found by their vtable (WORLD_VT).

`python3 hkbodies.py` on a held game prints, for each world, the bodies nearest Link."""
import math, struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools" / "harness"))
import session, debug_server as dbg   # noqa: E402

STRIDE, PER_PAGE = 0xC0, 42
WORLD_VT = 0x48b51b0   # main + this: hknpWorld's vtable (addBodies, main+0x17c3040, is its slot 26)


def read(a, n):
    out = b""
    while n > 0:
        k = min(n, 0x10000)
        out += bytes.fromhex(dbg.call("read_memory", address=hex(a), size=k)["hex"])
        a += k; n -= k
    return out


def worlds(main):
    hits = dbg.call("search_memory", pattern=struct.pack("<Q", main + WORLD_VT).hex(), regions="heap", max_hits=16,
                    budget_ms=20000)["hits"]
    return [int(h, 16) for h in hits]


def world_bodies(world, max_pages=1024):
    plist = struct.unpack("<Q", read(world + 72, 8))[0]
    out, seen = [], set()
    for p in range(max_pages):
        page = struct.unpack("<Q", read(plist + 8 * p, 8))[0]
        if not (0x2000000000 <= page < 0x2200000000) or page in seen:
            break
        seen.add(page)
        raw = read(page, PER_PAGE * STRIDE)
        for k in range(PER_PAGE):
            b = raw[k * STRIDE:(k + 1) * STRIDE]
            t = struct.unpack_from("<3f", b, 0x30)
            out.append({"index": p * PER_PAGE + k, "addr": hex(page + k * STRIDE),
                        "pos": list(t), "pos_bits": b[0x30:0x3c].hex(),
                        "u80": struct.unpack_from("<I", b, 0x80)[0], "raw": b.hex()})
    return {"world": hex(world), "page_list": hex(plist), "pages": len(seen), "bodies": out}


if __name__ == "__main__":
    s = session.attach()
    link = dbg.f32s(s.actor + 0x31C, 3)
    for w in worlds(s.main):
        t = world_bodies(w)
        ok = [b for b in t["bodies"] if all(map(math.isfinite, b["pos"])) and max(map(abs, b["pos"])) < 1e5]
        near = sorted(ok, key=lambda b: math.dist(b["pos"], link))
        print(f"world {t['world']}: {t['pages']} pages, {len(t['bodies'])} slots")
        for b in near[:10]:
            print(f"  index {b['index']:6d} pos {[round(x, 3) for x in b['pos']]} dist {math.dist(b['pos'], link):8.3f} "
                  f"u80 {b['u80']:#x}")
