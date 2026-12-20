#!/usr/bin/env python3
"""Put Link at a named spot, in view and facing the camera, and save a screenshot: one command instead of a hand-made
remote-control script per picture.

    ./harness.py shot OUT.png [--spot kokiri-house] [--age child|adult] [--height 1440] [--no-face]
    ./harness.py shot --list

The game must be held (`harness.py hold` or `play`) with a sloperinaGZ build that has remote control and the
`place` and `wait until` lines (0.0.16 and later).

What it does, and why each step:
  1. If Link isn't in the spot's map at the wanted age: warps > override age = that age, then the spot's warp, and
     waits until the load is over (no load screen, no arrival event, Link on the ground) and the area's title card
     has faded.
  2. `place` at the spot's point and facing (load position won't do: it refuses another map's position).
  3. ZL recentres the camera behind Link, then a tap of the stick towards the camera turns him to face it (both
     spots below were picked because nothing stands between that camera and Link).
  4. The picture through the harness's debug server (debug_server.py), and the status line, printed with it.

Like every held-game client it ends within its time limit (50 s, `--within S`). Without a warp a shot takes about
15 s; with one, often longer: out of time during the warp, run the same command again, which skips the warp once
Link is in the spot's map.
"""
import argparse
import base64
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


sys.path.insert(0, str(HERE))
import debug_server as dbg  # noqa: E402
import session  # noqa: E402

# Spots: where Link stands in plain view. The warp is the menu path of a spawn in the same map; the point is where
# `place` puts him (drawn position, facing in degrees, 0 = +z).
SPOTS = {
    "kokiri-house": {
        "map": "KokiriForest_Child",
        "warp": "warps/places/overworld (child)/kokiri forest/in front of lost woods (from lost woods)",
        "at": (-17.297, 109.946, -1.843, 65.6),
        "note": "Kokiri Forest, the spawn by Link's house, daylight, Saria's house and the shop behind",
    },
    "kokiri-house-ladder": {
        "map": "KokiriForest_Child",
        "warp": "warps/places/overworld (child)/kokiri forest/in front of lost woods (from lost woods)",
        "at": (-17.297, 109.946, -1.843, 278.1),
        "note": "the same point, the camera the other way: a tree house with its ladder behind",
    },
}


def status(s):
    try:
        texts = s.do("status", timeout=10, wait_free=5, check=False)
    except RuntimeError:                               # no answer this time: polled again
        texts = []
    line = texts[-1] if texts else ""
    fields = dict(part.split("=", 1) for part in line.split() if "=" in part)
    return fields


def age_now(s):
    try:
        texts = s.do("flag Sequence_IsChildhood", timeout=10, wait_free=5, check=False)
    except RuntimeError:                               # no answer: the age is unknown
        texts = []
    text = texts[-1] if texts else ""
    return "child" if text.endswith(" 1") else "adult" if text.endswith(" 0") else None


def settle(s, map_name, timeout=120.0):
    """Wait for a load to end: the map is the spot's, no menu screen (the load's) and no event (the arrival's) for
    a few polls in a row, Link on the ground; then for the area's title card to fade (about 5 s). A warp to the map
    Link is already in passes a "wait until map" at once, so the screen and event are what tell."""
    deadline = time.monotonic() + timeout
    calm = 0
    while time.monotonic() < deadline:
        now = status(s)
        if (now.get("map") == map_name and now.get("screen") == "None" and now.get("event") == "-"
                and now.get("ground") == "1"):
            calm += 1
            if calm >= 3:
                run(s, ["wait 300"], timeout=30)  # the area's title card
                return
        else:
            calm = 0
        time.sleep(0.5)
    raise SystemExit(f"shot: the load into {map_name} didn't settle within {timeout:g} s")


def run(s, lines, timeout=60):
    """A script that must end with every line ok (Session.do); a refused line stops the command (no answer, or out
    of time: harness.py says so)."""
    try:
        return s.do(*lines, timeout=timeout)
    except session.Refused as e:
        raise SystemExit(f"shot: {e}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", nargs="?", help="the picture to write (.png)")
    parser.add_argument("--spot", default="kokiri-house", choices=sorted(SPOTS))
    parser.add_argument("--age", choices=("child", "adult"), help="the age Link should be (default: as he is)")
    parser.add_argument("--height", type=int, default=1440, help="picture height (the game renders 1440)")
    parser.add_argument("--no-face", action="store_true", help="leave him facing away from the camera")
    parser.add_argument("--list", action="store_true", help="list the spots")
    args = parser.parse_args(argv)
    if args.list:
        for name, spot in SPOTS.items():
            print(f"{name}: {spot['map']} {spot['at']}  {spot['note']}")
        return
    if not args.out:
        parser.error("OUT is needed")
    s = session.attach()
    spot = SPOTS[args.spot]
    now = status(s)
    age = age_now(s)
    if now.get("map") != spot["map"] or (args.age and args.age != age):
        want = args.age or age or "child"
        # The warp needs the age set in the practice tool's "override age"; left set, it would force that age on
        # every later menu warp of this held game, so it is put back as it was.
        answer = run(s, ["get warps/override age"], timeout=20)[-1]          # "... = 0 (disabled)"
        before = re.search(r"\(([^)]+)\)\s*$", answer)
        if not before:
            raise SystemExit(f"shot: can't read warps/override age from {answer!r}")
        before = before.group(1)
        print(f"warping to {spot['map']} as {want}", flush=True)
        try:
            run(s, [f"set warps/override age = {want}", f"do {spot['warp']}", "wait 120"], timeout=30)
            settle(s, spot["map"])
        except dbg.OutOfTime as e:
            raise dbg.OutOfTime(f"{e}, during the warp to {spot['map']}: run the same command again, it skips the "
                                "warp once Link is there (or give it more time with --within S)") from None
        finally:
            with dbg.grace(15):
                run(s, [f"set warps/override age = {before}"], timeout=20)
    x, y, z, facing = spot["at"]
    lines = [f"place {x} {y} {z} {facing}", "wait 30", "input ZL for 10", "wait 80"]
    if not args.no_face:
        lines += ["input - ls 0 -32767 for 6", "wait 70"]
    run(s, lines, timeout=40)
    run(s, lines, timeout=40)  # after a long place, the first ZL recentres a camera still flying over
    shot = s.call("screenshot", height=args.height, timeout=20)
    Path(args.out).write_bytes(base64.b64decode(shot["png_base64"]))
    now = status(s)
    print(f"{args.out}: {now.get('map')} age {age_now(s)} at {now.get('x')} {now.get('y')} {now.get('z')}"
          f" facing {now.get('facing')}")


if __name__ == "__main__":
    main()
