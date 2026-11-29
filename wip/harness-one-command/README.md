# harness-one-command: what is left

`tools/harness/harness.py` is the one command for the emulator (its README, "The held game" and "Input"). Still
to do:

- `play` has not been run with a controller since the change.
- Whether scripts really cost the walk 0.28 ms of p50, and why. `driver-pairs.json` is the comparison that found
  it (run ab-20261129-145952, local run data, not tracked): debug server 17.93, 18.11, 18.16, 18.27 ms against
  scripts 18.38, 18.00, 18.57, 18.66 ms; p95, p99 and the stand the same; the walks 620 and 612 frames, 41.9 and
  40.4 m. One of the debug-server boots (`dbg-3`) had the canopy shards of KNOWN-ISSUES KI-29. Until that is
  settled a measured run defaults to the debug server (`engine.pick_driver`). `drivers.json` is the first single
  comparison, made before the script driver held the stick between the walk's chunks (its walk was 34 m).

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
