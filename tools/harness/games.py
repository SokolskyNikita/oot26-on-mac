"""The versions of the game the harness can drive, and how a run picks one.

A `.nup` dump that holds the base game and its update boots the update (1.1.1) unless the title's `Update` add-on
is switched off in Lichii's config; then it boots the base (1.0.0). A spec's `"game"` (or `--game` on play, hold,
check and each) makes that choice for one run; without it the data root's own setting decides. Whichever build
boots is read from Lichii's log, and the harness then uses that build's places in the executable:

    ui_mgr          the slot of the UI manager, whose screen list tells title, Load list, loading and in game apart
    scene_mgr       the slot of the scene manager (`harness.py status` prints the scene)
    player_vtable   the vtable Link's object is found by
    loading         the UI screen slot that is set while a save loads

The offsets are from main's start. 1.1.1's were mapped in the running game on 2026-11-17; 1.0.0's three addresses
are sloperinaGZ's (`ui_mgr_ptr`, `scene_mgr_ptr` and `vt_life` in its src/ootgz/z64hd_builds.h,
https://github.com/PracticeROM/sloperina), and its screen slots were mapped in the running game on 2026-12-15.
Everything else the harness reads is the same in both builds: the Load list (slot 36) and its cursor, the Load
dialog (38), the HUD (0), and the fields of Link's object.
"""
import re

TITLE_ID = 0x0400486024DEC000
DEFAULT = "1.1.1"
GAMES = {
    "1.1.1": {"build_id": "E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348", "ui_mgr": 0x4C7E098, "scene_mgr": 0x4E97648,
              "player_vtable": 0x4B4C460, "loading": 55},
    "1.0.0": {"build_id": "33FA6C2C23848282A77E8B88A0A93F4887C55920", "ui_mgr": 0x4C183F0, "scene_mgr": 0x4E271E8,
              "player_vtable": 0x4AE7458, "loading": 54},
}
UPDATE = "Update"          # the add-on name that stands for every update bundled in the dump

version = DEFAULT          # the build this process drives; use() changes it
build = GAMES[DEFAULT]


def use(v):
    """Drive version v from here on (engine.boot() calls it with the booted build, session.py with the held one)."""
    global version, build
    if v not in GAMES:
        raise ValueError(f"game {v!r} is not one of {', '.join(GAMES)}")
    version, build = v, GAMES[v]


def of_log(text):
    """The version whose executable Lichii's log says it loaded, or None when the log names no known build.
    Lichii prints main's build id without its trailing zeros, so the first 16 digits are compared."""
    for m in re.finditer(r"build_id=([0-9A-Fa-f]{16,}), name=main|name=main, build_id=([0-9A-Fa-f]{16,})", text):
        got = (m.group(1) or m.group(2)).upper()
        for v, g in GAMES.items():
            if g["build_id"].startswith(got[:16]):
                return v
    return None


def _section(lines):
    """(start, end) of [DisabledAddOns]'s body in a qt-config.ini's lines, or None."""
    for i, l in enumerate(lines):
        if l.strip() == "[DisabledAddOns]":
            j = i + 1
            while j < len(lines) and not lines[j].startswith("["):
                j += 1
            return i + 1, j
    return None


def disabled_addons(lines):
    """{title id: [add-on names]} of a qt-config.ini's [DisabledAddOns], in the file's order."""
    span = _section(lines)
    out, titles = {}, {}
    if not span:
        return out
    for l in lines[span[0]:span[1]]:
        m = re.match(r"(\d+)\\title_id=(\d+)$", l)
        if m:
            titles[m.group(1)] = int(m.group(2)); out.setdefault(int(m.group(2)), [])
    for l in lines[span[0]:span[1]]:
        m = re.match(r"(\d+)\\disabled\\\d+\\d=(.*)$", l)
        if m and m.group(1) in titles:
            out[titles[m.group(1)]].append(m.group(2))
    return out


def set_game(lines, v):
    """A qt-config.ini's lines with the title's bundled updates switched off (1.0.0) or left on (1.1.1), and the
    rest of the file as it was. Lichii (PR #2672) boots the newest update left on, else the base; `Update` stands
    for all of them and `Update@<version>` for one, so both kinds are taken out for 1.1.1."""
    if v not in GAMES:
        raise ValueError(f"game {v!r} is not one of {', '.join(GAMES)}")
    table = disabled_addons(lines)
    names = [n for n in table.get(TITLE_ID, []) if n != UPDATE and not n.startswith(UPDATE + "@")]
    if v == "1.0.0":
        names.append(UPDATE)
    if names or TITLE_ID in table:
        table[TITLE_ID] = names
    body = [f"size={len(table)}"]
    for i, (title, addons) in enumerate(table.items(), 1):
        body += [f"{i}\\title_id\\default=false", f"{i}\\title_id={title}"]
        for k, name in enumerate(addons, 1):
            body += [f"{i}\\disabled\\{k}\\d\\default=false", f"{i}\\disabled\\{k}\\d={name}"]
        body.append(f"{i}\\disabled\\size={len(addons)}")
    span = _section(lines)
    if not span:
        return [*lines, "", "[DisabledAddOns]", *body, ""] if table else list(lines)
    tail = lines[span[1]:]
    blank = [] if not tail else ["", ""]               # the file keeps two empty lines between sections
    return [*lines[:span[0]], *body, *blank, *tail]


def of_config(lines):
    """The version a data root's config boots a dump that holds both: 1.0.0 when the title's updates are off."""
    return "1.0.0" if UPDATE in disabled_addons(lines).get(TITLE_ID, []) else "1.1.1"
