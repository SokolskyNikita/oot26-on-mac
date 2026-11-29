"""The save library: named saves, and putting one into a data root for a run."""
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roots  # noqa: E402
from roots import CONFIG, HERE  # noqa: E402


SAVE_FILES = ("caption.sav", "progress.sav")   # one save: what the Load list shows, and the save itself
LOAD_SLOT = "slot_01"   # where a library save is put; slot_00 is left empty because leaving an area autosaves there


def caption_maps(cap):
    """The Area/Map names in a caption.sav file."""
    return sorted(set(m.decode() for m in re.findall(rb"[A-Za-z]+/[A-Za-z_]+", Path(cap).read_bytes()[:4096])))


def save_library():
    """The folder of named saves (config.json "save_library"), one folder per save. Not in this repository: saves
    are game data."""
    return Path(os.path.expanduser(CONFIG.get("save_library", "~/.local/share/oot26-saves")))


def library_save(name):
    """(folder, save.json) of the library save called `name`, or None when there is none (`name` is then a map)."""
    if not name or "/" in name:
        return None
    d = save_library() / name
    if not all((d / f).is_file() for f in SAVE_FILES):
        return None
    meta = d / "save.json"
    return d, (json.loads(meta.read_text()) if meta.is_file() else {})


def stage_save(h, src):
    """Make library save `src` the only save in h's save folder, in LOAD_SLOT: every slot_NN is deleted first (the
    library keeps the saves that matter), so the Load list has one entry and where the game sorts an imported save
    does not matter. account.sav and option.sav stay the root's own (option.sav differs between game versions)."""
    d = h.save_dir()
    if not d.is_dir():
        raise SystemExit(f"no saves of the game in {d} (config.json save_dir, under Lichii's data folder): boot the "
                         "game once and make a save")
    for sl in d.glob("slot_*"):
        if sl.is_dir():
            shutil.rmtree(sl)
    (d / LOAD_SLOT).mkdir()
    for f in SAVE_FILES:
        shutil.copy2(src / f, d / LOAD_SLOT / f)


def add_save(name, slot, spawn=None, note=None, force=False):
    """Copy the save in folder `slot` (a slot_NN of the game's save folder, or a downloaded save with the same two
    files) into the library as `name`."""
    src = Path(slot).expanduser()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise SystemExit(f"{name!r}: a library save's name is letters, digits, '.', '_' and '-'")
    missing = [f for f in SAVE_FILES if not (src / f).is_file()]
    if missing:
        raise SystemExit(f"{src} has no {', '.join(missing)}")
    d = save_library() / name
    if d.exists() and not force:
        raise SystemExit(f"{d} exists; add --force to replace it")
    d.mkdir(parents=True, exist_ok=True)
    for f in SAVE_FILES:
        shutil.copy2(src / f, d / f)
    meta = {"maps": caption_maps(d / "caption.sav"), "expect_spawn": spawn, "source": str(src.absolute()),
            "added": time.strftime("%Y-%m-%d %H:%M"), "note": note}
    (d / "save.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"added {d}: {json.dumps(meta)}")


def list_saves():
    lib = save_library()
    rows = sorted(p for p in lib.glob("*/") if library_save(p.name)) if lib.is_dir() else []
    print(f"{lib}: {len(rows)} saves")
    for p in rows:
        m = library_save(p.name)[1]
        print(f"  {p.name:24} {', '.join(m.get('maps') or caption_maps(p / 'caption.sav'))}  spawn {m.get('expect_spawn')}"
              + (f"  ({m['note']})" if m.get("note") else ""))


def is_default_save(spec):
    """A run of config.json's save: its picture checks (end_white_max, cube_check) apply."""
    return spec.get("save", CONFIG["save"]) == CONFIG["save"]


def resolve_save(name):
    """List position of the newest save whose caption names map `name` (Area/Map or Map), for a `save` that is not
    in the library. The Load list is newest first, taken here as the order of the slots' file times; an imported
    save keeps the date it was made inside its caption, so this order can be wrong for one (use the library).
    Errors out when no save has that map."""
    d = roots.HOME.save_dir()
    if not d.is_dir():
        raise SystemExit(f"no saves of the game in {d} (config.json save_dir, under Lichii's data folder): boot the "
                         "game once and save in the area the spec needs (tools/harness/README.md, \"The save\")")
    slots = sorted((x for x in d.glob("slot_*") if (x / "caption.sav").exists()),
                   key=lambda x: (x / "caption.sav").stat().st_mtime, reverse=True)
    for i, sl in enumerate(slots):
        maps = caption_maps(sl / "caption.sav")
        if any(m == name or m.split("/")[1] == name for m in maps):
            return i, sl.name, maps
    raise SystemExit(f"no library save {name!r} in {save_library()} and no save with map {name!r} in {d}. The "
        "saves there, newest first (the Load list's order): " + (", ".join(
        f"{sl.name}={caption_maps(sl / 'caption.sav')}" for sl in slots) or "none") + ". Add a save to the library "
        f"({HERE / 'harness.py'} saves add NAME SLOT_DIR; saves list lists them), or set \"save\" (a library "
        "name or a map above), \"expect_spawn\" (where Link stands after loading it, or null) and/or \"save_index\" "
        "(a Load-list position, 0 = newest) in config.json or in the spec")
