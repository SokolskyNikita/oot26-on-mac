#!/usr/bin/env python3
"""Pass/fail checks of sloperinaGZ's remote control against the game the harness holds (`harness.py check` runs this).

    ./harness.py check [NAME ...]     # boots, holds, runs them, stops; or against a held game:
    python3 checks.py [NAME ...]      # default: every check, in order; exit 0 only if all pass
                                      # pending_warp and running_cutscene run only when named

Each check sends scripts through sloperinaGZ's host client (tools/remote.py of the sloperina clone, or the one
beside the plugin build the game runs: session.py finds it) and asserts
on the answers. `status_matches_memory` also reads Link's position through Lichii's debug server.
"""
import math
import re
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session  # noqa: E402

S = None  # the held game (session.attach()), set by main()


def run(*lines, timeout=40):
    """Send a script; returns its result texts ("<line> ok ...") and checks that it ended."""
    results, ended = S.remote().send(S.sd, list(lines), timeout, show=lambda s: None)
    assert ended, f"script did not end: {lines}"
    return [text for _, text in results]


def ok(*lines, timeout=40):
    """The same, and every line must have come back ok."""
    texts = run(*lines, timeout=timeout)
    bad = [t for t in texts if re.match(r"\d+ err ", t)]
    assert not bad, f"{bad} from {lines}"
    return texts


def statuses(texts):
    return [dict(re.findall(r"(\w+)=(\S+)", t)) for t in texts if re.match(r"\d+ ok .*\bframe=\d", t)]


def xyz(st):
    return [float(st[k]) for k in "xyz"]


def frame(st):
    return int(st["frame"])


def located():
    """sloperinaGZ finds Link's physics record on the first save position after a boot or a map load; until it
    has, save position only starts the search. Fire it and wait until a second one would take."""
    ok("fire savepos", "wait 240", "fire savepos", "wait 20")


# --- the checks ---------------------------------------------------------------------------------

def transport():
    """A file written from the Mac is taken, run and answered."""
    t0 = time.time()
    texts = ok("echo hello")
    assert texts == ["2 ok hello"], texts
    assert time.time() - t0 < 2, f"round trip took {time.time() - t0:.2f} s"


def errors():
    """Bad lines are refused with a reason, one result per line."""
    texts = run("nonsense", "do nowhere/at all", "fire nothing", "wait x", "set cheats/magic = maybe")
    assert len(texts) == 5 and all(re.match(r"\d+ err ", t) for t in texts), texts


def status_matches_memory():
    """status gives the map and Link's position as the debug server reads them from his object."""
    st = statuses(ok("status"))[0]
    mem = S.pos()
    assert math.dist(mem, xyz(st)) < 0.01, f"memory {mem}, status {xyz(st)}"
    assert st["map"] not in ("?", ""), st


def wait_exact():
    """wait N moves the game's frame counter by N."""
    a, b, c = statuses(ok("status", "wait 20", "status", "wait 45", "status"))
    assert (frame(b) - frame(a), frame(c) - frame(b)) == (20, 45), (frame(a), frame(b), frame(c))


def step_exact():
    """pause holds the game; step N lets exactly N frames through; run lets it go on."""
    sts = statuses(ok("status", "pause", "status", "step 10", "status", "step 1", "status", "step 100", "status",
                      "run", "wait 30", "status"))
    frames = [frame(s) for s in sts]
    deltas = [b - a for a, b in zip(frames, frames[1:])]
    assert deltas[1:4] == [10, 1, 100] and deltas[4] in (30, 31), f"frames {frames}"
    assert [s["held"] for s in sts] == ["0", "1", "1", "1", "1", "0"], [s["held"] for s in sts]


def menu_items():
    """A checkbox and a number, set and read back by menu name; a list has the names."""
    texts = ok("set cheats/magic = on", "get cheats/magic", "do cheats/magic", "get cheats/magic")
    assert [t.split(" ok ")[1] for t in texts] == ["check = on", "check = on", "check = off", "check = off"], texts
    before = ok("get link/status/rupees")[0].split("= ")[1]
    assert ok("set link/status/rupees = 77", "get link/status/rupees")[1].endswith("number = 77")
    ok(f"set link/status/rupees = {before}")
    assert any(" check magic = off" in t for t in ok("list cheats"))


def input_reaches_game():
    """A script's button reaches the game: Plus opens its pause menu, B closes it."""
    a, b = statuses(ok("input plus for 2", "wait 90", "status", "input B for 2", "wait 90", "status"))
    assert (a["game_paused"], b["game_paused"]) == ("1", "0"), (a["game_paused"], b["game_paused"])


def save_load_position():
    """fire savepos, walk off with the script's stick, fire loadpos: Link is back where he was."""
    located()
    start, moved, back = [xyz(s) for s in statuses(ok(
        "status", "input - ls 0 32767 for 60", "wait 80", "status", "fire loadpos", "wait 40", "status", timeout=60))]
    assert math.dist(start, moved) > 1.0, f"the walk moved Link only {math.dist(start, moved):.3f} m"
    assert math.dist(start, back) < 0.02, f"{math.dist(start, back):.3f} m from the saved position after loading it"


def stepped_matches_free():
    """The same stick input from the same saved position moves Link the same distance stepped and free-running."""
    located()
    moved = {"free": [], "stepped": []}
    for mode in ("free", "stepped") * 3:
        if mode == "free":
            a, b = statuses(ok("fire loadpos", "wait 60", "status", "input - ls 0 32767 for 30", "wait 60", "status"))
        else:
            a, b = statuses(ok("fire loadpos", "wait 60", "pause", "status", "input - ls 0 32767 for 30", "step 60",
                               "status", "run"))
        assert frame(b) - frame(a) == 60, (mode, frame(a), frame(b))
        moved[mode].append(math.hypot(xyz(b)[0] - xyz(a)[0], xyz(b)[2] - xyz(a)[2]))
    print(f"      free {[round(m, 4) for m in moved['free']]}  stepped {[round(m, 4) for m in moved['stepped']]}")
    every = moved["free"] + moved["stepped"]
    assert min(every) > 1.0, f"Link barely moved: {every}"
    assert max(every) - min(every) < 0.01, f"spread {max(every) - min(every):.4f} m: {moved}"


def warp_by_name():
    """A warp chosen by its menu path loads the other map. Last: it leaves Link there."""
    here = statuses(ok("status"))[0]["map"]
    to = ("overworld (child)/lost woods/entrance (from kokiri forest)", "LostWood_Child")
    if here == to[1]:
        to = ("overworld (child)/kokiri forest/@0", "KokiriForest_Child")
    ok(f"do warps/places/{to[0]}")
    deadline = time.time() + 60
    while time.time() < deadline:
        st = statuses(ok("wait 60", "status"))[0]
        if st["map"] == to[1] and st["warp"].startswith("done"):
            return
    raise AssertionError(f"still in {st['map']} (warp {st['warp']}) a minute after the warp to {to[1]}")


def notices(since=0):
    """sloperinaGZ's own notices (what it shows the player), from the emulator's log, after line `since`.
    The scripts' results don't carry them yet."""
    lines = (S.sd.parent / "log/eden_log.txt").read_text(errors="replace").splitlines()
    return len(lines), [l.split("notice: ", 1)[1] for l in lines[since:] if "sloperinaGZ: notice: " in l]


def pending_warp():
    """Setup for "cancel warp": held, a warp just chosen is "starting". Cancelling it there changes the state
    but not the outcome: the game's event is already requested, so the map still changes (0.0.9's behaviour)."""
    here = statuses(ok("status"))[0]["map"]
    to = ("lost woods/entrance (from kokiri forest)", "LostWood_Child") if here != "LostWood_Child" else \
         ("kokiri forest/in front of lost woods (from lost woods)", "KokiriForest_Child")
    a, b, c = statuses(ok("pause", f"do warps/places/overworld (child)/{to[0]}", "status", "do warps/cancel warp",
                          "status", "step 400", "status", "run", timeout=60))
    assert a["warp"].startswith("starting"), a["warp"]
    assert b["warp"].startswith("cancelled"), b["warp"]
    assert c["map"] == to[1], f"after the cancel the map is {c['map']}"


def running_cutscene():
    """Setup for "end cutscene": with arrival cutscenes on, the warp to Kokiri Forest's "after deku wither"
    starts a cutscene; scene > end cutscene says there is none before the warp and ends the one after it."""
    mark, _ = notices()
    ok("set warps/arrival cutscenes = on", "do scene/end cutscene",
       "do warps/places/overworld (child)/kokiri forest/after deku wither", "wait 420", "do scene/end cutscene",
       "wait 300", "do scene/end cutscene", "set warps/arrival cutscenes = off", timeout=60)
    _, said = notices(mark)
    about = [n for n in said if "cutscene" in n]
    # none before the warp; ended after it (the last call may find it already gone, or still ending a chain)
    assert about[:2] == ["no cutscene is playing", "cutscene ended"], said


def bound_commands():
    """The bindable reload map and end cutscene (branch pr/bind-more): in the rebind list, and they do what the
    menu items do when fired. (That they start unbound is tests/binds.c's to check.)"""
    rows = ok("list settings/rebind commands")
    for name in ("reload map", "end cutscene"):
        assert any(r.endswith(f" action {name}") for r in rows), [r for r in rows if name in r]
    assert any(" text scene" in r for r in rows), "no scene heading"
    mark, _ = notices()
    ok("fire end_cutscene", "wait 30")
    _, said = notices(mark)
    assert said[-1:] == ["no cutscene is playing"], said
    located()
    start, moved, after = [xyz(s) for s in statuses(ok(
        "status", "input - ls 0 32767 for 60", "wait 80", "status", "fire reload_map", "wait 600", "status",
        timeout=90))]
    _, said = notices(mark)
    assert any(n.startswith("reload map (") for n in said), said
    assert math.dist(start, moved) > 1.0 and math.dist(moved, after) > 0.5, (start, moved, after)
    mark, _ = notices()
    ok("set warps/arrival cutscenes = on", "do warps/places/overworld (child)/kokiri forest/after deku wither",
       "wait 420", "fire end_cutscene", "wait 300", "set warps/arrival cutscenes = off", timeout=60)
    _, said = notices(mark)
    assert "cutscene ended" in said, said


def log_frames():
    """log.txt's stamp has the game's frame counter (branch pr/log-frames): a status line's stamp carries the
    frame the status reports. The file is written about once a second."""
    ok("echo log-frames-marker", "status", "wait 150")
    lines = (S.sd / "sloperinaGZ/log.txt").read_text(errors="replace").splitlines()
    assert lines and all(re.match(r"\[ *\d+\.\d{3} f\d+\] ", l) for l in lines), [l for l in lines if not re.match(r"\[ *\d+\.\d{3} f\d+\] ", l)][:3]
    at = max(i for i, l in enumerate(lines) if "log-frames-marker" in l)
    m = re.match(r"\[ *\d+\.\d{3} f(\d+)\] .* ok frame=(\d+) ", lines[at + 1])
    assert m and m.group(1) == m.group(2), lines[at + 1]
    assert int(re.match(r"\[ *\d+\.\d{3} f(\d+)\]", lines[-1]).group(1)) > 0


def nav_event_talk():
    """Remote control's navigation lines: an event started with Link as its starter (through warp.c's request)
    brings the potion shopkeeper and moves Link about 2 m; wait until, dialog in status, talk; flag and str read
    saved fields; the menu line follows the menu opened by a script and closed by the pad."""
    located()
    ok("wait until control max 600")
    before = statuses(ok("status"))[0]
    assert before["dialog"] == "closed" and before["event"] == "-", before
    ok("str Sequence_CurrentBanc", "flag Market_Item_Bottle_TutorialEvent_Started")
    texts = ok("event Item_Bottle_TutorialEvent_Animal_Insect_GetEvent here", "wait until event max 120",
               "wait until dialog max 1800", "status", timeout=90)
    assert "starter Link" in texts[0] and texts[0].endswith("accepted"), texts[0]
    talking = statuses(texts)[0]
    assert talking["dialog"] != "closed" and talking["msg"] not in ("-", "?"), talking
    ok("talk max 4000", "wait until control max 1800", timeout=180)
    after = statuses(ok("status"))[0]
    moved = math.dist(xyz(before), xyz(after))
    assert 1.5 < moved < 3.5, f"Link moved {moved:.2f} m (the event puts him 2 m in front of the shopkeeper)"
    menu = ok("open cheats", "wait 10", "menu")
    assert "menu open path=[cheats]" in menu[-1], menu
    S.call("input_sequence", steps=[{"buttons": ["R"], "right_stick": [0, -1], "frames": 4}, {"frames": 20}])
    assert "menu closed" in ok("menu")[-1]


SETUPS = [pending_warp, running_cutscene, bound_commands, log_frames, nav_event_talk]  # run when named: situations the bindable-command PRs need

CHECKS = [transport, errors, status_matches_memory, wait_exact, step_exact, menu_items, input_reaches_game,
          save_load_position, stepped_matches_free, warp_by_name]


BY_NAME = {c.__name__: c for c in CHECKS + SETUPS}


def main(names=None):
    """Run the checks named (none: the standard ones) against the held game; the exit code."""
    global S
    names = sys.argv[1:] if names is None else list(names)
    if any(n in ("-h", "--help") for n in names):
        print(__doc__.strip() + "\n\nchecks: " + ", ".join(BY_NAME))
        sys.exit(0)
    unknown = [n for n in names if n not in BY_NAME]
    if unknown:
        sys.exit(f"no such check: {unknown}; there are {list(BY_NAME)}")
    S = session.attach()
    failed = []
    for check in ([BY_NAME[n] for n in names] or CHECKS):
        t0 = time.time()
        try:
            check()
            print(f"PASS  {check.__name__}  ({time.time() - t0:.1f} s)", flush=True)
        except Exception as e:  # noqa: BLE001
            failed.append(check.__name__)
            print(f"FAIL  {check.__name__}: {e}", flush=True)
            if not isinstance(e, AssertionError):
                traceback.print_exc()
            try:
                run("input off", "run")  # leave the game running for the next check
            except Exception:  # noqa: BLE001
                pass
    print(f"{len(failed)} failed: {failed}" if failed else "all passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
