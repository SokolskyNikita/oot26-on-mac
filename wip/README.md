# Unfinished threads

Work that stopped before its question was answered. Each folder's README says where it stands and what the next step
is. A thread with an idea still worth doing also has a row under "Open" in [../TRACKER.md](../TRACKER.md), and a
fault of the pinned build a row in [../KNOWN-ISSUES.md](../KNOWN-ISSUES.md); the State column names them. A thread
that finishes moves to `research/`.

| Folder | Question | State |
| --- | --- | --- |
| [shader-prebuild/](shader-prebuild/README.md) | Can the game's shaders be built before play, so a first visit does not stutter? | Yes in a test build: compile work in a first visit 175.6 s → 7.3 s with a small predicted file. The full file overflows Metal's 1 GiB shader cache; a file that fits was never tested. Not being worked on; the local data was not kept, so the folder holds the findings. TRACKER "Prebuilt shaders" |
| [hypervisor/](hypervisor/README.md) | Can Lichii's Hypervisor CPU backend, which runs guest code natively, replace the JIT? | Stopped by the owner on 2026-11-23; kept as the record. The render race is found and fixed and the backend walks faster than the JIT (17.5 ms against 22 ms) and loads twice as fast, but 2 of 26 boots had a corrupted picture; the read-path fix has booted once and is not tested against it |
| [walk-tail/](walk-tail/README.md) | What makes the slow frames of a walk at p95 and p99, and which can the emulator remove? | The p95 frames are busier frames, not hitches. The p99 frames have three causes: JIT first-touch compiles, a GPU command buffer that stalls between two passes, and the next frame arriving late; the last two drop by about half or more with other programs closed. What holds the GPU and the cores in those stalls is not found. TRACKER "Walk tail" |
| [shader-compile-cost/](shader-compile-cost/README.md) | Where does a cold shader compile spend its time, and can it be made 2× faster? | Apple's compiler is 97% of 311 ms for a median shader. Slim texture classes are in the pinned build: cold boot 95.7 → 70.0 s with identical GPU code. About 2,400 compiler settings give nothing more without changing results. Open: the race that blocks concurrent compiles (about 6×), writing Apple's bitcode directly (about 3×). TRACKER "Apple bitcode written directly" |
| [fence-thread-crash/](fence-thread-crash/README.md) | Why did Lichii die with SIGSEGV on its GPU fence thread? | Seen once (2026-11-23); not investigated. The crash report is kept locally. KNOWN-ISSUES KI-30 |
| [fence-read-deadlock/](fence-read-deadlock/README.md) | Why does Lichii freeze with "Waited N s for the GPU thread to submit tick"? | Answered: the fence thread and the GPU back thread deadlock, in upstream's code; upstream's fix (PR #2536) is not in the pinned build. Open: adopt it and test it. KNOWN-ISSUES KI-31 |
| [harness-one-command/](harness-one-command/README.md) | What is left of making `tools/harness/harness.py` the one command? | Two items: `play` with a controller, and whether sloperinaGZ scripts really cost the walk 0.28 ms of p50 |
| [lichii-sync/](lichii-sync/README.md) | What would syncing the pinned build with a newer upstream Lichii change, and what is there to decide? | A read-only analysis of 2026-11-23; the sync was stopped the same day (no clear gain). Parked for a later attempt |
| [rng-seed/](rng-seed/README.md) | Does Lichii's `rng_seed` make the game's random generator repeat? | No: seeded boots do not share a stream. Open: where the game seeds its global generator |
| [walk-repeat/](walk-repeat/README.md) | Does the same input from a load give the same Link? | No. Every boot is bit-identical for 28 frames of a walk started 1000 frames after the load; on frame 29 one ground contact comes out one of two ways and the walk ends about 0.5 m apart. Not the random generator, the start frame, the animation, `rng_seed` or CPU accuracy. Havok's body ids differ every boot (the load creates bodies in a different order), the leading cause. Open: a boot with identical body ids (single core did not load) |
| [switch2-macos-sdl/](switch2-macos-sdl/README.md) | How does SDL3 on macOS see a Switch 2 Pro Controller? | Answered for the SDL the pinned app links (a plain joystick, no sensors) and for a newer SDL build (a gamepad with gyro). Open: why a cold-plugged pad sometimes reads as every input held on the newer SDL |

`<thread>/local/` holds build trees and run data. It is not tracked. `canopy-shards/` holds only such local data:
frame captures of the canopy shards of KNOWN-ISSUES KI-29.
