"""The held game: one file says where it is, and attach() gives a client everything it needs to drive it.

One emulator runs at a time (lock.py), so there is at most one held game. While the harness holds it (a run with
"hold": true, which `harness.py hold`, `play`, `check` and `each` make), the session file exists:

    ~/.local/state/oot26/session.json      ($OOT26_SESSION names another)

    {"main": "0x...", "actor": "0x...", "run": run folder, "lichii_pid": N, "attempt": "1/1", "label": ...,
     "home": data root or null, "sd": the root's SD card folder, "plugin": folder with the plugin build's remote.py}

Removing the file ends the hold (`harness.py release`, or Session.release()). If Lichii dies while held, a file of
the same name with ".died" beside it says so at once, and the harness boots the game again when it retries. A file
whose Lichii is no longer running (left by a harness that was killed) counts as no held game, and is removed.

    import session
    s = session.attach()            # the held game; raises SystemExit when none is held
    s.pos()                         # Link's position, from memory through the debug server
    s.do("fire savepos", "wait 30") # a sloperinaGZ remote-control script; the result texts
    s.release()                     # end the hold

Standard library only.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = Path(os.environ.get("OOT26_SESSION") or Path.home() / ".local/state/oot26/session.json")
DIED = FILE.with_name(FILE.name + ".died")


def write(info):
    """The harness, when the hold begins."""
    FILE.parent.mkdir(parents=True, exist_ok=True)
    DIED.unlink(missing_ok=True)
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(info, indent=1) + "\n")
    tmp.replace(FILE)                                  # whole or absent: a client never reads half a file


def clear():
    FILE.unlink(missing_ok=True)


def died(info):
    """The harness, when Lichii is gone while the game was held."""
    DIED.write_text(json.dumps(info) + "\n")


def read():
    """The session file's contents, or None when no game is held. A file whose Lichii is gone is stale: removed."""
    try:
        info = json.loads(FILE.read_text())
    except (OSError, ValueError):
        return None
    pid = info.get("lichii_pid")
    if pid:
        sys.path.insert(0, str(HERE))
        import lock
        if pid not in lock.lichii_pids():
            FILE.unlink(missing_ok=True)
            return None
    return info


def wait(timeout_s, alive=lambda: True, newer_than=None):
    """Wait until a game is held and return its Session; None when alive() turns false or the time runs out.
    newer_than: a (run, attempt) pair to skip, for a client that drives one boot after another."""
    t0 = time.time()
    while time.time() - t0 < timeout_s and alive():
        info = read()
        if info and (info.get("run"), info.get("attempt")) != newer_than:
            return Session(info)
        time.sleep(0.5)
    return None


def attach():
    info = read()
    if not info:
        raise SystemExit(f"no held game ({FILE} does not exist): start one with `harness.py hold` or `harness.py play`")
    return Session(info)


_remotes = {}   # remote.py's folder -> the module loaded from it


def find_remote(folders=()):
    """sloperinaGZ's host client, the module remote.py: from the first of `folders` that has it (the plugin build
    a game runs), else from a sloperina clone ($SLOPERINA_REPO/tools, default ~/projects2/sloperina). None when
    there is none: it is not part of this repository. Each folder's remote.py is loaded once, as its own module."""
    clone = Path(os.environ.get("SLOPERINA_REPO") or Path.home() / "projects2/sloperina").expanduser() / "tools"
    for d in [*folders, clone]:
        f = Path(d) / "remote.py" if d else None
        if f and f.exists():
            key = str(f.resolve())
            if key not in _remotes:
                spec = importlib.util.spec_from_file_location(f"remote_{len(_remotes)}", f)
                _remotes[key] = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_remotes[key])
            return _remotes[key]
    return None


class NoAnswer(RuntimeError):
    """A script that didn't end in time (Session.do); .texts: the lines it answered."""
    def __init__(self, message, texts=()):
        super().__init__(message)
        self.texts = list(texts)


class Refused(RuntimeError):
    """A script that ended with a line the game refused ("<n> err ..."), with check on; .texts: every answer."""
    def __init__(self, message, texts=()):
        super().__init__(message)
        self.texts = list(texts)


class Session:
    def __init__(self, info):
        self.info = info
        self.main = int(info["main"], 16)
        self.actor = int(info["actor"], 16)
        self.run = Path(info["run"])
        self.sd = Path(info["sd"]) if info.get("sd") else None
        self.key = (info.get("run"), info.get("attempt"))
        sys.path.insert(0, str(HERE))
        import debug_server as dbg
        dbg.MAIN = self.main                           # ASLR: main moves every boot
        import games
        self.game = info.get("game", games.DEFAULT)
        games.use(self.game)                           # where the UI and Link are read differs by build
        self.dbg = dbg

    def still_held(self):
        """False once the hold has ended or the game was booted again (another attempt)."""
        info = read()
        return bool(info) and (info.get("run"), info.get("attempt")) == self.key

    def pos(self):
        """Link's position (x, y, z), from his object in memory."""
        return [round(v, 3) for v in self.dbg.f32s(self.actor + 0x31c, 3)]

    def call(self, method, timeout=120, **params):
        """A debug-server request (debug_server.call): waits at most `timeout` s, and the command's time limit."""
        return self.dbg.call(method, timeout=timeout, **params)

    def remote(self):
        """sloperinaGZ's host client, remote.py (find_remote)."""
        found = find_remote([self.info.get("plugin")])
        if not found:
            raise SystemExit("no remote.py: set SLOPERINA_REPO to a sloperina clone, or hold a game with --plugin FOLDER")
        return found

    def do(self, *lines, timeout=40, check=True, show=None, wait_free=10):
        """Run a remote-control script; returns the result texts ("<line> ok ..."). check: every line must be ok
        (Refused if one isn't). show: called with each result text as it comes. Waits up to `wait_free` s for the
        game to take the script and `timeout` s for its end, both cut to the command's time limit
        (debug_server.DEADLINE); NoAnswer, or OutOfTime when the limit cut it short, if it doesn't end."""
        if not self.sd:
            raise SystemExit("this game's data root has no SD card folder with sloperinaGZ: nothing to send a script to")
        what = f"the script `{lines[0][:60]}{' …' if len(lines) > 1 or len(lines[0]) > 60 else ''}`"
        wait = self.dbg.left(timeout, what)
        quiet = io.StringIO()                           # remote.py's own stderr line: said once, below, instead
        with contextlib.redirect_stderr(quiet):
            results, ended = self.remote().send(self.sd, list(lines), wait, wait_free=min(wait_free, wait),
                                                show=(lambda s: show(s.partition(" ")[2])) if show else (lambda s: None))
        texts = [text for _, text in results]
        if not ended:
            why = self._not_ended(lines, texts)
            if wait < timeout:
                raise self.dbg.OutOfTime(f"out of time ({self.dbg.LIMIT_S:g} s): {what} {why}")
            raise NoAnswer(f"{what} {why} (waited {wait:g} s)", texts)
        bad = [t for t in texts if re.match(r"\d+ err ", t)]
        if check and bad:
            raise Refused(f"{bad} from {lines}", texts)
        return texts

    def _not_ended(self, lines, texts):
        """Why a script didn't end, from what is left in remote/: a script of ours the game never took is removed,
        so it doesn't run later, after the caller has given up on it."""
        cmd = self.sd / "sloperinaGZ" / "remote" / "cmd.txt"
        try:
            body = cmd.read_text()
        except OSError:
            body = None
        if body is not None and body.partition("\n")[2] == "\n".join(lines) + "\n":
            cmd.unlink(missing_ok=True)
            return ("wasn't taken (a script before it is still running in the game, or remote control is off); "
                    "removed, so nothing of it ran")
        if body is not None:
            return "wasn't sent: another client's script is still waiting to be taken"
        if texts:
            return (f"is still running in the game after {len(texts)} answered line(s); "
                    "the next script waits until it ends")
        return "was taken but hasn't answered yet; it is still running in the game, and the next script waits for it"

    def release(self):
        """End the hold; the harness then finishes the run and stops Lichii."""
        if self.still_held():
            clear()
