# lldb: breakpoints in the game through Lichii's GDB stub

For breakpoint work on the game's code. A harness run boots Lichii with the stub on, attaches the logger once the
guest waits for a debugger, loads the save and holds the game:

```bash
../harness/harness.py run hold.json        # the game is held with the logger attached
python3 mark.py --interrupt armed arm      # the one interrupt per boot: sets the breakpoints
python3 events.py armed                        # events since that mark
../harness/harness.py release              # done: the harness stops Lichii
```

| File | Does |
| --- | --- |
| `bp_logger.py` | The logger: attaches to the stub (port 6543), sets breakpoints on function entries of the game (offsets for game 1.1.1), and writes one JSON line per event to `jsdbg.log` in the run folder. Its breakpoints and the fields it logs are the jumpslash work's (`BREAKS`); `bp NAME OFFSET` adds others. The harness starts it for a spec with `"jsdbg": "attach"`, or `"arm"`, which also arms it through `jsdbg.int` once the game has settled |
| `hold.json` | The harness spec above (`cpu_accuracy` 1, `use_gdbstub`, `"jsdbg": "attach"`, held after the load) |
| `mark.py`, `events.py`, `tail.py` | Send a mark and commands to the logger and print the snapshot it logs; print logged events; a compact dump of the last seconds. They read the held run's `jsdbg.log` (`paths.py`) |

The logger compares what it reads from the guest with the game's own code, so it needs the flat image of the
game's `main`, unpacked from your own dump: `$OOT26_MAIN_IMG`, else `exefs/main.img` in this repository or beside
it. The game's file is not part of this repository. `lldb` comes with the Xcode command line tools.

Debugger runs set `cpu_accuracy` to 1 (Accurate), as `hold.json` does.

Rules that came out of the crashes and hangs:

1. **Arm breakpoints only after the save has loaded.**
2. **Breakpoints only, on function entries. No watchpoints, no single-steps.**
3. **Avoid lldb interrupts** (`process.Stop`). One is needed per boot, to arm (`mark.py --interrupt`); other
   commands are taken at breakpoint stops.

Why, from Lichii's source (`src/core/hle/kernel/physical_core.cpp`, `src/core/arm/dynarmic/arm_dynarmic_64.cpp`,
`src/core/debugger/gdbstub.cpp`) and from runs:

- **Every stop is reported as SIGTRAP, guest faults included.** With the debugger enabled, an unmapped guest access
  halts the thread instead of being ignored. A logger that continues on any unknown stop just re-runs a dead thread
  (the endless "Cannot execute instruction at unmapped address" lines). `bp_logger.py` dumps the thread and holds.
- **Watchpoints drop the store** and rely on lldb re-stepping it. Disabling one mid-step hung the guest. The
  per-frame clock is two breakpoints instead (`main+0x93ba90` slash, `main+0x7f3960` Fall), about 65 ms per frame.
- **Hangs = a lost single-step.** lldb steps over a breakpoint with `z0`, `vCont;s`, `Z0`. The packet log
  (`gdbremote.log`, beside `jsdbg.log`) showed the stub sometimes answering the step with a stale stop (pc unchanged); lldb steps
  again and never gets a reply. The same function is hit from two game threads (0xa4, 0xa5). `bp_logger.py` now skips the
  breakpoint instruction itself (all breakpoints sit on `pacibsp`, a NOP in the JIT, or `mov w0, #2`), so lldb
  never steps.
- **Load crashes.** With CPU accuracy on Auto, 2 of 3 loads crashed (a guest thread jumps to a garbage address about
  70 s in). With Accurate, 5 of 6 loads survived. The one that didn't had breakpoints armed during the load: 15 s
  after the player constructor breakpoint fired, 16 bytes of game code at `main+0x56450` were found overwritten with
  `{&main+0x4e95300, 0}` (the return address of an nnSdk mutex unlock). Cause not found.
