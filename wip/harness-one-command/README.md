# harness-one-command: what is left

`tools/harness/harness.py` is the one command for the emulator (its README, "The held game" and "Input"). Still
to do:

- `play` has not been run with a controller since the change.

`driver-pairs.json` is the comparison behind the driver default: four alternating pairs, debug server against
sloperinaGZ scripts (run ab-20261129-145952, local run data, not tracked; the figures are in
[tools/harness/README.md](../../tools/harness/README.md), "Input"). The walk's p50 was 0.28 ms higher with scripts,
not distinguishable from zero, and too small to pursue; a measured run defaults to the debug server
(`engine.pick_driver`). One of its debug-server boots (`dbg-3`) had the canopy shards of KNOWN-ISSUES KI-29.
`remote-cost.json` measures the cost of sloperinaGZ's remote control being on, one run each way.
