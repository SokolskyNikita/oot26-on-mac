# speckcheck: measuring and replaying rendering faults (the white specks)

Write-up: [../../research/mesh-white-specks/README.md](../../research/mesh-white-specks/README.md).

| File | What |
| --- | --- |
| `speckhunt.py` | The steps of the harness's `at_end` spec key (run a spec with `../harness/harness.py run`), done once Link stands at the end of the walk: `burst` (N screenshots, each scored), `call` (a debug-server call), `frames`, `reject_each` (reject shader groups and burst), `watch_written` |
| `whitecount.py` | Speck score: share of pixels with R, G, B ≥ 235 with the HUD masked; a frame counts as speckled above 0.3 %. `python whitecount.py DIR…` scores folders of PNGs |
| `speck_report.py` | One line per run from `at_end` results |
| `shotwatch.py OUT_DIR` | Watches a running Lichii for a wrong picture, beside any harness batch (it starts no emulator and takes no lock): asks the frame hook for a window capture ten times a second, scores each (`../harness/picture_score.py`), keeps only the captures with at least 0.5 % clipped white after presented frame 1,500, and writes a line per capture to `shots.csv`. `--on-bad` takes a bug bundle and a 60-present GPU trace through the debug server the first time ten captures in a row are bad in one boot. A clean Kokiri Forest scene scores 0.0 %; the canopy shards of KNOWN-ISSUES KI-29 score 2.6-2.8 % |
| `TRACE=FILE replay.sh LABEL [ENV=VALUE…]` | Replays a recorded GPU trace (`.lxtrace`) offline (no game, no lock) with the `eden-cli` that `build.sh cli` makes, and counts speckled frames; checks its inputs first. A trace is recorded in a harness run with the debug server's `trace_record` call, as in [../statecheck](../statecheck/README.md), "Running it" |
| `msl_variant.py` | Makes `MVK_DIAG_OVERRIDE_DIR` swap pairs (`.orig.metal` / `.repl.metal`) to test edited Metal shader source without rebuilding MoltenVK |
| `../statecheck/mtlspy/mtlspy.m` | Metal logger injected into a replay (`libmtlspy.dylib`, built by `../statecheck/build.sh`): bindings, argument-buffer contents, `useResource`, raster state; can force state |
| `patches/moltenvk/0010-mesh-apply-the-pipeline-s-cull-mode-to-mesh-draws.patch` (repository root) | The fix (MoltenVK `MVKPipeline.mm`) |
| `specs/wall-burst.json` | The regression check: 30 scored screenshots at the cave wall, where Link stops at `WALL=(21.3, 109.95, 14.22)` (0 of 30 speckled expected). The investigation's own specs are not kept; their runs' `result.json` files hold them |

## Diagnosing a rendering fault

The order to work in when the picture is wrong (not slow). Each step is one or two harness runs. The known faults
are in [KNOWN-ISSUES.md](../../KNOWN-ISSUES.md); match a new one against them by its symptom first, as the same
fault has turned up under several names ("shards", "flakes", "flashing", "specks").

**1. Pin it down so a run can score it.**

- Note the save, Link's position and whether it shows while he stands still (a fixed per-pixel fault) or only while
  the view moves or from frame to frame (timing or uninitialised data).
- Make a run end at the spot: a spec's walk ends at a repeatable place (the 600-frame walk of
  `specs/wall-burst.json` ends at the Kokiri cave wall, x 21.3, y 109.9, z 14.2). Score it there with `at_end`
  bursts; check `at_end.stand.from_wall_m` in `result.json` before trusting one, since a run that stopped elsewhere
  proves nothing. `walk_shots` changes the walk, so use it only in a run of its own.
- Capture from the window (the default `"via": "window"`), not with the debug server's `screenshot`: that call
  renders the frame in step and gave 1 to 6 clean frames in 30 in an affected run.
- Judge a run by its burst count, never by one frame: about 1 frame in 30 comes out clean even in an affected run.
- Check the score against your eyes once (`sheet.png`). `whitecount.py` is tuned for white on foliage; another
  fault needs its own metric. For a fault that comes and goes between boots, the harness's `picture` score,
  `on_corrupt`, `cube_check` and `shotwatch.py --on-bad` catch the bad boot ([../harness/README.md](../harness/README.md)).

**2. Which layer.** One run each at the spot:

| Run | If the fault goes away |
| --- | --- |
| `EDEN_NX2_FORCE_MESH_FALLBACK=1` (every mesh shader emulated) | The native mesh path: go to 3 |
| A `capture_frame` with sampled textures (`at_end` `call`) | Pacing matters, or the capture path draws differently; not a race by itself |
| The same spot on another build (`../harness/harness.py apps make NAME`) | A fault on every build is not caused by the newest patch |

**3. Native mesh path**, in this order:

1. **State left over from the previous draw.** Compare the raster state Metal has at the faulty draw with what
   Vulkan asked for: [../statecheck](../statecheck/README.md) on a recorded trace, or `mtlspy` in a replay, which
   can also force state. A fault the same in every frame and boot that goes away through another pipeline type
   points here; the white specks were a cull mode left over from an earlier draw.
2. **Which programs.** `reject_each` groups of shader hashes at the spot until the geometry disappears; then
   compare native against emulated source for those hashes (dumps from `MVK_CONFIG_SHADER_DUMP_DIR`). Edited Metal
   source can be tried without a rebuild with `msl_variant.py`.
3. **Depth-equal passes.** Grass is drawn depth-equal against a pre-pass; if the two compute position differently,
   holes show. Test with `MVK_CONFIG_FAST_MATH_ENABLED=0` and `MVK_DIAG_INVARIANT`.
4. **Uninitialised outputs.** SPIRV-Cross's Metal mesh shaders keep per-primitive outputs in threadgroup memory that
   is never initialised; this predicts noise from frame to frame. Test with `EDEN_NX2_UNDEF_ZERO`.
5. **Provoking vertex** (KNOWN-ISSUES KI-21). Untested.

**What white on foliage means.** The scene target is cleared to a bright value, a depth pre-pass writes grass
depth, and colour is then drawn depth-equal, so white on foliage is a place where the pre-pass wrote depth and the
colour draw did not land: some blades give specks, all of them a flat white tuft. Pipelines still building give
the same picture (KNOWN-ISSUES KI-4): judge only after the status bar's build counter reaches zero.

**Memory tracking.** `EDEN_NX2_READ_TRAPS=0` and GPU accuracy High change how CPU reads of GPU-written memory are
caught. `EDEN_NX2_NO_REACTIVE=1` breaks colours by itself (KNOWN-ISSUES KI-10), so it is a known-bad reference,
not a clean test.

**Record it** in KNOWN-ISSUES.md with the symptom in the words seen on screen, the switch that isolates it and the
runs.
