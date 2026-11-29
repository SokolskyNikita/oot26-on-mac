#!/usr/bin/env python3
"""Put Link at a named spot, in view and facing the camera, and save a screenshot: one command instead of a hand-made
remote-control script per picture.

    ./harness.py shot OUT.png [--spot kokiri-house] [--age child|adult] [--height 1440] [--no-face]
    ./harness.py shot --list

The game must be held in a session (live.py --hold, or a harness spec with a hold file) whose sloperinaGZ build has
remote control and the `place` and `wait until` lines (branch local/nav, on 0.0.13, which has warps > override
age for --age into a map of the other age): `./build.sh` on local/nav, or `./build.sh <branch> local/nav`. --sd is that session's SD card folder (live.py's: local/home/share/lichii/sdmc).

What it does, and why each step:
  1. If Link isn't in the spot's map at the wanted age: warps > override age = that age, then the spot's warp, and
     waits until the load is over (no load screen, no arrival event, Link on the ground) and the area's title card
     has faded.
  2. `place` at the spot's point and facing (load position won't do: it refuses another map's position).
  3. ZL recentres the camera behind Link, then a tap of the stick towards the camera turns him to face it (both
     spots below were picked because nothing stands between that camera and Link).
  4. The picture through the harness's debug server (dbg.py), and the status line, printed with it.
"""
import argparse
import base64
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


sys.path.insert(0, str(HERE))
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


def status(remote, sd):
    results, _ = remote.send(sd, ["status"], timeout=20, show=lambda s: None)
    line = results[-1][1] if results else ""
    fields = dict(part.split("=", 1) for part in line.split() if "=" in part)
    return fields


def age_now(remote, sd):
    results, _ = remote.send(sd, ["flag Sequence_IsChildhood"], timeout=20, show=lambda s: None)
    text = results[-1][1] if results else ""
    return "child" if text.endswith(" 1") else "adult" if text.endswith(" 0") else None


def settle(remote, sd, map_name, timeout=120.0):
    """Wait for a load to end: the map is the spot's, no menu screen (the load's) and no event (the arrival's) for
    a few polls in a row, Link on the ground; then for the area's title card to fade (about 5 s). A warp to the map
    Link is already in passes a "wait until map" at once, so the screen and event are what tell."""
    deadline = time.monotonic() + timeout
    calm = 0
    while time.monotonic() < deadline:
        now = status(remote, sd)
        if (now.get("map") == map_name and now.get("screen") == "None" and now.get("event") == "-"
                and now.get("ground") == "1"):
            calm += 1
            if calm >= 3:
                run(remote, sd, ["wait 300"], timeout=30)  # the area's title card
                return
        else:
            calm = 0
        time.sleep(0.5)
    raise SystemExit(f"shot: the load into {map_name} didn't settle within {timeout:g} s")


def run(remote, sd, lines, timeout=60):
    results, ended = remote.send(sd, lines, timeout=timeout, show=lambda s: None)
    errors = [text for _, text in results if text.startswith("err")]
    if errors or not ended:
        raise SystemExit("shot: " + ("; ".join(errors) if errors else f"script didn't end: {lines}"))
    return results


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
    remote, dbg, sd = s.remote(), s.dbg, s.sd
    spot = SPOTS[args.spot]
    now = status(remote, sd)
    age = age_now(remote, sd)
    if now.get("map") != spot["map"] or (args.age and args.age != age):
        want = args.age or age or "child"
        run(remote, sd, [f"set warps/override age = {want}", f"do {spot['warp']}", "wait 120"], timeout=30)
        settle(remote, sd, spot["map"])
    x, y, z, facing = spot["at"]
    lines = [f"place {x} {y} {z} {facing}", "wait 30", "input ZL for 10", "wait 80"]
    if not args.no_face:
        lines += ["input - ls 0 -32767 for 6", "wait 70"]
    run(remote, sd, lines, timeout=40)
    run(remote, sd, lines, timeout=40)  # after a long place, the first ZL recentres a camera still flying over
    shot = dbg.call("screenshot", height=args.height)
    Path(args.out).write_bytes(base64.b64decode(shot["png_base64"]))
    now = status(remote, sd)
    print(f"{args.out}: {now.get('map')} age {age_now(remote, sd)} at {now.get('x')} {now.get('y')} {now.get('z')}"
          f" facing {now.get('facing')}")


if __name__ == "__main__":
    main()
