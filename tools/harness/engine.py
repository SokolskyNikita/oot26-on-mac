"""One run: boot Lichii, load the save, hold or measure, stop; and a batch of runs."""
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "tools/speckcheck"))   # speckhunt, whitecount
import lock  # noqa: E402
import session  # noqa: E402
import metalcache  # noqa: E402
import runplan  # noqa: E402
import debug_server as dbg  # noqa: E402
import games  # noqa: E402
import drive_debug_server  # noqa: E402
import drive_sloperina  # noqa: E402
import roots  # noqa: E402
import measure  # noqa: E402
from debug_server import call  # noqa: E402
from frameclock import HOOK, build_hook, count, hook, tmark  # noqa: E402
import ports  # noqa: E402
from link_actor import find_link, pos  # noqa: E402
from measure import stats  # noqa: E402
from roots import CONFIG, DEFAULT_APP, GAME, HERE, JSDBG, run_home, set_cfg, tool_binds_restore, tool_binds_set, use_home  # noqa: E402
from saves import LOAD_SLOT, library_save, resolve_save, save_library, stage_save  # noqa: E402


_boot_cache0 = {}


def boot_progress(t0, rd, cache):
    """Title text while no frame has arrived: shader compile progress. cache is the Metal cache of the app that is
    booting (metalcache.cache_dir): a cold one grows as MoltenVK recompiles the pipeline file one library at a
    time; warm boots barely touch it."""
    size = metalcache.data_size(cache)
    base = _boot_cache0.setdefault(str(rd), size)
    parts = [f"booting {time.time() - t0:.0f} s"]
    if size - base > 1 << 20:
        parts.append(f"compiling shaders: Metal cache +{(size - base) >> 20} MB")
    try:
        parts += metalcache.progress_text((rd / "stderr.log").read_bytes()[-4096:].decode(errors="replace"))
    except OSError:
        pass
    return " \u00b7 ".join(parts)


def snap(rd, name, height=540):
    """A debug-server screenshot, kept in the run folder as NAME.png."""
    src = call("screenshot", height=height, save=True)["path"]
    dst = rd / f"{name}.png"; dst.write_bytes(Path(src).read_bytes())
    return dst


def failure_dump(rd, res):
    """What the screen and the log showed when a run went wrong."""
    try:
        snap(rd, "fail")
    except Exception as e:
        res["fail_shot"] = str(e)
    try:
        res["fail_status"] = call("status", timeout=10)
        res["fail_log"] = call("log_tail", limit=40, timeout=10).get("lines")
    except Exception as e:
        res["fail_server"] = str(e)


# The game's UI manager (sloperinaGZ's slot; Kabosune's docs/sloperina-findings.md, https://github.com/Kabosune/oot-remake-modding): a list of open UI screens. Which
# slots are set tells the screens apart (mapped live 2026-11-17; ui_signature() prints them):
#   title: 31 34 40 47 53 54 59 61   Load list: + 35 36   a save's Load dialog: + 38
#   loading: 55 (35/36/38 gone)      in game: the HUD screens (slot 0 among them) and no 55
# Those are game 1.1.1's. 1.0.0 has one screen fewer from slot 39 up (title: 31 34 39 46 52 53 58; loading: 54;
# mapped live 2026-12-15); the Load list, the dialog and the HUD have the same slots. The slot of the loading
# screen and the UI manager's own address are games.py's, per build.
# The Load list's cursor (0 = top entry) is an int at +0x1520 of screen 36.
LIST, DIALOG, HUD, CURSOR_OFF = 36, 38, 0, 0x1520
GUEST_CRASH_LINES = ("Unhandled guest exception", "Cannot execute instruction at unmapped address")


def _u64s(a, n=1):
    return [int(x, 16) for x in call("read_memory", address=hex(a), size=8 * n, **{"as": "u64"})["u64"]]


def ui_screens():
    """{slot: object} of the open UI screens."""
    ui = _u64s(_u64s(dbg.MAIN + games.build["ui_mgr"])[0])[0]; cnt, arr = _u64s(ui + 8, 2)
    return {i: e for i, e in enumerate(_u64s(arr, cnt)) if e}


def ui_signature():
    """The UI state in one dict: the set slots of the UI manager's screen list (slot: vtable as an offset in
    main) and the scene's vtable. How the menu states above were told apart; `harness.py status` prints it."""
    scr = {i: _u64s(e)[0] - dbg.MAIN for i, e in ui_screens().items()}
    sm = _u64s(dbg.MAIN + games.build["scene_mgr"])[0]; cur = _u64s(sm + 0x1f0)[0]
    return {"game": games.version, "screens": {i: hex(v) for i, v in sorted(scr.items())},
            "scene": hex(_u64s(cur)[0] - dbg.MAIN) if cur else None}


def list_cursor(scr):
    return struct.unpack("<i", bytes.fromhex(call("read_memory", address=hex(scr[LIST] + CURSOR_OFF), size=4)["hex"]))[0]


LOAD_MAX_S = 150   # the menus and the load, from the title screen to Link in the game (spec key load_max_s)


def navigate_menus(drive, rd, res, save_index, spawn, limit_s=LOAD_MAX_S):
    """Title -> Load list -> entry save_index -> in game at spawn, decided from the game's own UI state in memory
    and Link's object, never from the picture."""
    press = lambda b: drive.seq([{"buttons": [b], "frames": 4}, {"frames": 8}])
    t0 = time.time(); trace = []; confirmed = False
    note = lambda st: trace.append((round(time.time() - t0, 1), st)) if not trace or trace[-1][1] != st else None
    while time.time() - t0 < limit_s:
        try:
            scr = ui_screens()
        except Exception as e:
            note(f"ui unreadable: {e}"); time.sleep(0.5); continue
        if HUD in scr and games.build["loading"] not in scr:
            note("in game"); tmark(res, "in_game")
            actor = find_link()
            if not actor:
                raise RuntimeError("stuck: in game but Link's object not found")
            p = pos(actor); res["spawn_pos"] = p
            if spawn and (abs(p[0] - spawn[0]) > 0.5 or abs(p[2] - spawn[2]) > 0.5):
                raise RuntimeError(f"wrong save loaded: Link at {p}, expected {spawn} (expect_spawn; null skips the check)")
            res["menu_trace"] = trace; res["menu_s"] = round(time.time() - t0, 1)
            return actor
        if games.build["loading"] in scr:
            note("loading"); tmark(res, "loading")
        elif DIALOG in scr:
            note("dialog"); press("A"); confirmed = True
        elif LIST in scr:
            c = list_cursor(scr); note(f"load list, cursor {c}")
            press("Down" if c < save_index else "Up" if c > save_index else "A")
        elif not confirmed:
            note("title"); press("A")
        time.sleep(0.2)
    res["menu_trace"] = trace
    raise RuntimeError(f"stuck: not in game after {limit_s}s; last states {trace[-4:]}")


def one_run(spec, out, attempt="1/1"):
    """One run; with "cold_metal_cache": true, from an empty Metal shader cache (the app's own one held aside under
    the emulator lock and put back afterwards, also on errors). Waits first for this project's builds to finish, unless
    the spec says "build_wait": false (for runs judged by picture or log, not by frame times)."""
    if spec.get("build_wait", True):
        w = wait_for_builds(spec["label"])
    else:
        w = 0
        if my_builds():
            print(f"{spec['label']}: builds {my_builds()} are running; not waiting (build_wait false), "
                  "frame times will be skewed", flush=True)
    if w > 0:
        print(f"{spec['label']}: waited {w} s for builds", flush=True)
    # A library save: it becomes the game's only save (and stays so after the run; what the run saved is lost
    # with the next run).
    lib = library_save(spec.get("save", CONFIG["save"]))
    if lib and runplan.profile(spec) != "boot":       # a boot-only run loads nothing: the save folder stays as it is
        stage_save(run_home(spec), lib[0])
    return _cold_or_warm(spec, out, attempt)


def _cold_or_warm(spec, out, attempt):
    if not spec.get("cold_metal_cache"):
        return _one_run(spec, out, attempt)
    cache = metalcache.cache_dir(Path(spec.get("app", DEFAULT_APP)))   # the cache of the app this run boots
    hold = cache.with_name("com.apple.metal.real-hold")
    if hold.exists():
        raise SystemExit(f"{hold} exists: a previous cold run did not put the real cache back; restore it first")
    had = cache.exists()                              # an app that never ran has none: already cold
    if had:
        cache.rename(hold)
    try:
        return _one_run(spec, out, attempt)
    finally:
        if had:
            if cache.exists():
                shutil.rmtree(cache)
            hold.rename(cache)


BUILD_PATTERN = "[n]inja (-j [0-9]+ )?(lichii|eden-cli)$"


def my_builds():
    """This project's Lichii builds: the ninja that `cmake --build … --target lichii` starts, from build.sh
    ("ninja lichii", "ninja eden-cli") or build-variants/prebuild-variants.sh ("ninja -j 6 lichii"). MoltenVK
    builds (a bare "ninja") are not told apart from other projects' and are not counted."""
    out = subprocess.run(["pgrep", "-f", BUILD_PATTERN], capture_output=True, text=True).stdout.split()
    return [p for p in out if p.isdigit()]


def wait_for_builds(label):
    """Builds go first: no run starts while one of this project's variant builds is compiling (it would load every core
    and skew the numbers). Other sessions' builds don't count."""
    waited = time.time(); said = False
    while my_builds():
        if not said:
            print(f"{label}: waiting for builds {my_builds()}", flush=True); said = True
        time.sleep(10)
    return round(time.time() - waited, 1)


def boot(r):
    """Launch to the title screen: wait for frames, read main's address. A "boot" run ends here."""
    rd, res, proc, alive, title, cache = r.rd, r.res, r.proc, r.alive, r.title, r.cache
    r.t0 = t0 = time.time(); tmark(res, "start")
    # title screen: wait for ~900 presents
    last_n, last_t = -1, time.time()
    busy = []                                     # (time, process CPU %) while no frame arrives
    last_size, last_grow_t = -1, time.time()      # log + stderr size: progress while no frame arrives
    while count() < 300:
        if not alive():
            raise RuntimeError("lichii died during boot")
        title(boot_progress(t0, rd, cache))              # from the start: a cold boot shows no frames for minutes
        if "speed_limit_off" not in res:
            try:                                  # unlimited from the first moment the server answers (~1 s)
                res["speed_limit_off"] = call("speed_limit", on=False, timeout=2)
            except Exception:
                pass
        n = count()
        # Lichii's own CPU plus Apple's Metal compiler service: a cold boot compiles shaders there, while
        # Lichii itself idles at ~2% waiting for it.
        out = subprocess.run(["ps", "-axo", "pid=,%cpu=,comm="], capture_output=True, text=True).stdout
        cpu = sum(float(l.split()[1]) for l in out.splitlines()
                  if len(l.split()) >= 3 and (l.split()[0] == str(proc.pid) or "MTLCompilerService" in l))
        if n != last_n:
            last_n, last_t, busy = n, time.time(), []
        else:
            busy.append(cpu)
        stalled = time.time() - last_t
        # Progress without frames: a cold boot's shader compiles keep Lichii's log and stderr growing.
        grown = sum(f.stat().st_size for f in (roots.LOG, rd / "stderr.log") if f.exists())
        grown += metalcache.data_size(cache)      # a cold compile can be silent for minutes; the cache grows
        if grown != last_size:
            last_size, last_grow_t = grown, time.time()
        quiet = time.time() - max(last_t, last_grow_t)
        # Hung: no frame for 20 s with Lichii and the Metal compiler nearly idle (seen in the intro video and
        # loading pipelines); or no frame and no log output for 180 s however busy the compiler is; or an hour in
        # all. A cold Metal cache makes MoltenVK recompile the whole Vulkan pipeline cache one library at a
        # time at boot (one MTLCompilerService at 100%, tens of minutes), with stderr still growing.
        if (stalled > 20 and sum(busy[-20:]) / max(1, len(busy[-20:])) < 20) or quiet > 180 or stalled > 3600:
            subprocess.run(["sample", str(proc.pid), "3", "-file", str(rd / "hang-sample.txt")],
                           capture_output=True, timeout=60)
            raise RuntimeError(f"hung: no frame for {stalled:.0f} s (no log output for {quiet:.0f} s) during "
                               f"boot at frame {n}, CPU {sum(busy[-20:]) / max(1, len(busy[-20:])):.0f}%")
        time.sleep(1)
    res["boot_s"] = round(time.time() - t0, 1); title("menus"); tmark(res, "boot_done")
    m = re.search(r"Module main loaded at (0x[0-9a-f]+)", roots.LOG.read_text(errors="replace"))
    if not m:
        raise RuntimeError("main's load address is not in the log")
    dbg.MAIN = int(m.group(1), 16); res["main_base"] = m.group(1)   # ASLR: differs every boot
    # Which version booted decides where the UI and Link are read (games.py). A spec that names one is held to it.
    booted = games.of_log(roots.LOG.read_text(errors="replace"))
    want = r.spec.get("game")
    if not booted:                                  # a Lichii that does not log main's build id: go by the config
        booted = want or games.of_config(roots.CFG.read_text().splitlines())
        res["game_from"] = "config (the log names no known build)"
    if want and want != booted:
        raise RuntimeError(f"game {booted} booted, the spec asks for {want}"
                           + (": the dump holds no base game the loader can boot alone, or this Lichii lacks the "
                              "update switch (Lichii PR #2672)" if want == "1.0.0" else ""))
    games.use(booted); res["game"] = booted
    if r.prof == "boot":                            # the title screen is up: every cached shader is built
        res["t_load_done"] = time.time()
        raise ProfileDone()


def start_boot_script(r):
    """With "boot_script": a sloperinaGZ remote-control script sent once the title screen is up, before the load
    menus, so that its lines count game frames from before the save loads (`wait until control`, then `pause`,
    stops the game on the first frame Link can move). The menus must then go through the debug server ("driver":
    "dbg"), which leaves the script file to it. Its answers go in result.json under "boot_script"."""
    import threading
    spec, res = r.spec, r.res
    if r.drive is not drive_debug_server:               # runplan.check refuses the spec; this is the last guard
        raise RuntimeError('boot_script needs "driver": "dbg" (the menus then do not use the script file)')
    remote = session.find_remote([spec.get("plugin")])
    sd = r.h.dirs["data"] / "sdmc"
    if not remote or not (sd / "sloperinaGZ").is_dir():
        raise RuntimeError(f"boot_script needs sloperinaGZ in {sd} and its remote.py")
    res["boot_script"] = {"lines": list(spec["boot_script"])}

    def go():
        try:
            results, ended = remote.send(sd, list(spec["boot_script"]), spec.get("load_max_s", LOAD_MAX_S) + 60,
                                         show=lambda s: None)
            res["boot_script"].update(ended=ended, results=[t for _, t in results])
        except Exception as e:                  # reported by load() after the menus
            res["boot_script"]["error"] = repr(e)
    t = threading.Thread(target=go, daemon=True); t.start()
    return t


def load(r):
    """The menus and the save: Link stands in the game when this returns (r.actor)."""
    spec, rd, res, title, drive = r.spec, r.rd, r.res, r.title, r.drive
    save = spec.get("save", CONFIG["save"]); spawn = spec.get("expect_spawn", CONFIG.get("expect_spawn"))
    fixed = spec.get("save_index", CONFIG.get("save_index"))
    lib = library_save(save)
    if lib:                                   # staged by one_run: the only entry in the Load list
        idx = 0; spawn = spec.get("expect_spawn", lib[1].get("expect_spawn"))
        res["save"] = {"name": save, "library": str(lib[0]), "slot": LOAD_SLOT, "list_index": 0,
                       "maps": lib[1].get("maps")}
    elif fixed is not None:                   # fallback: a fixed Load-list position (0 = newest)
        idx = int(fixed); res["save"] = {"list_index": idx, "by": "save_index"}
    else:
        idx, slot, maps = resolve_save(save); res["save"] = {"name": save, "slot": slot, "list_index": idx}
    # Unlimited speed through menus and the load: 120 fps (the display's vsync cap) instead of 60, a few
    # seconds less per run. Restored before anything is measured.
    if "speed_limit_off" not in res:
        res["speed_limit_off"] = call("speed_limit", on=False)
    script = start_boot_script(r) if spec.get("boot_script") else None
    r.actor = actor = navigate_menus(drive, rd, res, idx, spawn, limit_s=spec.get("load_max_s", LOAD_MAX_S))
    if script:
        script.join(spec.get("load_max_s", LOAD_MAX_S))
        if script.is_alive() or not res["boot_script"].get("ended"):
            raise RuntimeError(f"boot_script did not end after the load: {res['boot_script']}")
    call("speed_limit", on=True)
    res["spawn_pos"] = pos(actor)
    if spec.get("resave"):
        # Save again at once, with Link still at the spawn point: the Load list is newest first, so this
        # puts the save back on top. Plus opens the pause menu (Items tab), R moves to System where Save
        # is the first entry, A opens the Save dialog with Cancel selected, Up selects Save, A confirms
        # (it overwrites the slot that was loaded), B closes the menu. Checked through the slot's file.
        cap = roots.HOME.save_dir() / res["save"].get("slot", "") / "caption.sav"
        before = cap.stat().st_mtime if cap.is_file() else None
        step = lambda b, wait: drive.seq([{"buttons": [b], "frames": 4}, {"frames": wait}])
        title("saving again")
        for b, wait in (("Plus", 60), ("R", 40), ("A", 60), ("Up", 30), ("A", 150), ("B", 60)):
            step(b, wait)
        res["resave"] = {"slot": res["save"].get("slot"), "file_changed": bool(cap.is_file() and cap.stat().st_mtime != before),
                         "pos_after": pos(actor)}
        if not res["resave"]["file_changed"]:
            raise RuntimeError(f"resave: {cap} did not change")


class Stall:
    """Whether a held game has stopped presenting frames: the frame hook's count has not moved for `limit` seconds
    while the debug server says the emulator is not paused. A limit of 0 turns the check off (a spec's
    "stall_s": 0, for a hold that stops the guest on purpose, such as breakpoint work)."""

    def __init__(self, limit, count=None, paused=None, now=time.time):
        self.limit, self.now = limit, now
        self.count = count or globals()["count"]
        self.paused = paused or self._paused
        self.last, self.since = None, now()

    @staticmethod
    def _paused():
        try:
            return bool(dbg.call("status", timeout=5).get("paused"))
        except Exception:                      # noqa: BLE001  (a debug server that does not answer is not a pause)
            return False

    def hung(self):
        if self.limit <= 0:
            return False
        n = self.count()
        if n >= 0 and n != self.last:          # -1: the hook did not answer, which is no frame either
            self.last, self.since = n, self.now()
            return False
        if self.now() - self.since < self.limit:
            return False
        if self.paused():
            self.since = self.now()
            return False
        return True

    @staticmethod
    def kill(proc, rd):
        """Save the hung Lichii's thread stacks beside the run (macOS `sample`), then kill it. Returns the file."""
        out = rd / "hung-stacks.txt"
        try:
            subprocess.run(["sample", str(proc.pid), "2", "-file", str(out)], capture_output=True, timeout=40)
        except Exception:                      # noqa: BLE001  (the kill matters more than the stacks)
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=10)
        except Exception:                      # noqa: BLE001
            pass
        return str(out) if out.exists() else None


def hold(r):
    """With "hold": keep the game up for clients until it is released (session.py)."""
    spec, rd, proc, alive, title, h, attempt = r.spec, r.rd, r.proc, r.alive, r.title, r.h, r.attempt
    actor, t0 = r.actor, r.t0
    if spec.get("hold"):
        # Right after the load, before Link moves: keep the game running for clients while the session file
        # exists (session.py; at most hold_max_s seconds). The file gives main's address and Link's object,
        # which debug_server.py needs, the SD card folder for sloperinaGZ's remote control, and this Lichii and the
        # attempt ("2/3 retry" after a crash), so a client can tell that the game it drives was restarted;
        # if Lichii dies while held, the file beside it ending in .died says so at once.
        sd = h.dirs["data"] / "sdmc"
        held = {"main": hex(dbg.MAIN), "actor": hex(actor), "run": str(rd), "lichii_pid": proc.pid,
                "game": games.version,
                "attempt": attempt, "label": spec["label"], "home": str(h.root) if h.root else None,
                "sd": str(sd) if (sd / "sloperinaGZ").is_dir() else None, "plugin": spec.get("plugin")}
        session.write(held)
        same = lambda: (session.read() or {}).get("lichii_pid") == proc.pid
        title("held"); print(f"{spec['label']}: held, main {dbg.MAIN:#x}; `harness.py release` to go on", flush=True)
        t_hold = time.time()
        stall = Stall(float(spec.get("stall_s", 30)))
        hung = None
        while same() and alive() and time.time() - t_hold < float(spec.get("hold_max_s", 900)):
            if stall.hung():
                # No frame for stall_s seconds and the emulator is not paused: it is hung (a deadlock in Lichii
                # looks like this). Keep its threads' stacks, then kill it; the run then ends as a death while
                # held, so the batch boots the game again.
                hung = stall.kill(proc, rd)
                print(f"{spec['label']}: no new frame for {stall.limit:g} s at frame {stall.last}: Lichii "
                      f"{proc.pid} is hung; stacks in {hung}; killed", flush=True)
                break
            lock.renew_lock(spec.get("lock_minutes"))   # a held game that presents frames is progress
            time.sleep(1)
        if not alive():
            reports = sorted(Path.home().glob("Library/Logs/DiagnosticReports/lichii*.ips"),
                             key=lambda f: f.stat().st_mtime)
            report = next((str(f) for f in reversed(reports) if f.stat().st_mtime >= t0 - 5), None)
            session.died({"lichii_pid": proc.pid, "attempt": attempt, "held_s":
                          round(time.time() - t_hold, 1), "crash_report": None if hung else report,
                          "hung": bool(hung), "stacks": hung})
            if not hung:
                print(f"{spec['label']}: Lichii {proc.pid} died while held; crash report {report}", flush=True)
        if same():                            # the time ran out, or Lichii died: the hold is over
            session.clear()
        if alive() and spec.get("after_hold") == "stop":
            # a manual session: nothing after the hold is wanted (the walk would use a Link that may be gone)
            raise HoldDone()


def finish(r):
    """Always: stop Lichii, keep its log, put the config and the practice tool's settings back."""
    spec, rd, res, proc, alive, h, app, jsdbg, mc_before = (
        r.spec, r.rd, r.res, r.proc, r.alive, r.h, r.app, r.jsdbg, r.mc_before)
    t0 = r.t0
    if alive():                               # first of all: nothing below may leave a Lichii running
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()
    if (session.read() or {}).get("lichii_pid") == proc.pid:    # stopped while held
        session.clear()
    if jsdbg and jsdbg.poll() is None:
        jsdbg.kill()
    time.sleep(1)
    if roots.LOG.exists():
        (rd / "eden_log.txt").write_bytes(roots.LOG.read_bytes())
        # Whether this boot built the pipeline file's pipelines, or skipped them after an interrupted boot
        res["pipeline_boot"] = metalcache.pipeline_boot(roots.LOG.read_text(errors="replace"))
    roots.CFG.write_text(roots.MASTER.read_text())
    tool_binds_restore(h)
    # Cold or warm, measured: what Metal's compiler was asked to build for this Lichii, during boot and load
    # and over the whole run, and whether the cache's stamp changed (metalcache.py).
    t_end = time.time(); t_loaded = res.pop("t_load_done", t_end)
    mc = res["metal_cache"]
    try:
        mc["after"] = metalcache.snapshot(app)
        mc["compile_requests_boot_load"] = metalcache.compile_requests(proc.pid, t0, t_loaded)
        mc["compile_requests_run"] = metalcache.compile_requests(proc.pid, t0, t_end)
        v = metalcache.verdict(mc_before, mc["after"], mc["compile_requests_boot_load"],
                               bool(spec.get("cold_metal_cache")))
        res["cold"], res["cold_reasons"] = v["cold"], v["reasons"]
    except Exception as e:                        # never lose a run's result over this
        mc["error"] = str(e)


def _one_run(spec, out, attempt="1/1"):
    rd = out / spec["label"]; rd.mkdir(parents=True, exist_ok=True)
    for f in rd.glob("frames.bin"):
        f.unlink()
    if not spec.get("server", True):
        raise SystemExit("server-off runs are not supported: without the debug server the menus can only be driven "
                         "blind, which is not reliable (2026-11-17)")
    h = run_home(spec); use_home(h); h.check()
    drive = pick_driver(spec, h)                      # how the run presses buttons (drive_sloperina.py, drive_debug_server.py)
    lldb_py = None
    if spec.get("jsdbg"):                             # the lldb logger needs lldb's Python module: before Lichii starts
        try:
            lldb_py = subprocess.run(["lldb", "-P"], capture_output=True, text=True).stdout.strip()
        except OSError as e:
            raise SystemExit(f"{spec['label']}: \"jsdbg\" needs lldb (the Xcode command line tools): {e}")
        if not lldb_py:
            raise SystemExit(f"{spec['label']}: \"jsdbg\": `lldb -P` named no Python module folder")
    env = dict(os.environ)
    env.update(h.env())                               # a private data root, when the run has one
    # The ports this boot listens on: the usual ones unless something still holds them (a Lichii stuck exiting keeps
    # its ports until the Mac restarts and cannot be killed), then the next free ones. Every client reads ports.py.
    boot_ports, port_notes = ports.pick()
    for note in port_notes:
        print(f"{spec['label']}: {note}", flush=True)
    env.update({"MVK_P60_NO_APPNAP": "1", "VERIFY_DIR": str(rd), "VERIFY_PORT": str(boot_ports["hook"]),
                "DYLD_INSERT_LIBRARIES": str(HOOK)})
    if not spec.get("front"):                         # Lichii stays behind the app the person is working in
        env["VERIFY_NO_ACTIVATE"] = "1"
    env.update({"EDEN_NX2_DEBUG_SERVER": f"127.0.0.1:{boot_ports['debug']}", "EDEN_NX2_DEBUG_DIR": str(rd / "dumps")})
    env.update({k: str(v).replace("{rd}", str(rd)) for k, v in spec.get("env", {}).items()})
    if spec.get("variants"):
        env["EDEN_NX2_HVF_CTL"] = str(rd / "hvf_ctl.txt")
    app = Path(spec.get("app", DEFAULT_APP))
    res = {"label": spec["label"], "spec": spec, "loadavg_before": os.getloadavg(), "marks": {},
           "driver": drive.NAME}
    # The Metal cache of the app that boots, and whether this boot is already known to be cold (see metalcache.py).
    cache = metalcache.cache_dir(app)
    mc_before = metalcache.snapshot(app)
    cold_note = metalcache.expect_cold(mc_before, bool(spec.get("cold_metal_cache")))
    res["metal_cache"] = {"macos_build": metalcache.macos_build(), "before": mc_before}
    if cold_note:
        print(f"{spec['label']}: COLD boot expected: {cold_note}", flush=True)
    if h.root:
        res["home"] = str(h.root)
    old_log_ino = roots.LOG.stat().st_ino if roots.LOG.exists() else None
    session_name = CONFIG.get("session_name", "emu-options")
    desc = (spec.get("desc") or f"Check frame time at the spawn with {spec['label']}")[:120]
    # Every step reported is a sign of progress: it renews the lock's lease (30 minutes, or the spec's "lock_minutes",
    # 5 to 90), so a run that hangs gives the emulator up after that long instead of holding it for ever.
    cold_tag = f" \u00b7 COLD: {cold_note}" if cold_note else ""
    title = lambda step: (lock.renew_lock(spec.get("lock_minutes")),
                          hook(f"title {session_name} \u00b7 {spec['label']} \u00b7 {attempt} \u00b7 {step}{cold_tag} \u2016 {desc}"))
    mark = lambda name: (res["marks"].__setitem__(name, count()), title(name), tmark(res, name))
    # The shared files change last, and from here on finish() puts them back: the config, the practice tool's binds.
    try:
        set_cfg(spec.get("cfg", {}), spec.get("game"))
        tool_binds_set(h, {**({"remote_control": 1} if drive.NAME == "sloperina" else {}), **(spec.get("tool") or {})})
        with open(rd / "stderr.log", "wb") as err:
            proc = subprocess.Popen([str(app / "Contents/MacOS/lichii"), *spec.get("args", []), str(GAME)], env=env,
                                    stdout=err, stderr=subprocess.STDOUT, start_new_session=True)
    except BaseException:
        roots.CFG.write_text(roots.MASTER.read_text()); tool_binds_restore(h)
        raise
    alive = lambda: proc.poll() is None
    r = types.SimpleNamespace(spec=spec, rd=rd, res=res, proc=proc, alive=alive, title=title, mark=mark, h=h, app=app,
                              cache=cache, attempt=attempt, drive=drive, jsdbg=None, mc_before=mc_before,
                              t0=time.time(), actor=None, prof=runplan.profile(spec))
    try:
        lock.set_lock_lichii(proc.pid)   # so that whoever takes the lock over can stop this Lichii
        if spec.get("jsdbg"):
            # Attach only once the guest is held for the debugger: a continue sent before that is lost and the guest
            # then waits forever (seen 2026-11-17: attach at 2.87 s, process held at 2.94 s).
            t_wait = time.time()
            while time.time() - t_wait < 120 and proc.poll() is None:
                if roots.LOG.exists() and roots.LOG.stat().st_ino != old_log_ino and \
                        "suspending guest process until a debugger" in roots.LOG.read_text(errors="replace"):
                    break
                time.sleep(0.2)
            # Lichii with use_gdbstub waits at boot for a debugger: attach JSDBG/bp_logger.py (lldb), which then
            # continues it. "arm" also sets its per-frame breakpoints once the game has settled (measure.py).
            for stale in ("jsdbg.cmd", "jsdbg.int"):  # command files a previous logger never took
                (JSDBG / stale).unlink(missing_ok=True)
            r.jsdbg = subprocess.Popen(["/usr/bin/python3", str(JSDBG / "bp_logger.py"), str(rd / "jsdbg.log")], cwd=JSDBG,
                                       env=dict(os.environ, PYTHONPATH=lldb_py), stdout=open(rd / "jsdbg.out", "wb"),
                                       stderr=subprocess.STDOUT, start_new_session=True)
        boot(r)
        load(r)
        hold(r)
        res["load_s"] = round(time.time() - r.t0, 1); tmark(res, "load_done"); res["t_load_done"] = time.time()
        measure.after_load(r)
        title("done"); res["outcome"] = "completed"
    except HoldDone:
        title("done"); res["outcome"] = "completed (held, then stopped)"
    except ProfileDone:
        title("done"); res["outcome"] = "completed"
    except Exception as e:
        res["outcome"] = "killed externally" if not alive() else f"error: {e}"
        if alive():
            failure_dump(rd, res)
    finally:
        finish(r)
    fb = rd / "frames.bin"
    ts = list(struct.unpack(f"<{fb.stat().st_size // 8}Q", fb.read_bytes())) if fb.exists() else []
    m = res["marks"]
    for a, b in res.get("phases") or [("stand1", "walk"), ("walk", "stand2"), ("stand2", "end")]:
        if m.get(a, -1) >= 0 and m.get(b, -1) > m[a]:
            res[a] = stats(ts[m[a]:m[b] + 1])
    log_path = rd / "eden_log.txt"
    # The guest's own crash: the Hypervisor backend logs "Unhandled guest exception", the dynarmic JIT
    # "Cannot execute instruction at unmapped address" (a jump into nothing, KNOWN-ISSUES KI-2).
    if res["outcome"] != "completed" and log_path.exists() and \
            any(t in log_path.read_text(errors="replace") for t in GUEST_CRASH_LINES):
        res["outcome"] = "error: guest crashed (" + res["outcome"].removeprefix("error: ")[:73] + ")"
    res["loadavg_after"] = os.getloadavg()
    (rd / "result.json").write_text(json.dumps(res, indent=1))
    return res


class HoldDone(Exception):
    """A held run with "after_hold": "stop" ends when the hold does."""


class ProfileDone(Exception):
    """A run with "profile": "boot" ends at the title screen."""


def print_paths(h, spec=None):
    """What a run with data root h would read and write; launches nothing."""
    out = {"home": str(h.root) if h.root else None, "env": h.env(), "config": str(h.cfg), "master": str(h.master),
           "master_exists": h.master.exists(), "log": str(h.log), "save_dir": str(h.save_dir()),
           "save_library (shared by every root)": str(save_library()),
           "metal_cache (macOS's, one per bundle id, shared by every root)":
           str(metalcache.cache_dir(Path((spec or [{}])[0].get("app", DEFAULT_APP)))), "hook": str(HOOK), "game": str(GAME),
           "app_default": str(DEFAULT_APP)}
    if h.root:
        inside = [str(v) for k, v in out.items() if k in ("config", "master", "log", "save_dir")] + list(h.env().values())
        out["all_inside_root"] = all(Path(x) == h.root or h.root in Path(x).parents for x in inside)
        out["real_paths_in_config"] = h.real_paths_in(h.cfg) + h.real_paths_in(h.master)
    if spec:
        out["runs"] = {s["label"]: {"home": str(run_home(s).root) if run_home(s).root else None,
                                    "app": str(s.get("app", DEFAULT_APP)), "save": s.get("save", CONFIG["save"]),
                                    "library_save": bool(library_save(s.get("save", CONFIG["save"])))} for s in spec}
    print(json.dumps(out, indent=1))


def preflight(spec):
    """Everything a batch needs, checked before the first boot."""
    if GAME is None:
        raise SystemExit("no dump of the game: set OOT26_DUMP to your .nup file, or put *0400486024DEC000*.nup in "
                         "dump/ in this repository or beside it")
    build_hook()
    bad = [f"{s.get('label', '?')}: {e}" for s in spec for e in runplan.check(s)]
    if bad:
        raise SystemExit("spec refused (python3 runplan.py lists the keys and profiles):\n  " + "\n  ".join(bad))
    for s in spec:
        app = Path(s.get("app", DEFAULT_APP))
        if not (app / "Contents/MacOS/lichii").exists():
            raise SystemExit(f"{s['label']}: no app at {app}" + (" (build it with ./build.sh)" if app == DEFAULT_APP else ""))
        run_home(s).check(launching=False)
        if library_save(s.get("save", CONFIG["save"])) and s.get("resave"):
            raise SystemExit(f"{s['label']}: \"resave\" with library save {s.get('save', CONFIG['save'])!r}: the next "
                             "run replaces the save folder, so keep a save with `harness.py saves add` instead")
        if s.get("jsdbg") and not (JSDBG / "bp_logger.py").exists():
            raise SystemExit(f"{s['label']}: \"jsdbg\" needs the lldb logger, and there is no bp_logger.py in {JSDBG}")


def warm(homes, app=None):
    """One boot-only run of each data root (none named: the real folders), so its shader caches are built outside
    any measurement. Called with the emulator lock held."""
    spec = []
    for home in homes or [None]:
        s = {"label": "warm-" + (Path(home).resolve().name if home else "real-folders"), "profile": "boot",
             "build_wait": False, "lock_minutes": 45,
             "desc": "Warm-up boot: build the shader caches, nothing measured | " + (str(home) if home else "the real folders")}
        if home:
            s["home"] = str(Path(home).expanduser().resolve())
        if app:
            s["app"] = str(Path(app).expanduser().resolve())
        spec.append(s)
    # A boot that follows an interrupted one builds no cached pipeline (Lichii's guard) and so warms nothing:
    # boot that root once more.
    again = [dict(s, label=s["label"] + "-again") for s, r in zip(spec, run_batch(spec, None))
             if (r.get("pipeline_boot") or {}).get("skipped")]
    if again:
        print("booting again: " + ", ".join(s["label"] for s in again) + " (the first boot built no pipelines)", flush=True)
        run_batch(again, None)
    return 0


def run_batch(spec, only):
    preflight([s for s in spec if not only or s["label"] in only])
    for s in spec:                                    # what each run will do, before the first boot
        if not only or s["label"] in only:
            print("plan:", runplan.text(s, CONFIG), flush=True)
    out = HERE / "runs" / time.strftime("ab-%Y%m%d-%H%M%S"); out.mkdir(parents=True)
    print("out", out, flush=True)
    # The window title counts the batch's runs: "3/9" is the third of nine (repeats included), "3/9 retry" its retry.
    total = sum(s.get("repeat", 1) for s in spec if not only or s["label"] in only)
    number = 0
    results = []
    for s in spec:
        if only and s["label"] not in only:
            continue
        for rep in range(s.get("repeat", 1)):
            s2 = dict(s, label=s["label"] + (f"-r{rep + 1}" if s.get("repeat", 1) > 1 else ""))
            number += 1
            att = f"{number}/{total}"
            r = one_run(s2, out, att)
            if r["outcome"] == "killed externally" or r["outcome"].startswith(("error: hung", "error: guest crashed")):
                print(f"{s2['label']}: {r['outcome']}, retrying", flush=True)
                r = one_run(s2, out, att + " retry")
            row = {k: r.get(k) for k in ("outcome", "boot_s", "load_s")}
            if r.get("footprint_mb") or r.get("rss_mb"):
                row["mem_mb"] = r.get("footprint_mb") or r.get("rss_mb")
            cp = [v for v in (r.get("clipped_pct") or {}).values() if v is not None]
            if cp:
                row["clipped_max"] = max(cp)
            if any(k.endswith("walk_stalled") for k in r):
                row["walk_stalled"] = True
            if r.get("blowout"):
                row["BLOWOUT"] = True
            if (r.get("pipeline_boot") or {}).get("skipped"):   # a fast boot that built nothing: the next one is slow
                row["PIPELINES NOT BUILT"] = "the boot before this one was interrupted; the next boot builds them"
            if r.get("cold"):                         # boot, load and stutter numbers are not a warm run's
                row["COLD"] = "; ".join(r["cold_reasons"])
            for a, _ in r.get("phases") or []:
                if r.get(a):
                    row[a] = f"{r[a]['p50']}/{r[a]['p90']}/{r[a].get('p95', '-')}/{r[a]['p99']}/{r[a]['max']}"
            if r.get("flicker"):
                row["flicker"] = {k: f"{v['total']}/{v['max']}" for k, v in r["flicker"].items() if k.startswith("thr")}
            print(s2["label"], json.dumps(row), "load", [round(x, 1) for x in r["loadavg_before"]], flush=True)
            results.append(r)
    return results


def pick_driver(spec, h):
    """The run's driver: the spec's "driver" ("sloperina" or "dbg"). Without one, a measured run (profile
    "measure") is driven through the debug server, as every measurement in this repository was: four pairs on
    2026-11-29 put the walk's p50 0.28 ms higher under scripts (wip/harness-one-command). Any other run uses
    sloperinaGZ's remote control when the data root has the plugin, its host client can be found and the spec does
    not switch remote control off; else the debug server."""
    want = spec.get("driver") or ("dbg" if runplan.profile(spec) == "measure" else None)
    sd = h.dirs["data"] / "sdmc"
    off = str((spec.get("tool") or {}).get("remote_control", 1)) == "0"
    remote = None
    if want != "dbg" and (sd / "sloperinaGZ").is_dir() and not off:
        remote = session.find_remote([spec.get("plugin")])
    if want == "sloperina" and not remote:
        raise SystemExit(f"{spec['label']}: \"driver\": \"sloperina\" needs sloperinaGZ in {sd}, remote control on and "
                         "its remote.py (a --plugin folder, or a clone at $SLOPERINA_REPO)")
    if not remote:
        return drive_debug_server
    folder = sd / "sloperinaGZ/remote"
    folder.mkdir(exist_ok=True)
    (folder / "cmd.txt").unlink(missing_ok=True)       # a script nobody took (a run that was killed)
    return drive_sloperina.Driver(sd, remote)
