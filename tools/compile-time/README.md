# compile-time: where a shader compile spends its time

Small tools for timing the pieces of one shader compile outside the emulator: SPIR-V to MSL in SPIRV-Cross, then
Metal's library and pipeline compile. What they found is in [../../TRACKER.md](../../TRACKER.md) under "MoltenVK and
shader compilation": Metal is 96.9% of about 559 ms for one real vertex and fragment pair, no compile option moves
it much, and Lichii's cache holds 2,231 pipelines for 330 fragment programs.

| File | What it does |
| --- | --- |
| `mtltime.swift` | times the Metal half of a compile the way MoltenVK drives it: `mtltime VS.metal FS.metal [safe\|relaxed\|fast]` |
| `mtlx.swift` | cold-compile timings for a vertex and fragment MSL pair with variants (optimisation, language version, math mode, parallel, second pipeline) |
| `mtlconc.swift` | whether Metal compiles several shaders at once: K renamed copies of a pair compiled concurrently |
| `variants.py` | writes the MSL variants the checks use, from `out/F.metal` and `out/f_opt.metal` (see its header) |
| `variants_in_cache.py` | how many graphics pipelines Lichii's cache holds per fragment program, and what differs between pipelines that share one |
| `lichii_cache.py` | reads Lichii's shader cache v2 (`lichii-cache.v2.bin`): its live records and the program records' native code. `python3 lichii_cache.py CACHE.bin [--dump DIR]`; the shader-compare scans import it |
| `main_timed.patch` | timers for Lichii's shader-sweep driver (`tools/shader-sweep/main.cpp` at Lichii `6762d50974`, GPL-3.0-or-later): adds `ms_lower`, `ms_cfg`, `ms_translate` and `ms_spirv` to each JSON line it prints |

The inputs are shaders dumped from the game (`MVK_CONFIG_SHADER_DUMP_DIR`), which are not in this repository. Build
the Swift tools with `swiftc -O NAME.swift -o NAME`. For the timed sweep, apply the patch in a Lichii checkout
(`git apply main_timed.patch`) and build the `shader-sweep` target, which Lichii's CMake defines only with
`-DENABLE_DEBUG_TOOLS=ON`.
