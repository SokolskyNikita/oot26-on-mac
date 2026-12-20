#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "numpy"]
# ///
"""The harness: boot Lichii, load a save, drive, hold or measure, through the built-in debug server.

    ./harness.py run SPEC.json ... [--only LABEL ...]    # each spec file under the emulator lock, one after another
    ./harness.py plan SPEC.json ...                      # each run's steps and where they come from (launches nothing)
    ./harness.py warm [--app APP] [HOME ...]             # one warm-up boot of each data root (default: the real
                                                         # folders): after a macOS update or a new build, so the
                                                         # cold boot is not a measured one
    ./harness.py saves list                              # the save library
    ./harness.py saves add NAME SLOT_DIR [--spawn X,Y,Z] [--note TEXT] [--force]
    ./harness.py home make DIR [--with-shader-cache]     # a private Lichii data root, copied from the real one
    ./harness.py home master [--home DIR] [--force]      # the master config, from qt-config.ini, checked first
    ./harness.py paths [--home DIR] [SPEC.json]          # what a run would read and write (launches nothing)
    ./harness.py apps list | make NAME [--lichii BIN] [--moltenvk DYLIB] [--home] | ensure NAME | clean NAME
    ./harness.py accept RUNS_DIR CONTROL_PREFIX CHANGE_PREFIX [--phase walk]   # the frame-time rule on paired runs
    ./harness.py lock status | run [--wait S] [--minutes M] -- CMD ... | renew [--minutes M] | break --reason WHY

  one held game (session.py), by default on the play root with sloperinaGZ's remote control on:
    ./harness.py play [--save NAME] [--pad NAME|FILE]    # for a person: player 1 on a controller (default pro2)
    ./harness.py hold [--save NAME] [--title TEXT]       # for scripts: run it in the background, then `wait`
    ./harness.py check [--plugin DIR] [CHECK ...]        # boot, run plugin_checks.py's checks, stop: pass or fail
    ./harness.py each --boots N [--save NAME] -- CMD ... # CMD once per fresh boot, the game held while it runs
    ./harness.py each --spec SPEC.json -- CMD ...        # the same, one boot per spec entry (its cfg, env, save)
    ./harness.py wait | status | release                 # until a game is held | what is held | end the hold
    ./harness.py do [--quiet] LINE ...                   # a remote-control script to the held game
    ./harness.py menu ... | shot ...                     # menu.py and shot.py against the held game
  these clients of the held game run from any folder; do, menu, shot, status and release each end within 50 s by
  themselves (--within S, or $OOT26_CLIENT_S): exit 0 done, 1 the game refused, 2 no answer, 124 out of time, with
  one line on stderr saying why and where it stopped. wait waits up to --timeout S (default 900): run it in the
  background, and it says once, when the game is held.
  all four take --root gold|play|DIR, --app APP, --plugin DIR (a sloperinaGZ build: subsdk9, *.ips, remote.py).
  and --game 1.1.1|1.0.0: which version of the game the dump boots as (a spec's "game"; games.py).

`run`, `warm`, `play`, `hold`, `check` and `each` take the emulator lock themselves (lock.py) and wait for it; under a lock this process already
holds (`lock run -- ...`), they use that one. Run with uv (the shebang does): the picture checks need pillow and numpy.

A spec file is a list of runs; runplan.py has every key and what each profile does with it, and README.md
explains them. This file only reads the command line: a run is engine.py, what it measures is measure.py.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock  # noqa: E402
import session  # noqa: E402
import runplan  # noqa: E402
from engine import print_paths, run_batch, warm  # noqa: E402
from roots import CONFIG, DEFAULT_APP, Home, PLAY_HOME, REPO, install_plugin, make_home, make_master, pad_file, prepare_play, say, snapshot_plugin  # noqa: E402
from saves import add_save, list_saves  # noqa: E402


def load_spec(f):
    """A spec file's runs. "${REPO}" stands for the repository folder, so specs carry no machine-specific paths."""
    try:
        return json.loads(Path(f).read_text().replace("${REPO}", str(REPO)))
    except OSError as e:
        raise SystemExit(f"spec file {f}: {e.strerror}")
    except ValueError as e:
        raise SystemExit(f"spec file {f} is not JSON: {e}")


def parser():
    p = argparse.ArgumentParser(prog="harness.py", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n")[1])
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")
    r = sub.add_parser("run", help="run spec files, each under the emulator lock")
    r.add_argument("specs", nargs="+", type=Path, metavar="SPEC.json")
    r.add_argument("--only", nargs="+", metavar="LABEL", help="only the runs with these labels")
    r.add_argument("--lock-wait", type=int, default=lock.WAIT_DEFAULT_S, metavar="S")
    pl = sub.add_parser("plan", help="each run's steps (launches nothing)")
    pl.add_argument("specs", nargs="+", type=Path, metavar="SPEC.json")
    w = sub.add_parser("warm", help="one warm-up boot of each data root, nothing measured")
    w.add_argument("homes", nargs="*", metavar="HOME", help="data roots (none: the real folders)")
    w.add_argument("--app")
    w.add_argument("--lock-wait", type=int, default=lock.WAIT_DEFAULT_S, metavar="S")
    s = sub.add_parser("saves", help="the save library").add_subparsers(dest="what", required=True)
    s.add_parser("list")
    sa = s.add_parser("add")
    sa.add_argument("name"); sa.add_argument("slot_dir")
    sa.add_argument("--spawn", metavar="X,Y,Z"); sa.add_argument("--note"); sa.add_argument("--force", action="store_true")
    h = sub.add_parser("home", help="data roots").add_subparsers(dest="what", required=True)
    hm = h.add_parser("make"); hm.add_argument("dir"); hm.add_argument("--with-shader-cache", action="store_true")
    hs = h.add_parser("master"); hs.add_argument("--home"); hs.add_argument("--force", action="store_true")
    pp = sub.add_parser("paths", help="what a run would read and write (launches nothing)")
    pp.add_argument("--home"); pp.add_argument("spec", nargs="?", type=Path)
    def held(name, text, max_s, pad=None):
        q = sub.add_parser(name, help=text)
        q.add_argument("--save", help="a save of the library (default: config.json's)")
        q.add_argument("--title", help="what this game is for, shown in the window title")
        q.add_argument("--root", default="play", help="gold (the real folders, the pinned app), play (default), or a data root")
        q.add_argument("--app", help="another Lichii build (.app); it needs its own data root")
        q.add_argument("--plugin", type=Path, metavar="DIR", help="install this sloperinaGZ build first (not on gold)")
        q.add_argument("--pad", default=pad, metavar="NAME|FILE", help="bind player 1 to a controller (pads/NAME.json)")
        q.add_argument("--game", choices=runplan.GAME_VERSIONS, help="boot the dump as this version of the game "
                       "(default: what the data root's config says, 1.1.1 unless its Update add-on is off)")
        q.add_argument("--max-s", type=int, default=max_s, help=f"longest hold in seconds (default {max_s})")
        q.add_argument("--load-max-s", type=int, metavar="S", help="longest the menus and the load may take before "
                       "the run is called stuck (default 150; a slow setting such as single core needs more)")
        q.add_argument("--lock-wait", type=int, default=lock.WAIT_DEFAULT_S, metavar="S")
        q.add_argument("--front", action="store_true", default=name == "play",
                       help="let Lichii come to the front and take the keyboard (default for play only)")
        return q
    held("play", "a game for a person to play, on a controller", 5400, pad="pro2")
    held("hold", "a game held for scripts", 1500)
    ck = held("check", "boot, run plugin_checks.py's checks, stop", 1500)
    ck.add_argument("checks", nargs="*", metavar="CHECK")
    ea = held("each", "a command once per fresh boot", 1500)
    ea.add_argument("--boots", type=int, help="how many boots (not with --spec: one boot per entry there)")
    ea.add_argument("--spec", type=Path, metavar="SPEC.json", help="one boot per entry of this spec file, with its "
                    "cfg, env, save, app and home; each is loaded and held as the other boots are")
    ea.add_argument("command", nargs=argparse.REMAINDER, help="-- CMD ...; it finds the game with session.attach()")
    wt = sub.add_parser("wait", help="wait until a game is held: run it in the background")
    wt.add_argument("--timeout", type=float, default=900, metavar="S", help="default 900")
    for name, text in (("status", "the held game and the lock"), ("release", "end the hold: the harness stops the game"),
                       ("do", "a sloperinaGZ remote-control script to the held game")):
        c = sub.add_parser(name, help=text)
        c.add_argument("--within", type=float, default=CLIENT_S, metavar="S",
                       help=f"the longest the command may take (default {CLIENT_S:g} s)")
    c.add_argument("--quiet", action="store_true", help="print only the last answer (and any refused line)")
    c.add_argument("lines", nargs="+", metavar="LINE")
    sub.add_parser("menu", help="menu.py against the held game").add_argument("words", nargs=argparse.REMAINDER)
    sub.add_parser("shot", help="shot.py against the held game").add_argument("words", nargs=argparse.REMAINDER)
    sub.add_parser("apps", help="test apps: make NAME | ensure NAME | list | clean NAME (apps.py)")
    sub.add_parser("accept", help="the frame-time rule on paired runs: RUNS_DIR CONTROL_PREFIX CHANGE_PREFIX")
    lk = sub.add_parser("lock", help="the emulator lock").add_subparsers(dest="what", required=True)
    lk.add_parser("status", help="exit code 0 free, 1 held, 2 held but stale or past its lease")
    lr = lk.add_parser("run", help="run any command holding the lock")
    lr.add_argument("--wait", type=int, default=1800, metavar="S")
    lr.add_argument("--minutes", type=float, help="lease: minutes without a sign of progress (5 to 90, default 30)")
    lr.add_argument("command", nargs=argparse.REMAINDER)
    ln = lk.add_parser("renew", help="push the lease out from now"); ln.add_argument("--minutes", type=float)
    lb = lk.add_parser("break", help="evict a holder that is stuck or wrong"); lb.add_argument("--reason", required=True)
    return p


def lock_cmd(a):
    if a.what == "run":
        cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
        if not cmd:
            raise SystemExit("lock run: no command")
        return lock.run_locked(cmd, a.wait, a.minutes)
    if a.what == "renew":
        ok = lock.renew_lock(a.minutes, every_s=0)
        print(lock.status()[0] if ok else "lock renew: this process does not hold the lock")
        return 0 if ok else 1
    if a.what == "break":
        lock.break_lock(a.reason)
    line, code = lock.status()
    print(line)
    return 0 if a.what == "break" else code


def under_lock(argv, wait_s, label, minutes=None):
    """This command again, holding the emulator lock; the exit code of that run."""
    return lock.run_locked([sys.executable, str(Path(__file__).resolve()), *argv], wait_s, minutes, label)
BOOT_MAX_S = 4500


def has_plugin(home):
    return (Home(home).dirs["data"] / "sdmc/sloperinaGZ").is_dir()


def entry_specs(common, entries, plugin):
    """each --spec: one boot per entry, its own settings over the command's. An entry that names its own data root
    is booted as `--root THAT` would be: the pinned app unless the entry names one, the --plugin build installed
    in that root, remote control on when that root has the plugin."""
    out, installed = [], set()
    for e in entries:
        s = {**common, **e, "profile": "load", "hold": True, "after_hold": "stop"}
        own = Path(e["home"]).expanduser().resolve() if e.get("home") else None
        if own and str(own) != common.get("home"):
            s["home"] = str(own)
            for k in ("app", "tool"):                  # the command's were worked out for its own root
                if k not in e:
                    s.pop(k, None)
            if plugin and own not in installed:
                install_plugin(Home(own), plugin)
                installed.add(own)
            if "tool" not in e and has_plugin(own):
                s["tool"] = {"remote_control": 1}
        elif e.get("home") is None and "home" in e:
            raise SystemExit(f"each --spec: entry {e.get('label')!r} names no data root (\"home\": null); "
                             "the real folders are --root gold")
        out.append(s)
    return out


def held_spec(a, app, home):
    """The one run of play / hold / check / each: boot, load, hold until released, stop. Nothing is measured."""
    what = {"play": "played by hand", "hold": "held for scripts", "each": f"{getattr(a, 'boots', 1)} boots of: "
            + " ".join(getattr(a, "command", [])[:6]), "check": "checks: " + (", ".join(getattr(a, "checks", []))
                                                                               or "the standard ones")}[a.cmd]
    s = {"label": a.cmd, "desc": f"{a.title or what}", "profile": "load", "hold": True, "after_hold": "stop",
         "hold_max_s": a.max_s, "lock_minutes": 90 if a.cmd == "play" else 45, "settle_s": 0, "build_wait": False}
    if a.cmd == "play":
        s["stall_s"] = 0                               # a person is watching: a still picture is theirs to judge
    if a.front:
        s["front"] = True
    if home:
        s["home"] = str(home)
    if app:
        s["app"] = str(app)
    if a.save:
        s["save"] = a.save
    if a.game:
        s["game"] = a.game
    if a.load_max_s:
        s["load_max_s"] = a.load_max_s
    if a.plugin:
        s["plugin"] = str(a.plugin.resolve())
    if has_plugin(home):
        s["tool"] = {"remote_control": 1}              # scripts reach the game; the owner's settings come back after
    if a.pad:                                          # a hand on the stick can walk Link off the spawn point first
        pad = pad_file(a.pad)
        s.update(env=pad.get("env", {}), cfg=pad.get("cfg", {}), expect_spawn=None)
    if a.cmd == "each":
        s["repeat"] = a.boots
    return s


def held_cmd(a, argv):
    """play, hold, check, each: one spec with a hold, and a client beside it that uses the held game."""
    import threading
    if a.cmd == "check":
        import plugin_checks as checks
        unknown = [n for n in a.checks if n not in checks.BY_NAME]
        if unknown:
            raise SystemExit(f"no such check: {unknown}; there are {list(checks.BY_NAME)}")
    command = a.command[1:] if getattr(a, "command", [])[:1] == ["--"] else getattr(a, "command", [])
    if a.cmd == "each":
        if not command:
            raise SystemExit("each: no command (each --boots N -- CMD ...)")
        if bool(a.boots) == bool(a.spec):
            raise SystemExit("each: give --boots N or --spec SPEC.json, one of the two")
        entries = load_spec(a.spec) if a.spec else None
        if entries:
            a.boots = sum(int(e.get("repeat", 1)) for e in entries)
    gold = a.root == "gold"
    if gold and (a.plugin or a.app):
        raise SystemExit("--root gold is the pinned app with the installed plugin: no --app or --plugin there (rule 5)")
    if a.pad:
        pad_file(a.pad)
    if not lock.held_by_us():                          # everything below changes shared folders: under the lock
        if a.plugin:                                   # what is tested is the build as it is now, whatever is
            argv = [argv[0], "--plugin", str(snapshot_plugin(a.plugin)), *argv[1:]]   # built while this waits
        return under_lock(argv, a.lock_wait, f"harness {a.cmd}", 90 if a.cmd == "play" else 45)
    home = None if gold else PLAY_HOME if a.root == "play" else Path(a.root).expanduser().resolve()
    app = a.app
    if a.root == "play":
        made = prepare_play(a.plugin)
        app = app or made
    elif a.plugin:
        install_plugin(Home(home), a.plugin)
    spec = held_spec(a, app, home)
    specs = [spec]
    if a.cmd == "each" and a.spec:                     # one boot per entry: its own settings over the common ones
        common = {k: v for k, v in spec.items() if k not in ("label", "desc", "repeat")}
        specs = entry_specs(common, entries, a.plugin)
    for where, its_app in dict.fromkeys((s.get("home"), s.get("app")) for s in specs):
        say(f"data root: {where or 'the real folders'}; app: {its_app or DEFAULT_APP}")
    done, code, cmd_proc = threading.Event(), [0], [None]

    def stop_command(why):
        """each: the command is still running when its game is gone; kill it (its whole process group)."""
        p = cmd_proc[0]
        if p and p.poll() is None:
            say(f"{why}: killing {' '.join(command)[:60]} (pid {p.pid})")
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            p.wait()

    def client():
        prev = None
        for boot in range(getattr(a, "boots", 1)):
            s = session.wait(BOOT_MAX_S, alive=lambda: not done.is_set(), newer_than=prev)
            if not s:
                return
            prev = s.key
            if a.cmd in ("play", "hold"):
                say(f"in game: held for up to {a.max_s} s. `harness.py release` ends it; `harness.py do LINE ...` "
                    f"sends a script; Link is at {s.pos()}")
                return
            try:
                if a.cmd == "check":
                    code[0] = checks.main(a.checks)
                    # A check may end in a warp: the picture is taken once the load is over and Link can move
                    # again, not of the black loading screen (which would score as clean).
                    s.do("input off", "run", "wait until control max 1800", "wait 120", check=False, timeout=60)
                    shot = s.run / "check-end.png"
                    shot.write_bytes(__import__("base64").b64decode(s.call("screenshot", height=720)["png_base64"]))
                    import picture_score
                    picture = picture_score.picture_metrics(shot)
                    say(f"end picture {shot}: {picture}")
                    code[0] = code[0] or int(bool(picture.get("corrupt")))
                    s.do("input off", "run", check=False)
                else:
                    cmd_proc[0] = p = subprocess.Popen(command, start_new_session=True, env={
                        **os.environ, "OOT26_BOOT": str(boot + 1), "OOT26_LABEL": str(s.info.get("label"))})
                    gone = None                        # when the hold ended while the command still ran
                    while p.poll() is None:
                        if not s.still_held():
                            gone = gone or time.time()
                            if time.time() - gone > 10:  # ten seconds to finish after its game is gone
                                stop_command(f"boot {boot + 1}/{a.boots}: the hold ended")
                        time.sleep(0.5)
                    rc = p.returncode
                    say(f"boot {boot + 1}/{a.boots}: {' '.join(command)[:60]} exited {rc}")
                    code[0] = code[0] or rc
            except Exception as e:  # noqa: BLE001  (the game must be released whatever the client did)
                say(f"FAIL: {type(e).__name__}: {e}"); code[0] = 1
            finally:
                s.release()

    th = threading.Thread(target=client, daemon=True); th.start()
    try:
        results = run_batch(specs, None)
    finally:                                           # also when asked to stop: the command has its own session
        done.set()
        stop_command("the last game was stopped")
        th.join(timeout=30)
    bad = [r["outcome"] for r in results if not r["outcome"].startswith("completed")]
    for r in results:
        if r.get("cold"):
            say(f"the boot was COLD ({'; '.join(r.get('cold_reasons') or [])}): {r.get('boot_s')} s to the title screen")
    if a.cmd in ("check", "each"):
        say("PASS" if not bad and not code[0] else f"FAIL{': ' + '; '.join(bad) if bad else ''}")
    return 1 if bad or code[0] else 0


CLIENT_S = float(os.environ.get("OOT26_CLIENT_S") or 50)   # the time limit of a held-game client command


def within(words):
    """menu's and shot's words without `--within S`, and S (default CLIENT_S)."""
    words, s = list(words), CLIENT_S
    while "--within" in words:
        k = words.index("--within")
        try:
            s = float(words[k + 1])
        except (IndexError, ValueError):
            raise SystemExit("--within needs a number of seconds") from None
        del words[k:k + 2]
    return words, s


def client_cmd(a):
    """A client of the held game, under its time limit, with one stderr line and an exit code on failure: 1 the game
    refused, 2 no answer (from the game's script or the debug server), 124 out of time."""
    import debug_server as dbg
    if a.cmd in ("menu", "shot"):
        a.words, a.within = within(a.words)
    if a.cmd != "wait":
        dbg.set_deadline(a.within)
    try:
        return session_cmd(a)
    except dbg.OutOfTime as e:
        print(f"harness.py {a.cmd}: {e}", file=sys.stderr)
        return 124
    except session.Refused as e:
        print(f"harness.py {a.cmd}: refused: {e}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError) as e:  # NoAnswer, the debug server's errors, a reply cut short
        print(f"harness.py {a.cmd}: {e}", file=sys.stderr)
        return 2


def session_cmd(a):
    """wait, status, release, do, menu, shot: clients of the held game. None of them needs the lock."""
    if a.cmd == "status":
        info = session.read()
        print(json.dumps(info, indent=1) if info else f"no held game ({session.FILE})")
        if info:
            try:
                session.attach()                      # sets main's address for this boot
                import engine
                print("ui:", json.dumps(engine.ui_signature()))
            except Exception as e:  # noqa: BLE001  (the game may be mid-load, or gone)
                print(f"ui: unreadable ({e})")
        print(lock.status()[0])
        return 0 if info else 1
    if a.cmd == "wait":
        s = session.wait(a.timeout)
        if s:
            print(json.dumps(s.info))
            return 0
        print(f"harness.py wait: no game was held within {a.timeout:g} s: is `hold` still booting? Its output says "
              "how far it is", file=sys.stderr)
        return 124
    if a.cmd == "menu":
        import menu
        return menu.main(a.words) or 0
    if a.cmd == "shot":
        import shot
        return shot.main(a.words) or 0
    s = session.attach()
    if a.cmd == "release":
        s.release()
        print(f"released {s.info.get('label')} (run {s.run}); the harness stops the game")
        return 0
    bad = lambda x: re.match(r"\d+ err ", x)  # noqa: E731
    texts = s.do(*a.lines, timeout=a.within, check=False,
                 show=(lambda x: bad(x) and print(x, flush=True)) if a.quiet else (lambda x: print(x, flush=True)))
    if a.quiet and texts and not bad(texts[-1]):
        print(texts[-1])
    return int(any(bad(x) for x in texts))


def main(argv=None):
    # Asked to stop (the lock passes SIGTERM on, also when the lock is taken over): leave through the `finally`
    # blocks, which kill this run's Lichii and put the config back.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["apps"]:                          # test apps (apps.py) and the frame-time rule (accept.py):
        import apps                                   # their own flags, passed through whole
        return apps.main(argv[1:])
    if argv[:1] == ["accept"]:
        import accept
        return accept.main(argv[1:])
    if argv[:1] in (["menu"], ["shot"]):              # their own words and flags, passed through whole
        return client_cmd(argparse.Namespace(cmd=argv[0], words=argv[1:]))
    a = parser().parse_args(argv)
    if a.cmd == "lock":
        return lock_cmd(a)
    if a.cmd in ("wait", "status", "release", "do"):
        return client_cmd(a)
    if a.cmd == "saves":
        if a.what == "list":
            return list_saves()
        return add_save(a.name, a.slot_dir, [float(v) for v in a.spawn.split(",")] if a.spawn else None, a.note, a.force)
    if a.cmd == "home":
        if a.what == "make":
            return make_home(a.dir, with_shader_cache=a.with_shader_cache)
        return make_master(Home(a.home or os.environ.get("OOT26_LICHII_HOME")), force=a.force)
    if a.cmd == "paths":
        return print_paths(Home(a.home or os.environ.get("OOT26_LICHII_HOME")), load_spec(a.spec) if a.spec else None)
    if a.cmd == "plan":
        for f in a.specs:
            for s in load_spec(f):
                print(runplan.text(s, CONFIG))
                for e in runplan.check(s):
                    print(f"  REFUSED: {e}")
        return 0
    try:                                              # the picture checks; without them a run would score nothing
        import numpy, PIL  # noqa: F401
    except ImportError:
        os.execvp("uv", ["uv", "run", "--quiet", "--script", str(Path(__file__).resolve()), *argv])
    if a.cmd in ("play", "hold", "check", "each"):
        return held_cmd(a, argv)
    if a.cmd == "warm":
        if not lock.held_by_us():
            return under_lock(argv, a.lock_wait, "harness warm")
        return warm(a.homes, a.app)
    # run: the lock is taken per spec file, so another session can have the emulator between two of them
    only = a.only or None
    if lock.held_by_us():
        for f in a.specs:
            run_batch(load_spec(f), only)
        return 0
    for f in a.specs:
        load_spec(f)                                  # a spec that does not parse fails before anything boots
    code = 0
    for f in a.specs:
        print(f"=== {f} {time.strftime('%H:%M:%S')}", flush=True)
        rc = under_lock(["run", str(f)] + (["--only", *only] if only else []), a.lock_wait, f"harness run {f.name}")
        code = code or rc
    print(f"=== done {time.strftime('%H:%M:%S')}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
