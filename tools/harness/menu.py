#!/usr/bin/env python3
"""Work sloperinaGZ's menu with real button presses, against a held game (`harness.py hold` or `play`), reading where the menu is
from the plugin after every press instead of guessing from pictures.

    ./harness.py menu state                               # the open menu and the item the cursor is on
    ./harness.py menu goto link "lank / lonk mode (beta)" mode    # press the way there; ends with the cursor on it
    ./harness.py menu press L                             # buttons as the debug server names them: L, B, Up, Down,
    ./harness.py menu press Right Right L                 #   Left, Right, R+Left ...; the state after each
    ./harness.py menu close                               # close the menu if it is open
    ./harness.py menu shot OUT.png                        # the picture as the game presents it (720 high)
    ./harness.py menu do "addrow cheats/magic" "bindrow cheats/magic = R + d-left"   # a remote-control script, as `do`
    ./harness.py menu goto link "scene interaction" "reload map" -- press L -- shot out.png   # several, "--" between

Each group runs in turn and the first failure stops the rest. The whole command ends within its time limit (50 s,
`--within S`; harness.py's held-game clients): out of time, it says which group it was in, which were done and
where the menu is, and exits 124. `goto` starts from wherever the menu is, so the groups not done can simply be run
again.

`goto` opens the menu when it is closed (R + right stick down), goes back (B) while it is somewhere else, and moves
the cursor one press at a time, checking each: the menu remembers its cursor in every submenu, so a fixed list of
presses lands somewhere else. It fails, saying where the menu is, rather than press on blind.

Needs a sloperinaGZ build with remote control's `menu` line (0.0.16 and later) and settings > remote control on,
which the harness sets for a held game.
"""
import base64
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import debug_server as dbg  # noqa: E402
import session  # noqa: E402

_S = None


def attach():
    """The held game, attached once."""
    global _S
    if _S is None:
        _S = session.attach()
    return _S

MAX_STEPS = 80


def ask(*lines):
    """A one-line question to the plugin: it answers on its next frame, unless a script is still running there."""
    return attach().do(*lines, timeout=10, wait_free=5, check=False)


def state():
    """{"open": bool, "path": "a/b", "cursor": n, "kind": ..., "line": ...} from the plugin's `menu` line."""
    text = ask("menu")[-1]
    if "menu closed" in text:
        return {"open": False, "path": "", "cursor": -1, "kind": "-", "line": "", "editing": False}
    m = re.search(r"path=\[(.*?)\] cursor=@(-?\d+) kind=(\S+) editing=(\d) line=\[(.*)\]$", text)
    if not m:
        raise SystemExit(f"menu: can't read the plugin's answer: {text!r} (does the build have the `menu` line?)")
    return {"open": True, "path": m.group(1), "cursor": int(m.group(2)), "kind": m.group(3),
            "editing": m.group(4) == "1", "line": m.group(5)}


def where(st):
    return "menu closed" if not st["open"] else f"[{st['path'] or 'top'}] @{st['cursor']} {st['kind']}: {st['line']}"


def show(st):
    print(where(st), flush=True)


def press(button, after=10):
    """One press as a hand's: 4 frames down, then `after` frames up. "menu" is the open / close chord."""
    if button == "menu":
        steps = [{"buttons": ["R"], "right_stick": [0, -1], "frames": 4}, {"frames": after}]
    else:
        steps = [{"buttons": button.split("+"), "frames": 4}, {"frames": after}]
    # The server gives up on its own when the game's frames stop; past that, it is busy or hung.
    attach().call("input_sequence", steps=steps, timeout=15 + (4 + after) / 20)


def items(path, cache):
    """The items of the menu at `path` ("" the top): [(number, kind, name)], asked once per `goto`."""
    if path not in cache:
        rows = []
        for text in ask(f"list {path}".strip()):
            m = re.match(r"\d+ \| @(\d+) (\S+) ?(.*?)(?: = .*)?$", text)
            if m:
                rows.append((int(m.group(1)), m.group(2), m.group(3).strip().lower()))
        cache[path] = rows
    return cache[path]


def goto(names):
    names = [n.lower() for n in names]
    cache = {}
    for _ in range(MAX_STEPS):
        st = state()
        if not st["open"]:
            press("menu")
            continue
        if st["editing"]:
            raise SystemExit(f"menu: an item is being edited at [{st['path']}]: end that first")
        here = st["path"].lower()
        depth = next((k for k in range(len(names)) if "/".join(names[:k]) == here), None)
        if depth is None:
            press("B")  # somewhere else: back one menu
            continue
        want = [n for n, kind, name in items("/".join(names[:depth]), cache) if name == names[depth] and kind != "text"]
        if not want:
            raise SystemExit(f"menu: no item \"{names[depth]}\" in [{here or 'top'}]")
        if st["cursor"] != want[0]:
            press("Down" if st["cursor"] < want[0] else "Up", after=6)
            continue
        if depth == len(names) - 1:
            show(st)
            return
        press("L")
    raise SystemExit(f"menu: not at {'/'.join(names)} after {MAX_STEPS} presses; the menu is at {where(state())}")


def run(words):
    verb, args = words[0], words[1:]
    if verb == "state":
        show(state())
    elif verb == "goto":
        goto(args)
    elif verb == "press":
        for button in args:
            press(button)
            show(state())
    elif verb == "close":
        if state()["open"]:
            press("menu")
        show(state())
    elif verb == "shot":
        Path(args[0]).write_bytes(base64.b64decode(attach().call("screenshot", height=720, timeout=20)["png_base64"]))
        print(args[0], flush=True)
    elif verb == "do":
        texts = attach().do(*args, check=False, show=lambda t: print(t, flush=True))
        bad = [t for t in texts if re.match(r"\d+ err ", t)]
        if bad:
            raise SystemExit(f"menu: the game refused {bad}")
    else:
        raise SystemExit(__doc__)


def main(words=None):
    words = sys.argv[1:] if words is None else list(words)
    if not words:
        raise SystemExit(__doc__)
    groups, group = [], []
    for word in words + ["--"]:
        if word == "--":
            if group:
                groups.append(group)
            group = []
        else:
            group.append(word)
    for k, group in enumerate(groups):
        try:
            run(group)
        except dbg.OutOfTime as e:
            try:
                with dbg.grace(12):
                    at = f"; menu at {where(state())}"
            except Exception:  # noqa: BLE001  (the plugin is busy: where the menu is stays unknown)
                at = ""
            done = ", ".join(g[0] for g in groups[:k]) or "none"
            raise dbg.OutOfTime(f"{e} in group {k + 1}/{len(groups)} `{' '.join(group)}`{at}; done: {done}; "
                                "the rest can be run again as it is") from None


if __name__ == "__main__":
    main()
