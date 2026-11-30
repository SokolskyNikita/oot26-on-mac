"""Where the logger's files are, for mark.py, events.py and tail.py.

The log: $JSDBG_LOG, else jsdbg.log in the run folder of the game the harness holds (a "jsdbg" run writes it
there), else jsdbg.log beside these scripts (the logger started by hand). The command files jsdbg.cmd and
jsdbg.int are always beside bp_logger.py, where it reads them."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def log_path():
    if os.environ.get("JSDBG_LOG"):
        return Path(os.environ["JSDBG_LOG"])
    sys.path.insert(0, str(HERE.parent / "harness"))
    import session
    info = session.read()
    if info and (Path(info["run"]) / "jsdbg.log").exists():
        return Path(info["run"]) / "jsdbg.log"
    return HERE / "jsdbg.log"
