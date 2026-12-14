"""The two local ports a boot listens on: Lichii's debug server (TCP) and the frame hook (UDP).

A Lichii that was killed can stay behind "exiting" for hours: `kill -9` no longer reaches it, pgrep no longer lists
it, and it keeps whatever it was listening on until the Mac restarts. So no port is fixed. Every boot takes the usual
port when it is free and the next free one when it is not (pick), and writes its choice to

    ~/.local/state/oot26/ports.json        ($OOT26_PORTS names another)

which every client reads (port). One emulator runs at a time, so one file is enough.
"""
import json
import os
import re
import socket
import subprocess
from pathlib import Path

FILE = Path(os.environ.get("OOT26_PORTS") or Path.home() / ".local/state/oot26/ports.json")
USUAL = {"debug": 6545, "hook": 26799}
KIND = {"debug": socket.SOCK_STREAM, "hook": socket.SOCK_DGRAM}
SPAN = 50                                         # how many ports past the usual one a boot may try


def is_free(name, number):
    """Whether a boot could listen on 127.0.0.1:number for this purpose."""
    s = socket.socket(socket.AF_INET, KIND[name])
    try:
        if KIND[name] == socket.SOCK_STREAM:      # as a server does: a port just closed is free, a listener is not
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", number))
        return True
    except OSError:
        return False
    finally:
        s.close()


def holder(name, number):
    """Who has the port, as "lichii pid 74930 (exiting, cannot be killed; ...)", or "" when that cannot be told. lsof
    names an ordinary process; netstat also names one that is exiting, which lsof no longer lists."""
    tcp = KIND[name] == socket.SOCK_STREAM
    who = pid = ""
    try:
        out = subprocess.run(["lsof", "-nP", f"-i{'TCP' if tcp else 'UDP'}@127.0.0.1:{number}"],
                             capture_output=True, text=True, timeout=10).stdout
        rows = [l.split() for l in out.splitlines()[1:] if not tcp or "(LISTEN)" in l]
        if rows:
            who, pid = rows[0][0], rows[0][1]
        else:
            out = subprocess.run(["netstat", "-anv"], capture_output=True, text=True, timeout=10).stdout
            for line in out.splitlines():
                cols = line.split()
                if len(cols) > 3 and cols[0].startswith("tcp" if tcp else "udp") and cols[3].endswith(f".{number}"):
                    m = re.search(r"\s(\S+):(\d+)\s", line)
                    if m:
                        who, pid = m.group(1), m.group(2)
                    break
    except (OSError, subprocess.SubprocessError):
        return ""
    if not pid:
        return ""
    stat = subprocess.run(["ps", "-p", pid, "-o", "stat="], capture_output=True, text=True).stdout.strip()
    how = " (exiting, cannot be killed; it goes at the next restart of the Mac)" if "E" in stat else ""
    return f"{who} pid {pid}{how}"


def pick():
    """Choose this boot's ports and record them. Returns ({"debug": n, "hook": n}, notes): a note for every port that
    is not the usual one, saying who holds the usual one."""
    chosen, notes = {}, []
    for name, usual in USUAL.items():
        number = next((n for n in range(usual, usual + SPAN) if is_free(name, n)), None)
        if number is None:
            raise SystemExit(f"no free {name} port from {usual} to {usual + SPAN - 1}: "
                             f"{usual} is held by {holder(name, usual) or 'something netstat does not name'}")
        chosen[name] = number
        if number != usual:
            notes.append(f"{name} port {usual} is held by {holder(name, usual) or 'another process'}: "
                         f"using {number}")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(chosen) + "\n")
    tmp.replace(FILE)
    return chosen, notes


def port(name):
    """The port the running (or last) boot uses; the usual one when no boot has recorded any."""
    try:
        return int(json.loads(FILE.read_text())[name])
    except (OSError, ValueError, KeyError, TypeError):
        return USUAL[name]


if __name__ == "__main__":
    for name, usual in USUAL.items():
        now = port(name)
        state = "free" if is_free(name, usual) else f"held by {holder(name, usual) or 'a process netstat does not name'}"
        print(f"{name}: the current boot's port is {now}; the usual one, {usual}, is {state}")
