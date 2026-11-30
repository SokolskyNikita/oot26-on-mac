# Tools

The rules for running the emulator (the harness by default, the lock, input through the debug server, only the
pinned app on the real folders) are in [../CLAUDE.md](../CLAUDE.md); they are for people as much as for agents.

| Folder | What it does |
| --- | --- |
| [harness/](harness/README.md) | Runs the game unattended through Lichii's debug server and compares settings, builds and patches: boots, loads a save by name, walks, stands, records frame times and pictures |
| [statecheck/](statecheck/README.md) | Replays a recorded GPU trace and checks, draw by draw, that Metal holds the raster state Vulkan asked for |
| [speckcheck/](speckcheck/README.md) | Screenshot bursts scored for white specks, and GPU trace replay with shader overrides |
| [diag/](diag/README.md) | Diagnostic capture: every diagnostic switch with its output and cost, readers for the stutter trace, the GPU profiler and sync trace, the JIT recordings and the periodic statistics, and capture specs |
| [lldb/](lldb/README.md) | Breakpoints in the game through Lichii's GDB stub: the logger the harness attaches, a spec that holds a game for it, and the rules that keep the guest from hanging |
| [jit-cache/](jit-cache/README.md) | The shared JIT code cache's test build steps and its full-clear run spec |
| [compile-time/](compile-time/README.md) | Times the pieces of one shader compile outside the emulator: SPIR-V to MSL, then Metal's library and pipeline compile |
| [perf/](perf/README.md) | The upscale-kernel tools and the threadgroup memory audit of the frame-time work |

The harness drives the game through Lichii's debug server and needs no controller server. Setting it up on a new
machine (the app, the frame hook, the master config, the save, a smoke test) is in
[harness/README.md](harness/README.md#setting-up-on-a-new-machine). Your dump of the game is found through
`OOT26_DUMP`, or in `dump/` in this repository or beside it.
