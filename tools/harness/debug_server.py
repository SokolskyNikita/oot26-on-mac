"""Tiny client for Lichii's debug server (EDEN_NX2_DEBUG_SERVER): one JSON-lines request per call."""
import json, socket, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ports  # noqa: E402  (the port this boot's server listens on: ports.py)
import contextlib, time  # noqa: E401,E402


class OutOfTime(Exception):
    """A client command of the held game ran past its time limit (DEADLINE)."""


# The time limit of a client command (harness.py do, menu, shot, status, release, wait): a time.monotonic() value
# that only the command line sets (set_deadline). Every call, and Session.do's script, then waits at most the time
# that is left, and raises OutOfTime once none is. None (the Python API, runs, each, check): no limit.
DEADLINE = None
LIMIT_S = None


def set_deadline(seconds):
    global DEADLINE, LIMIT_S
    DEADLINE, LIMIT_S = time.monotonic() + seconds, seconds


def left(want, what):
    """`want` seconds, cut to the time left before DEADLINE; OutOfTime when none is left."""
    if DEADLINE is None:
        return want
    rest = DEADLINE - time.monotonic()
    if rest <= 0.2:
        raise OutOfTime(f"out of time ({LIMIT_S:g} s) before {what}")
    return min(want, rest)


@contextlib.contextmanager
def grace(seconds):
    """A little more time past DEADLINE for putting things back (a setting changed for the command) or saying where
    the game was left, after OutOfTime."""
    global DEADLINE
    if DEADLINE is None:
        yield
        return
    before = DEADLINE
    DEADLINE = max(DEADLINE, time.monotonic() + seconds)
    try:
        yield
    finally:
        DEADLINE = before


def call(method, timeout=120, **params):
    wait = left(timeout, method)
    try:
        with socket.create_connection(("127.0.0.1", ports.port("debug")), timeout=wait) as s:
            s.sendall((json.dumps({"id": 1, "method": method, "params": params}) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk: break
                buf += chunk
    except socket.timeout:
        if wait < timeout:
            raise OutOfTime(f"out of time ({LIMIT_S:g} s) waiting for the debug server's {method}") from None
        raise ConnectionError(f"the debug server didn't answer {method} within {timeout:g} s") from None
    except OSError as e:
        raise ConnectionError(f"can't reach the debug server for {method}: {e}") from None
    if not buf:
        raise ConnectionError(f"the debug server closed the connection without answering {method}")
    r = json.loads(buf)
    if "error" in r: raise RuntimeError(f"{method}: {r['error']}")
    return r["result"]
MAIN = 0x80822000  # set per boot from eden_log "Module main loaded at" (ASLR moves it every boot)
def kab(addr): return MAIN + (addr - 0x80020000)   # Kabosune absolute (game 1.1.1 only) -> our guest VA
def u64(a): return int(call("read_memory", address=hex(a), size=8, **{"as": "u64"})["u64"][0], 16)
def f32s(a, n): return [float(v) for v in call("read_memory", address=hex(a), size=4*n, **{"as": "f32"})["f32"]]
if __name__ == "__main__":
    print(json.dumps(call(sys.argv[1], **json.loads(sys.argv[2] if len(sys.argv) > 2 else "{}")), indent=1))
