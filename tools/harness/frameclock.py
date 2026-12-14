"""The frame hook (frame_hook.m): one timestamp per presented frame, window screenshots and the window title."""
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ports  # noqa: E402  (the port this boot's hook listens on: ports.py)
from roots import HERE  # noqa: E402


HOOK_SRC, HOOK = HERE / "frame_hook.m", HERE / "build/libverifyhook.dylib"   # the frame hook (frame_hook.m says what it does)


def hook(cmd):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
    s.sendto(cmd.encode(), ("127.0.0.1", ports.port("hook")))
    try:
        return s.recvfrom(4096)[0].decode()
    except socket.timeout:
        return ""


def count():
    r = hook("count")
    return int(r) if r.strip().isdigit() else -1


def wait_frames(n, alive):
    """Wait until the hook has counted n more presented frames."""
    start = count(); t0 = time.time()
    while count() < start + n:
        if not alive():
            raise RuntimeError("lichii died")
        if time.time() - t0 > n / 3 + 60:
            raise RuntimeError(f"hung: frames stalled at {count()} waiting for {start + n}")
        time.sleep(0.05)


def tmark(res, name):
    """Record when a step happened, on CLOCK_UPTIME_RAW (frames.bin's clock) and CLOCK_MONOTONIC_RAW (libc++'s
    steady_clock in Lichii, so the JIT log's; it also counts time asleep), to line logs up with the harness's steps.
    First occurrence wins."""
    if name not in res.setdefault("t_uptime", {}):
        res["t_uptime"][name] = time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)
        res.setdefault("t_monotonic", {})[name] = time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def build_hook():
    """Build the frame hook when it is missing or older than its source."""
    if not HOOK.exists() or HOOK.stat().st_mtime < HOOK_SRC.stat().st_mtime:
        HOOK.parent.mkdir(exist_ok=True)
        subprocess.run(["clang", "-dynamiclib", "-fobjc-arc", "-O2", "-arch", "arm64", "-framework", "Cocoa",
                        "-framework", "QuartzCore", "-framework", "ImageIO", "-framework",
                        "UniformTypeIdentifiers", str(HOOK_SRC), "-o", str(HOOK)], check=True)
