#!/usr/bin/env python3
"""What a run of the harness will do, worked out from its spec before anything boots.

A spec entry names a profile, and the profile decides the steps:

    measure   boot, load the save, settle, walk, stand, score the end picture     (the default)
    load      boot, load the save, settle, score one picture, stop: no frame times
    boot      boot to the title screen, stop: nothing is loaded or measured (a warm-up of the shader caches)

plan() lists the steps in order, each with where it comes from: the spec, the profile, config.json, or the
harness's default. Steps the spec did not ask for are the ones to read: config.json adds checks to every run of
its save. check() refuses a key the harness does not know (a misspelt key would be ignored without a word) and a
key the profile has no step for. Nothing here launches anything; harness.py calls it, and so does tests/test_runplan.py.
"""
import difflib

PROFILES = ("measure", "load", "boot")
GAME_VERSIONS = ("1.1.1", "1.0.0")           # games.py's table; test_games.py checks they agree

# Every key a spec entry may carry.
EVERY_RUN = {"label", "desc", "profile", "app", "args", "cfg", "env", "home", "server", "repeat", "build_wait",
             "lock_minutes", "cold_metal_cache", "tool", "driver", "front", "game"}
AFTER_LOAD = {"save", "load_max_s", "boot_script", "expect_spawn", "save_index", "resave", "settle_s", "jsdbg",
              "server_calls", "capture", "flicker", "hold", "plugin", "hold_max_s", "stall_s", "after_hold", "end_white_max",
              "cube_check", "keep_cube_captures", "on_corrupt"}
MEASURED = {"phase_frames", "stand_frames", "stand_first", "walk", "walk_shots", "bounce_chunk", "bounce_min_m",
            "leash_m", "turn_frames", "poll_hz", "variants", "at_end", "waypoints", "waypoint_start",
            "waypoint_radius_m", "waypoint_frames"}
KEYS = EVERY_RUN | AFTER_LOAD | MEASURED
ALLOWED = {"boot": EVERY_RUN, "load": EVERY_RUN | AFTER_LOAD, "measure": KEYS}


def profile(spec):
    return spec.get("profile", "measure")


def check(spec):
    """The mistakes in one spec entry, as a list of sentences; empty when it is fine."""
    out = []
    p = profile(spec)
    if p not in PROFILES:
        return [f"profile {p!r} is not one of {', '.join(PROFILES)}"]
    if spec.get("game") not in (None, *GAME_VERSIONS):
        out.append(f"game {spec['game']!r} is not one of {', '.join(GAME_VERSIONS)}")
    if spec.get("driver") not in (None, "sloperina", "dbg"):
        out.append(f"driver {spec['driver']!r} is not \"sloperina\" or \"dbg\"")
    for k in sorted(spec):
        if k.startswith("_"):                         # a note for the reader, as in config.json's "_doc"
            continue
        if k not in KEYS:
            near = difflib.get_close_matches(k, sorted(KEYS), n=1)
            out.append(f"unknown key {k!r}" + (f" (did you mean {near[0]!r}?)" if near else ""))
        elif k not in ALLOWED[p]:
            out.append(f"key {k!r} has no step in profile {p!r}")
    if spec.get("boot_script"):                       # found here, not after a boot has been spent on it
        lines = spec["boot_script"]
        if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
            out.append("boot_script is not a list of remote-control lines")
        if spec.get("driver") != "dbg":
            out.append('boot_script needs "driver": "dbg" (the menus then leave the script file to it)')
        if str((spec.get("tool") or {}).get("remote_control", 1)) == "0":
            out.append("boot_script needs remote control, which the spec's \"tool\" switches off")
        if p == "measure":
            out.append('boot_script is for profile "load": a measured run cannot start from a game the script '
                       "paused or moved")
    if "load_max_s" in spec and not (isinstance(spec["load_max_s"], (int, float)) and spec["load_max_s"] > 0):
        out.append("load_max_s is not a number of seconds")
    return out


def plan(spec, config):
    """The run's steps in order: a list of (step, source). source is "spec", "profile", "config.json" or "default"."""
    p = profile(spec)
    steps = []
    add = lambda text, source: steps.append((text, source))

    def pick(key, fallback=None, config_key=True):
        """A value and where it comes from: the spec, else config.json, else the harness's default."""
        if key in spec:
            return spec[key], "spec"
        if config_key and config.get(key) is not None:
            return config[key], "config.json"
        return fallback, "default"

    if spec.get("cold_metal_cache"):
        add("set the app's Metal cache aside (cold boot)", "spec")
    if spec.get("cfg"):
        add(f"config over the master: {', '.join(f'{k}={str(v).lower() if isinstance(v, bool) else v}' for k, v in spec['cfg'].items())}", "spec")
    if spec.get("game"):
        add(f"boot the dump as game {spec['game']} (the title's bundled updates switched "
            f"{'off' if spec['game'] == '1.0.0' else 'on'} in the config)", "spec")
    if spec.get("jsdbg") and p != "boot":
        add("attach the lldb logger once the guest waits for it (jsdbg)", "spec")
    add("boot to the title screen", "profile")
    if p == "boot":
        add("stop", "profile")
        return steps
    if spec.get("driver"):
        add(f"drive through {'sloperinaGZ' if spec['driver'] == 'sloperina' else 'the debug server'}", "spec")
    elif p == "measure":
        add("drive through the debug server", "default")
    else:
        add("drive through sloperinaGZ when the data root has it, else the debug server", "default")
    save, ssrc = pick("save")
    default_save = save == config.get("save")
    if spec.get("boot_script"):
        add(f"send a remote-control script at the title screen ({len(spec['boot_script'])} lines)", "spec")
    add(f"load save {save}" + (f" (at most {spec['load_max_s']} s)" if "load_max_s" in spec else ""), ssrc)
    if spec.get("resave"):
        add("save again", "spec")
    if spec.get("hold"):
        add(f"hold for up to {spec.get('hold_max_s', 900)} s, until `harness.py release`", "spec")
        if spec.get("after_hold") == "stop":
            add("stop", "spec")
            return steps
    quiet, qsrc = pick("settle_s", 3, config_key=False)
    add(f"settle (no pipeline build for {quiet} s)", qsrc)
    if spec.get("jsdbg") == "arm":
        add("arm the logger's breakpoints", "spec")
    for key, text in (("server_calls", "debug-server calls"), ("capture", "frame capture"), ("flicker", "flicker burst")):
        if spec.get(key):
            add(text, "spec")
    if p == "measure":
        frames, fsrc = pick("phase_frames", 300, config_key=False)
        times = f" x{len(spec['variants'])} variants" if spec.get("variants") else ""
        if spec.get("stand_first"):
            add(f"stand {frames} frames{times}", "spec")
        if spec.get("walk") == "waypoints":
            if spec.get("waypoint_start"):
                add(f"run to the route's start {spec['waypoint_start']} (not measured)", "spec")
            add(f"run the route through {len(spec.get('waypoints') or [])} points (waypoints){times}", "spec")
        else:
            add(f"walk {frames} frames ({spec.get('walk', 'bounce')}){times}", fsrc)
        add(f"stand {spec.get('stand_frames', frames)} frames{times}", fsrc)
        if spec.get("at_end"):
            add("at_end steps", "spec")
    add("end picture, scored for corruption", "profile")
    # config.json's picture checks apply to runs of its own save only; a spec's own value always applies.
    limit, lsrc = pick("end_white_max") if default_save or "end_white_max" in spec else (None, None)
    if limit is not None:
        add(f"clipped-white limit {limit} %", lsrc)
    cube, csrc = pick("cube_check") if default_save or "cube_check" in spec else (0, None)
    if cube:
        add(f"cube check: {cube} frame captures", csrc)
    if spec.get("on_corrupt"):
        add("on_corrupt steps if the picture is corrupt", "spec")
    add("stop", "profile")
    return steps


def text(spec, config):
    """One line for the run: label [profile]: step -> step -> ...; a step config.json adds says so."""
    parts = [f"{s} (from config.json)" if src == "config.json" else s for s, src in plan(spec, config)]
    return f"{spec.get('label', '?')} [{profile(spec)}]: " + " → ".join(parts)


def main():
    print(__doc__.strip().split("\n\n")[1])
    for name, keys in (("every run", EVERY_RUN), ("after the load (profiles load and measure)", AFTER_LOAD),
                       ("the measured phases (profile measure)", MEASURED)):
        print(f"\nkeys for {name}:\n  " + " ".join(sorted(keys)))


if __name__ == "__main__":
    main()
