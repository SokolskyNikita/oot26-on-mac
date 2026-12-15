"""Data roots: where Lichii keeps its state for a run (the real folders, a private root, the play root), the config
the harness rewrites, the practice tool's settings, and the dump of the game."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock  # noqa: E402
import session  # noqa: E402


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_APP = REPO / "build/app/lichii.app"          # the pinned build, made by ./build.sh
MASTER_NAME = "qt-config.ini.harness-master"
# The lldb logger (tools/lldb/bp_logger.py): only "jsdbg" runs need it, never a measurement. $OOT26_JSDBG_DIR names
# another folder that holds one.
JSDBG = Path(os.environ.get("OOT26_JSDBG_DIR", REPO / "tools/lldb"))


class Home:
    """Where Lichii keeps its state for a run. Without a root: the real folders. With one: a private data root,
    passed to Lichii as XDG_DATA_HOME / XDG_CACHE_HOME / XDG_CONFIG_HOME = ROOT/share, ROOT/cache, ROOT/config.
    Lichii (src/common/fs/path_util.cpp, GetDataDirectory and Reinitialize) takes each variable when it is an
    absolute path, else $HOME/.local/share, $HOME/.cache, $HOME/.config, and appends "lichii" (EDEN_DIR in
    fs_paths.h) to each; a "user" folder in its working directory would override all three (portable mode)."""
    REAL = {"config": Path.home() / ".config/lichii", "data": Path.home() / ".local/share/lichii",
            "cache": Path.home() / ".cache/lichii"}

    def __init__(self, root=None):
        self.root = Path(root).expanduser().absolute() if root else None
        if self.root:
            self.dirs = {"config": self.root / "config/lichii", "data": self.root / "share/lichii",
                         "cache": self.root / "cache/lichii"}
        else:
            self.dirs = dict(self.REAL)
        self.cfg = self.dirs["config"] / "qt-config.ini"
        self.master = self.dirs["config"] / MASTER_NAME
        self.log = self.dirs["data"] / "log/eden_log.txt"

    def env(self):
        if not self.root:
            return {}
        return {"XDG_DATA_HOME": str(self.root / "share"), "XDG_CACHE_HOME": str(self.root / "cache"),
                "XDG_CONFIG_HOME": str(self.root / "config")}

    def relocate(self, path):
        """A path under one of the real folders, moved to the same place under this root (others unchanged)."""
        path = Path(os.path.expanduser(str(path)))
        for k, real in self.REAL.items():
            if path == real or real in path.parents:
                return self.dirs[k] / path.relative_to(real)
        return path

    def save_dir(self):
        return self.relocate(CONFIG["save_dir"])

    def real_paths_in(self, f):
        """Lines of file f that name one of the real folders (a private root's config must not)."""
        if not f.exists():
            return []
        needles = [str(r) for r in self.REAL.values()]
        return [l for l in f.read_text(errors="replace").splitlines() if any(n in l for n in needles)]

    def check(self, launching=True):
        """Refuse what would make a run read or write outside its root."""
        if not self.master.exists():
            what = f" --home {self.root}" if self.root else ""
            raise SystemExit(f"no master config {self.master}: the harness restores Lichii's config from it before and "
                             f"after every run. Create it (Lichii closed, settings as in config/settings.txt) with: "
                             f"{HERE / 'harness.py'} home master{what}")
        if not self.root:
            return
        for f in (self.cfg, self.master):
            bad = self.real_paths_in(f)
            if bad:
                raise SystemExit(f"{f} still names the real Lichii folders, so a run would use them: {bad[:4]}. "
                                 f"Rewrite them (harness.py home make does this) and try again")
        if launching and (Path.cwd() / "user").is_dir():
            raise SystemExit(f"{Path.cwd() / 'user'} exists: Lichii would use it (portable mode) instead of {self.root}")


def run_home(spec):
    """The data root of a run: its "home", else $OOT26_LICHII_HOME, else the real folders."""
    root = spec.get("home") or os.environ.get("OOT26_LICHII_HOME")
    return Home(root)


HOME = Home()
CFG, MASTER, LOG = HOME.cfg, HOME.master, HOME.log


def use_home(h):
    """Point the module's paths (the config the harness rewrites, its master, the log it reads) at h."""
    global HOME, CFG, MASTER, LOG
    HOME, CFG, MASTER, LOG = h, h.cfg, h.master, h.log



def find_game(repo):
    """Your own dump of the game: $OOT26_DUMP (a .nup file), else *0400486024DEC000*.nup in <repo>/dump or in dump/
    beside the repository (where it sits when this repository is nested in the glitch-research one)."""
    if os.environ.get("OOT26_DUMP"):
        return Path(os.environ["OOT26_DUMP"])
    for d in (repo / "dump", repo.parent / "dump"):
        hit = sorted(d.glob("*0400486024DEC000*.nup"))
        if hit:
            return hit[0]
    return None


GAME = find_game(REPO)

# The practice tool (sloperinaGZ) reads its settings at boot. Binds of its commands that collide with buttons the
# harness presses are switched off for a harness run and put back afterwards. R3: the tool's "ragdoll" command since
# 0.0.9 (it knocks Link over); the harness clicks the right stick to put the camera behind Link when it turns him.
TOOL_BINDS_OFF = {"bind_ragdoll": "unbound"}


def tool_settings(home):
    return home.dirs["data"] / "sdmc/sloperinaGZ/settings.ini"


def tool_binds_set(home, extra=None):
    """Write the harness's binds into the practice tool's settings, keeping the owner's file beside it. A copy that
    is already there is from a run that was killed before it could put the file back: that copy is the owner's."""
    f = tool_settings(home)
    if not f.exists():
        return
    saved = f.with_name(f.name + ".harness-saved")
    if saved.exists():
        f.write_text(saved.read_text())
    else:
        saved.write_text(f.read_text())
    over = {**TOOL_BINDS_OFF, **(extra or {})}           # a spec's "tool": its own settings.ini lines for this run
    lines = [l for l in f.read_text().splitlines() if l.split("=", 1)[0] not in over]
    f.write_text("\n".join(lines + [f"{k}={v}" for k, v in over.items()]) + "\n")


def tool_binds_restore(home):
    f = tool_settings(home)
    saved = f.with_name(f.name + ".harness-saved")
    if saved.exists():
        f.write_text(saved.read_text())
        saved.unlink()


def set_cfg(over, game=None):
    """Write the config a run boots with: the master, the spec's keys over it, and (game given) the title's bundled
    updates switched off or left on, which is what makes a dump boot as 1.0.0 or 1.1.1 (games.py)."""
    lines = MASTER.read_text().splitlines()
    for key, val in over.items():
        sval = str(val).lower() if isinstance(val, bool) else str(val)
        hit = False
        for i, l in enumerate(lines):
            if l.startswith(key + "="):
                lines[i] = f"{key}={sval}"; hit = True
            elif l.startswith(key + "\\default="):
                lines[i] = f"{key}\\default=false"
        if not hit:
            raise SystemExit(f"config key {key} not found")
    if game:
        import games
        lines = games.set_game(lines, game)
    CFG.write_text("\n".join(lines) + "\n")
CONFIG = json.loads((HERE / "config.json").read_text())


def lichii_running():
    return lock.lichii_pids()


def make_master(h, force=False):
    """The harness's master config: a copy of h's qt-config.ini, once it matches config/settings.txt."""
    if lichii_running():
        raise SystemExit("Lichii is running: it rewrites qt-config.ini when it quits; close it first")
    if not h.cfg.exists():
        raise SystemExit(f"no {h.cfg}: start Lichii once (and close it) so it writes its config")
    if h.master.exists() and not force:
        raise SystemExit(f"{h.master} exists; add --force to replace it")
    chk = subprocess.run([sys.executable, str(REPO / "config/apply-settings.py"), "--check", str(h.cfg)],
                         capture_output=True, text=True)
    print(chk.stdout.strip())
    if chk.returncode != 0:
        raise SystemExit(f"{h.cfg} differs from config/settings.txt (above). With Lichii closed, apply them with "
                         f"python3 {REPO / 'config/apply-settings.py'} {h.cfg}, or set them in Lichii, then try again")
    text = h.cfg.read_text()
    if not re.search(r"^player_0_connected=true$", text, re.M):
        print("WARNING: player 1 is not connected (player_0_connected): the debug server's input goes to player 1 or "
              "the handheld controller and fails when neither is connected", flush=True)
    if h.root and h.real_paths_in(h.cfg):
        raise SystemExit(f"{h.cfg} names the real Lichii folders: {h.real_paths_in(h.cfg)[:4]}")
    shutil.copy2(h.cfg, h.master)
    print(f"wrote {h.master}")


def rewrite_real_paths(h, f):
    """Point every setting in f whose value lies under a real Lichii folder at the same place in h's root."""
    lines = f.read_text(errors="surrogateescape").splitlines(keepends=True); done = []
    for i, l in enumerate(lines):
        if "=" not in l:
            continue
        new = l
        for k, real in Home.REAL.items():
            new = re.sub(re.escape(str(real)) + r"(?=/|\"|,|\s|$)", lambda m, k=k: str(h.dirs[k]), new)
        if new != l:
            lines[i] = new; done.append((l.rstrip("\n"), new.rstrip("\n")))
    f.write_text("".join(lines), errors="surrogateescape")
    return done


def make_home(root, with_shader_cache=False):
    """A private Lichii data root at root, from the real folders: the config (qt-config.ini, custom/), the saves and
    the system files (nand/), the practice tool and its data (load/0400486024DEC000/, sdmc/), keys/ if present, and
    the harness master. The shader caches stay empty unless with_shader_cache (APFS clones of the game's folder).
    The real folders are only read."""
    h = Home(root)
    if h.root == Path.home() or any(h.root == r or r in h.root.parents or h.root in r.parents for r in Home.REAL.values()):
        raise SystemExit(f"{h.root} overlaps the real Lichii folders")
    for d in h.dirs.values():
        if d.exists() and any(d.iterdir()):
            raise SystemExit(f"{d} is not empty: make-home only fills a new root")
    if lichii_running():
        raise SystemExit("Lichii is running: close it first (it rewrites its config and caches while it runs)")
    R = Home.REAL
    if not (R["config"] / "qt-config.ini").exists():
        raise SystemExit(f"no {R['config'] / 'qt-config.ini'} to copy")
    for d in h.dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    copied = []

    def copy(src, dst, clone=False):
        if not src.exists():
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        if clone:                                     # APFS clones: no extra space until one side changes
            subprocess.run(["cp", "-Rc", str(src), str(dst)], check=True)
        elif src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        copied.append(dst)

    copy(R["config"] / "qt-config.ini", h.dirs["config"] / "qt-config.ini")
    copy(R["config"] / "custom", h.dirs["config"] / "custom")
    for name in ("nand", "sdmc", "keys", "load/0400486024DEC000"):
        copy(R["data"] / name, h.dirs["data"] / name)
    if with_shader_cache:
        copy(R["cache"] / "shader/0400486024dec000", h.dirs["cache"] / "shader/0400486024dec000", clone=True)
    # The master: the real harness master when there is one (what every real run starts from), else the config
    real_master = R["config"] / MASTER_NAME
    if real_master.exists():
        shutil.copy2(real_master, h.master); copied.append(h.master)
    ini = [h.dirs["config"] / "qt-config.ini", *sorted((h.dirs["config"] / "custom").glob("*.ini"))]
    for f in ini + ([h.master] if h.master.exists() else []):
        for old, new in rewrite_real_paths(h, f):
            print(f"rewrote in {f.name}: {old}\n                    -> {new}")
    if not h.master.exists():
        make_master(h)
    else:
        chk = subprocess.run([sys.executable, str(REPO / "config/apply-settings.py"), "--check", str(h.master)],
                             capture_output=True, text=True)
        print(chk.stdout.strip())
        if chk.returncode != 0:
            raise SystemExit(f"{h.master} differs from config/settings.txt (above)")
    for f in ini + [h.master]:
        bad = h.real_paths_in(f)
        if bad:
            raise SystemExit(f"{f} still names the real folders: {bad[:4]}")
    for c in copied:
        du = subprocess.run(["du", "-sh", str(c)], capture_output=True, text=True).stdout.split("\t")[0]
        print(f"  {du:>6}  {c}")
    print(f"private Lichii data root ready: {h.root} (cache: {'the game' + chr(39) + 's shader folder, cloned' if with_shader_cache else 'empty'})")
    print(f"use it with \"home\": \"{h.root}\" in a spec, or OOT26_LICHII_HOME={h.root}")


# ------------------------------------------------------------------------------------------------ the held game
PLAY_HOME = Path(os.environ.get("OOT26_PLAY_HOME") or Path.home() / ".local/share/oot26-play/home").expanduser()
PLAY_APP = "play"           # the pinned app under its own bundle id, so the play root's shaders have their own Metal cache
TOOL_DIR = "load/0400486024DEC000/sloperinaGZ/exefs"


def say(text):
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def prepare_play(plugin):
    """With the emulator lock held: the play root (made from the real folders the first time), its saves refreshed
    from the real ones, its plugin (the build named, else the one installed in the real folders, so that a test
    build never outlives the command that named it), and the app it boots. Returns that app."""
    if not PLAY_HOME.exists():
        say(f"making the play root {PLAY_HOME}")
        make_home(PLAY_HOME, with_shader_cache=True)
    h = Home(PLAY_HOME)
    tool = h.dirs["data"] / TOOL_DIR
    missing = [f.name for f in (h.cfg, h.master) if not f.exists()]
    if missing:                                        # a make that did not finish: the folder is there, not the root
        raise SystemExit(f"the play root {PLAY_HOME} is incomplete (no {', '.join(missing)}): remove the folder and run "
                         "again, and it is made again from the real folders")
    if not (tool / "subsdk9").exists() or not tool_settings(h).exists():
        raise SystemExit(f"the play root has no sloperinaGZ ({tool}): is it installed in the real folders?")
    real, private = Home().save_dir(), h.save_dir()
    shutil.rmtree(private, ignore_errors=True)         # account.sav, option.sav; the run then puts its save in
    shutil.copytree(real, private, copy_function=shutil.copy2)
    installed = Home().dirs["data"] / TOOL_DIR
    if plugin:
        install_plugin(h, plugin)
    elif not (installed / "subsdk9").exists():
        raise SystemExit(f"no sloperinaGZ in the real folders ({installed}) to put in the play root")
    elif not same_plugin(installed, tool):
        install_plugin(h, installed, "the installed one, put back")
    remote = tool_settings(h).parent / "remote"
    shutil.rmtree(remote, ignore_errors=True); remote.mkdir()
    import apps
    app, what = apps.ensure(PLAY_APP)
    if what != "kept":
        say(f"the app the play root runs on was {what}: {app}")
    return app


def same_plugin(a, b):
    """Two plugin folders hold the same build: the same subsdk9 and the same .ips files."""
    files = lambda d: {f.name: f.read_bytes() for f in [d / "subsdk9", *d.glob("*.ips")] if f.exists()}
    return files(a) == files(b)


def install_plugin(h, plugin, what=None):
    tool = h.dirs["data"] / TOOL_DIR
    if not (plugin / "subsdk9").exists():
        raise SystemExit(f"--plugin {plugin}: no subsdk9 in it")
    shutil.copy2(plugin / "subsdk9", tool / "subsdk9")
    for ips in tool.glob("*.ips"):                     # the build's own patches: it refuses a mismatched one
        ips.unlink()
    for ips in plugin.glob("*.ips"):
        shutil.copy2(ips, tool / ips.name)
    note = plugin / "subsdk9.txt"
    say("plugin: " + (what or (note.read_text().splitlines()[0] if note.exists() else str(plugin / "subsdk9"))))


def snapshot_plugin(plugin):
    """A copy of a plugin build folder's files (subsdk9, its .ips files, remote.py, the build note), taken when the
    command starts. Snapshots older than a week are removed."""
    if not (plugin / "subsdk9").exists():
        raise SystemExit(f"--plugin {plugin}: no subsdk9 in it")
    store = session.FILE.parent / "plugins"
    store.mkdir(parents=True, exist_ok=True)
    for old in store.iterdir():
        if old.is_dir() and time.time() - old.stat().st_mtime > 7 * 86400:
            shutil.rmtree(old, ignore_errors=True)
    snap = store / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    snap.mkdir()
    for f in [plugin / "subsdk9", plugin / "subsdk9.txt", plugin / "remote.py", *plugin.glob("*.ips")]:
        if f.exists():
            shutil.copy2(f, snap / f.name)
    return snap


def pad_file(name):
    f = Path(name).expanduser() if name.endswith(".json") else HERE / "pads" / f"{name}.json"
    if not f.exists():
        raise SystemExit(f"--pad {name}: no {f} (there are: {', '.join(sorted(x.stem for x in (HERE / 'pads').glob('*.json')))})")
    return json.loads(f.read_text())
