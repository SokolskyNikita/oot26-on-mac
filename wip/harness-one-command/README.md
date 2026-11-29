# harness-one-command: what is left

`tools/harness/harness.py` is the one command for the emulator (its README, "The held game"). Still to do:

- Split the run itself out of `harness.py`: boot, load, hold and stop into `session.py`; the timed phases and
  picture scoring into `measure.py`.
- Two driver files with one interface, `drive_sloperina.py` (remote-control scripts, the default where the plugin
  is installed) and `drive_dbg.py` (the debug server's `input_sequence`). Inside a run all driving is still the
  debug server's.
- `play` has not been run with a controller since the change.
- The two driver files exist (`drive_dbg.py`, `drive_sloperina.py`) and are not used by a run yet.

`remote-cost.json` measures sloperinaGZ's remote control on the pinned build, one run each way with 300-frame
phases (p50, ms):

| Run | Walk on | Walk off | Stand on | Stand off |
| --- | --- | --- | --- | --- |
| 2026-11-29, first (its folder was not kept) | 18.38 | 18.56 | 17.24 | 17.19 |
| ab-20261129-144451 (local run data, not tracked) | 18.96 | 18.52 | 17.45 | 17.49 |

No cost that one run each way can show. In the second run the `remote-on` boot had the canopy shards of
KNOWN-ISSUES KI-29 (the harness marked its picture corrupt); its frame times are in line with the others.

Remote scripts are answered from the game's first frames, before a save is loaded: on the play root a script sent
during boot got its `status` back at game frame 11, with no map and the game not yet held.
