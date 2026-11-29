# harness-one-command: what is left

`tools/harness/harness.py` is the one command for the emulator (its README, "The held game"). Still to do:

- Split the run itself out of `harness.py`: boot, load, hold and stop into `session.py`; the timed phases and
  picture scoring into `measure.py`.
- Two driver files with one interface, `drive_sloperina.py` (remote-control scripts, the default where the plugin
  is installed) and `drive_dbg.py` (the debug server's `input_sequence`). Inside a run all driving is still the
  debug server's.
- `play` has not been run with a controller since the change.

`remote-cost.json` is the run that measured sloperinaGZ's remote control on the pinned build: walk p50 18.38 ms with
it on and 18.56 ms off, stand 17.24 and 17.19 ms (run ab-20261129-141655, local run data, not tracked; one run
each, 300-frame phases).
