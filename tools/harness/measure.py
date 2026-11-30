"""What a run measures once the save is loaded: settling, the timed walk and stand, the pictures and their scores."""
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "tools/speckcheck"))   # speckhunt, whitecount
from debug_server import call  # noqa: E402
from frameclock import count, hook, tmark, wait_frames  # noqa: E402
from link_actor import pos, steer_route  # noqa: E402
from roots import CONFIG, JSDBG  # noqa: E402
from saves import is_default_save  # noqa: E402


ROUTE = [{"left_stick": [0, 1], "frames": 240}, {"left_stick": [1, 0], "frames": 120},
         {"left_stick": [0, 1], "frames": 180}, {"frames": 60}]


CUBE_MAX = 50.0   # a clean lighting cube face stays under about 1.2; the bad boots of 2026-11-19 held 4,672-57,856


def cube_check(call, n):
    """Capture n frames in a row and return the largest value in any 128x128 format-21 render target. The capture
    folders are listed under "dirs" so a passing run can delete them (prune_cube_captures)."""
    worst = {"max": 0.0, "captures": 0, "targets": 0, "dirs": []}
    for _ in range(n):
        try:
            r = call("capture_frame", timeout=120, sampled=False)
            worst["dirs"].append(r["directory"])
            rows = [json.loads(l) for l in (Path(r["directory"]) / "manifest.jsonl").read_text().splitlines() if l]
        except Exception as e:   # a failed capture must not fail the run
            worst["error"] = str(e); break
        worst["captures"] += 1
        for row in rows:
            if (row.get("kind") == "pass" and row.get("width") == 128 and row.get("height") == 128
                    and str(row.get("format")) == "21" and row.get("max")):
                worst["targets"] += 1
                m = max(row["max"][:3])
                if m > worst["max"]:
                    worst.update(max=m, name=row.get("name"), directory=r["directory"])
    return worst


def prune_cube_captures(check, rd):
    """Delete the cube check's capture folders (about 1 GB a run) once the run has scored clean; only folders inside
    the run folder are touched. The verdict and the largest value stay in result.json."""
    freed = 0
    for d in check.pop("dirs", []):
        p = Path(d).resolve()
        if p.is_dir() and rd.resolve() in p.parents:
            freed += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p)
    check["captures_deleted_mib"] = freed >> 20


def clipped_pct(path):
    """Share of near-white pixels (luma >= 245, whole frame) in a screenshot, in %: blown-out frames (NaN/Inf through
    the HDR bloom) score 10-45 %, normal Kokiri and Gerudo frames 0-5 %. result.json's top-level "clipped_pct" (one
    value per run-*.png) is this one; picture["clipped_pct"] is picture_score.picture_metrics' (R, G and B >= 235, outside
    the HUD), which the corruption verdict uses."""
    try:
        from PIL import Image
        import numpy as np
        a = np.asarray(Image.open(path).convert("L").resize((320, 180)), dtype=np.float32)
        return round(float((a >= 245).mean()) * 100, 2)
    except Exception:
        return None


def stats(ts):
    d = [(b - a) / 1e6 for a, b in zip(ts, ts[1:])]
    if not d:
        return {}
    d.sort()
    q = lambda f: d[min(len(d) - 1, int(f * len(d)))]
    return {"frames": len(d), "mean": round(statistics.fmean(d), 2), "p50": round(q(0.5), 2), "p90": round(q(0.9), 2), "p95": round(q(0.95), 2),
            "p99": round(q(0.99), 2), "max": round(d[-1], 2), "over50": sum(x > 50 for x in d)}


BUILD_RE = re.compile(r"Runtime pipelines in the last|Bounded pipeline wait|Background prebuild|pipeline build failed")


class LogCursor:
    """Reads new eden_log lines through the debug server and counts pipeline builds in them."""
    def __init__(self):
        self.next = call("log_tail", limit=1)["next"]

    def builds(self):
        n = 0
        while True:
            r = call("log_tail", after=self.next, limit=5000)
            self.next = r["next"]; n += sum(bool(BUILD_RE.search(l)) for l in r["lines"])
            if not r.get("more"):
                return n


def settle(res, cur, quiet_s=10, max_s=90):
    """Wait until quiet_s seconds pass with no pipeline-build line in the log (the game is loaded by now)."""
    t0 = last = time.time(); total = 0
    while time.time() - last < quiet_s:
        if time.time() - t0 > max_s:
            res["settle_timeout"] = True
            break
        time.sleep(1)
        n = cur.builds()
        if n:
            total += n; last = time.time()
    res["settle_s"] = round(time.time() - t0, 1); res["settle_builds"] = total


FLICKER_ROI = (0.0, 0.55, 0.38, 1.0)   # x0, y0, x1, y1 as fractions: the grass left of Link at spawn


def flicker_burst(rd, n=40, thrs=(15, 40)):
    """n screenshots in a row while Link stands still; all are kept in flicker/. A pixel 'flickers' in frame i when
    it differs from both neighbours by more than thr grey levels while the neighbours agree with each other (within
    thr / 2): a one-frame flash, not smooth motion. Counted inside FLICKER_ROI, for each threshold."""
    from PIL import Image
    import numpy as np
    fdir = rd / "flicker"; fdir.mkdir(exist_ok=True)
    paths = []
    for i in range(n):
        src = Path(call("screenshot", height=540, save=True)["path"]); dst = fdir / f"f{i:02d}.png"
        dst.write_bytes(src.read_bytes()); paths.append(dst)
    fr = [np.asarray(Image.open(x).convert("L"), dtype=np.int16) for x in paths]
    h, w = fr[0].shape; x0, y0, x1, y1 = FLICKER_ROI
    roi = (slice(int(y0 * h), int(y1 * h)), slice(int(x0 * w), int(x1 * w)))
    out = {"frames": n, "roi": FLICKER_ROI}
    for thr in thrs:
        counts = []
        for i in range(1, n - 1):
            a, b, c = fr[i - 1][roi], fr[i][roi], fr[i + 1][roi]
            m = (np.abs(b - a) > thr) & (np.abs(b - c) > thr) & (np.abs(a - c) < thr // 2)
            counts.append(int(m.sum()))
        out[f"thr{thr}"] = {"per_frame": counts, "total": sum(counts), "max": max(counts), "p50": sorted(counts)[len(counts) // 2]}
    return out


def after_load(r):
    """Everything a run does once the save is loaded: settle, the spec's extras at the spawn, the timed phases
    (walk and stand, or the variants), the steps at the end of the walk, and the end picture's score."""
    spec, rd, res, proc, alive, title, mark, drive = r.spec, r.rd, r.res, r.proc, r.alive, r.title, r.mark, r.drive
    actor, prof = r.actor, r.prof
    title("settling"); cur = LogCursor(); settle(res, cur, quiet_s=spec.get("settle_s", 3)); tmark(res, "settled")
    if spec.get("jsdbg") == "arm":
        # bp_logger.py takes jsdbg.cmd only at a breakpoint stop, and there is none before "arm": the interrupt file
        # jsdbg.int is the one way in (one interrupt per boot, as tools/lldb/README.md says)
        (JSDBG / "jsdbg.int").write_text("arm\n"); res["jsdbg_armed"] = True
        wait_frames(60, alive)
    for k, sc in enumerate(spec.get("server_calls", [])):
        # debug-server tools after settle (capture_bundle, trace_record, ...): results kept in result.json
        title(f"server call {sc['method']}")
        t1 = time.time()
        try:
            out = call(sc["method"], timeout=sc.get("timeout", 400), **sc.get("params", {}))
        except Exception as e:
            out = {"error": str(e)}
        res.setdefault("server_calls", []).append({"method": sc["method"], "s": round(time.time() - t1, 1),
                                                   "result": out})
        cur.builds()
    if spec.get("server_calls"):
        # anything they set off (a JIT flush recompiles, a capture stalls) settles before measuring
        title("settling again"); r2 = {}; settle(r2, cur, quiet_s=spec.get("settle_s", 3))
        res["resettle_s"] = r2.get("settle_s")
        wait_frames(120, alive)
    if spec.get("capture"):
        # Lichii's frame dump of the next frame at spawn: every pass with its shaders, targets, sampled
        # textures and bound buffers (docs/nx2/debug-mcp.md, capture_frame)
        title("frame capture")
        res["capture"] = call("capture_frame", sampled=True, buffers=True, timeout_s=300, timeout=360)
        cur.builds()
    if spec.get("flicker"):
        # at spawn, before the timed phases; sloperinaGZ's watch box covers the grass, so hide it (R + D-right)
        title("flicker burst")
        chord = [{"buttons": ["R", "Right"], "frames": 6}, {"frames": 20}]
        drive.hotkey(chord)
        res["flicker"] = flicker_burst(rd, n=spec["flicker"])
        drive.hotkey(chord)
        cur.builds()
    res["builds"] = {}; res["phases"] = []
    P = int(spec.get("phase_frames", 300))
    route = [dict(st, frames=max(1, round(st["frames"] * P / 600))) for st in ROUTE]

    def measure(prefix=""):
        """stand P frames, walk the route (P frames), stand P frames; marks and builds under prefix."""
        ph = lambda name: f"{prefix}{name}"
        # Default since 2026-11-17 evening: walk as soon as the load has settled (builds quiet for 3 s), then
        # stand; "stand_first": true restores the old stand / walk / stand order.
        stand_first = spec.get("stand_first", False)
        if stand_first:
            mark(ph("stand1")); wait_frames(P // 2, alive); hook(f"shot {rd}/{prefix.strip('/') or 'run'}-stand1.png")
            wait_frames(P - P // 2, alive)
            res["builds"][ph("stand1")] = cur.builds()
        if spec.get("walk") == "waypoints" and spec.get("waypoint_start"):
            # Not measured: bring Link to the route's starting point first.
            res[ph("walk_approach")] = steer_route(drive, actor, [spec["waypoint_start"]],
                                                   radius=float(spec.get("waypoint_radius_m", 1.5)),
                                                   leg_frames=int(spec.get("waypoint_frames", 900)))
            hook(f"shot {rd}/{prefix.strip('/') or 'run'}-walkstart.png")
            cur.builds()
        mark(ph("walk"))
        start = pos(actor)
        if spec.get("walk") == "waypoints":
            res[ph("walk_call")] = steer_route(drive, actor, spec["waypoints"], radius=float(spec.get("waypoint_radius_m", 1.5)),
                                               leg_frames=int(spec.get("waypoint_frames", 900)))
            missed = [leg["to"] for leg in res[ph("walk_call")]["legs"] if not leg["arrived"]]
            if missed:
                print(f"{spec['label']}: route points not reached: {missed}", flush=True)
        elif spec.get("walk", "bounce") == "bounce":
            # Run forward in short chunks and read Link's position after each: when a chunk barely moves him
            # (a cliff, a wall), turn him round and keep pushing forward, so he runs back the way he came. Pulling
            # the left stick back doesn't rotate him (he backs away facing the wall), so the turn is two quarter
            # turns: left stick right (he turns to his right and runs that way), then a right-stick click
            # (StickR: the camera recentres behind him), twice. Keeps him moving for the whole phase.
            chunk = int(spec.get("bounce_chunk", 30)); done_f = 0; last = start
            tf = int(spec.get("turn_frames", 15))
            quarter = [{"left_stick": [1, 0], "frames": tf},
                       {"left_stick": [1, 0], "buttons": ["StickR"], "frames": 4}, {"frames": 6}]
            turn = quarter + quarter
            path = [[round(v, 2) for v in start]]; turns = []; leash_turns = []; leash_last = 0.0
            walk_c0 = count()
            while done_f < P:
                n = min(chunk, P - done_f)
                drive.seq([{"left_stick": [0, 1], "frames": n}], timeout_s=120, keep=True)
                # A script takes a few frames to arrive, with the stick held meanwhile: there the walk is counted
                # in presented frames, so it is P frames long with either driver.
                done_f = count() - walk_c0 if drive.NAME == "sloperina" else done_f + n
                here = pos(actor); path.append([round(v, 2) for v in here])
                if spec.get("walk_shots"):      # one screenshot per chunk: the walk as a film strip
                    wd = rd / f"{prefix.strip('/') or 'run'}-walk"; wd.mkdir(exist_ok=True)
                    hook(f"shot {wd}/f{len(path) - 2:03d}.png")     # from the window: what is on screen
                step = sum((x - y) ** 2 for x, y in zip(here, last)) ** 0.5; last = here
                # "leash_m": also turn round when Link is that far from where the walk began and still moving
                # away, so a long walk stays in the area instead of leaving the map (which loads another one
                # and autosaves).
                away = sum((x - y) ** 2 for x, y in zip(here, start)) ** 0.5
                leashed = bool(spec.get("leash_m")) and away > float(spec["leash_m"]) and away > leash_last
                leash_last = away
                if (step < float(spec.get("bounce_min_m", 0.3)) or leashed) and done_f < P:
                    drive.seq(turn, timeout_s=60); turns.append(done_f)
                    if leashed:
                        leash_turns.append(done_f); leash_last = float("inf")   # no second turn until he is nearer
                if away < float(spec.get("leash_m") or 0) * 0.8:
                    leash_last = 0.0
            drive.release()
            res[ph("walk_call")] = {"mode": "bounce", "chunk": chunk, "turns_at_frame": turns, "path": path,
                                    "leash_turns_at_frame": leash_turns,
                                    "max_from_start_m": round(max(sum((x - y) ** 2 for x, y in zip(pt, path[0])) ** 0.5
                                                                  for pt in path), 1)}
            # A walk that stands still measures nothing (Link in an NPC dialog, or stuck where a turn does
            # not free him): three chunks in a row without movement mark the run, and it says so.
            still = [sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 < float(spec.get("bounce_min_m", 0.3))
                     for a, b in zip(path, path[1:])]
            run = best = at = 0
            for i, st in enumerate(still):
                run = run + 1 if st else 0
                if run > best:
                    best, at = run, i - run + 1
            if best >= 3:
                res[ph("walk_stalled")] = {"chunks": best, "from_frame": at * chunk, "at": path[at]}
                print(f"{spec['label']}: WALK STALLED for {best} chunks from walk frame {at * chunk} at {path[at]}: "
                      f"its frame times from there are not a walk", flush=True)
            if spec.get("walk_shots"):
                import speckhunt, whitecount
                wd = rd / f"{prefix.strip('/') or 'run'}-walk"; time.sleep(0.5); shots = sorted(wd.glob("f*.png"))
                if shots:
                    speckhunt.record(wd, shots)             # sheet.png and burst.gif of the walk
                    res[ph("walk_white_pct")] = [round(float(whitecount.share(f)) * 100, 3) for f in shots]
        else:
            res[ph("walk_call")] = drive.seq(route, timeout_s=600)
        mark(ph("stand2")); res["builds"][ph("walk")] = cur.builds()
        hook(f"shot {rd}/{prefix.strip('/') or 'run'}-walkend.png")
        moved = sum((x - y) ** 2 for x, y in zip(pos(actor), start)) ** 0.5
        wc = res[ph("walk_call")]
        if isinstance(wc, dict) and wc.get("mode") in ("bounce", "waypoints"):   # it may end where it began: use the path
            moved = sum(sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 for a, b in zip(wc["path"], wc["path"][1:]))
        res[ph("walk_moved_m")] = round(moved, 2)
        if moved < 0.5:
            raise RuntimeError(f"stuck: the walk moved Link only {moved:.2f} m")
        polls = []; hz = spec.get("poll_hz", 0)
        if hz:
            end = count() + P
            while count() < end:
                polls.append(time.time()); pos(actor); time.sleep(max(0, 1 / hz - 0.0003))
            res[ph("poll_rate")] = round(len(polls) / (polls[-1] - polls[0]), 1)
        else:
            wait_frames(int(spec.get("stand_frames", P)), alive)    # a long walk needs no stand as long
        mark(ph("end")); res["builds"][ph("stand2")] = cur.builds()
        try:                                      # resident memory and its footprint (what Activity Monitor shows)
            rss = subprocess.run(["ps", "-o", "rss=", "-p", str(proc.pid)], capture_output=True, text=True).stdout.strip()
            res[ph("rss_mb")] = round(int(rss) / 1024) if rss else None
            fp = subprocess.run(["footprint", "-p", str(proc.pid)], capture_output=True, text=True, timeout=30).stdout
            m = re.search(r"Footprint:\s+([\d.]+)\s*([KMG]B)", fp)
            if m:
                res[ph("footprint_mb")] = round(float(m[1]) * {"KB": 1 / 1024, "MB": 1, "GB": 1024}[m[2]])
        except Exception:
            pass
        res[ph("end_pos")] = pos(actor)
        res["phases"] += [(ph(x), ph(y)) for x, y in ((("stand1", "walk"),) if stand_first else ()) + (("walk", "stand2"), ("stand2", "end"))]
        if not stand_first:
            hook(f"shot {rd}/{prefix.strip('/') or 'run'}-stand2.png")
        shots = {f.name: clipped_pct(f) for f in sorted(rd.glob(f"{prefix.strip('/') or 'run'}-*.png"))}
        res[ph("clipped_pct")] = shots
        vals = [v for v in shots.values() if v is not None]
        if vals and max(vals) > 8:
            res[ph("blowout")] = True

    variants = spec.get("variants")
    if prof == "load":                            # no walk, no stand: one picture of where the save loads
        wait_frames(60, alive); title("end"); hook(f"shot {rd}/run-end.png"); wait_frames(10, alive)
    elif not variants:
        measure()
    else:
        ctl = rd / "hvf_ctl.txt"
        # save Link's place at spawn (sloperinaGZ: R + D-up); each variant starts there (R + D-down)
        # sloperinaGZ wants R held before the D-pad
        chord = lambda d: drive.hotkey([{"buttons": ["R"], "frames": 4},
                                                        {"buttons": ["R", d], "frames": 6}, {"frames": 20}])
        chord("Up"); home = pos(actor)
        for i, v in enumerate(variants):
            ctl.write_text(v["ctl"] + "\n")
            spec_label = v["label"]; title(f"variant {spec_label}")
            if i:
                chord("Down"); wait_frames(10, alive)
                off = sum((a - b) ** 2 for a, b in zip(pos(actor), home)) ** 0.5
                res[f"{spec_label}/reset_off_m"] = round(off, 2)
                if off > 1.0:
                    raise RuntimeError(f"position reset failed before {spec_label}: {off:.1f} m from the start")
            wait_frames(60, alive)          # the watcher re-reads the file every 100 ms
            measure(prefix=f"{spec_label}/")
    if spec.get("at_end"):
        # steps run once Link has stopped where the walk ended (speckhunt.py): window bursts with the
        # white-pixel share, a sheet and a GIF; debug-server calls; shader-reject groups. "flicker" and
        # "capture" run at the spawn instead.
        import speckhunt
        speckhunt.at_end(spec["at_end"], rd, res, call, lambda n: wait_frames(n, alive), title,
                         pos=lambda: pos(actor))
    # Every run: score its end picture for corruption (picture_score.picture_metrics). "on_corrupt" (a spec key, off
    # unless set): steps (the same kinds as at_end) run only when it is corrupted, while the game is still up:
    # a GPU trace, a frame capture, whatever can be studied offline afterwards.
    try:
        import picture_score
        shot = rd / ("run-end.png" if prof == "load" else "run-stand2.png")
        if shot.is_file():
            res["picture"] = picture_score.picture_metrics(shot)
            # "end_white_max" (a spec key, or config.json's for runs of the default save): a lower limit on
            # clipped-white pixels than picture_metrics' 15 %, for scenes known to have none (the canopy
            # shards of KNOWN-ISSUES KI-29 score 2.6-2.8 % where a clean Kokiri Forest scene scores 0.0).
            limit = spec.get("end_white_max", CONFIG.get("end_white_max") if is_default_save(spec) else None)
            if limit is not None and res["picture"]["clipped_pct"] > float(limit):
                res["picture"].update(corrupt=True, over_end_white_max=float(limit))
            # "cube_check" (a spec key, or config.json's for runs of the default save): N frame captures in a
            # row, read for the 128x128 lighting cube the game redraws one face a frame. In a boot with the
            # canopy shards of KNOWN-ISSUES KI-29 a face holds values in the thousands where a clean boot stays
            # near 1, whichever way Link faces, so the end picture's view does not matter.
            n_cube = spec.get("cube_check", CONFIG.get("cube_check") if is_default_save(spec) else 0)
            if n_cube:
                title("cube check")
                res["cube_check"] = cube_check(call, int(n_cube))
                if res["cube_check"].get("max", 0) > CUBE_MAX:
                    res["picture"].update(corrupt=True, cube_max=res["cube_check"]["max"])
            # A clean run keeps the cube check's verdict, not its captures ("keep_cube_captures": true keeps them).
            if n_cube and not res["picture"]["corrupt"] and not spec.get("keep_cube_captures"):
                prune_cube_captures(res["cube_check"], rd)
            if res["picture"]["corrupt"]:
                print(f"{spec['label']}: CORRUPT PICTURE {res['picture']}", flush=True)
                # Evidence is collected only when the spec asks: "on_corrupt": true runs config.json's
                # steps, a list runs those. It costs about 2.5 minutes and several GB a run.
                steps = spec.get("on_corrupt")
                if steps is True:
                    steps = CONFIG.get("on_corrupt")
                if steps:
                    import speckhunt
                    speckhunt.at_end(steps, rd, res, call, lambda n: wait_frames(n, alive), title)
    except Exception as e:  # scoring must never fail a run
        res["picture_error"] = str(e)
