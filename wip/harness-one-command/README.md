# harness-one-command: what is left

`tools/harness/harness.py` is the one command for the emulator (its README, "The held game" and "Input"). Still
to do:

- `play` has not been run with a controller since the change.
- Whether scripts really cost the walk 0.28 ms of p50, and why. `driver-pairs.json` is the comparison that found
  it: four alternating pairs, debug server against sloperinaGZ scripts (run ab-20261129-145952, local run data,
  not tracked; the figures are in [tools/harness/README.md](../../tools/harness/README.md), "Input"). One of its
  debug-server boots (`dbg-3`) had the canopy shards of KNOWN-ISSUES KI-29. Until it is settled a measured run
  defaults to the debug server (`engine.pick_driver`). `drivers.json` is the first single comparison, made before
  the script driver held the stick between the walk's chunks (its walk was 34 m). `remote-cost.json` measures the
  cost of sloperinaGZ's remote control being on, one run each way.
