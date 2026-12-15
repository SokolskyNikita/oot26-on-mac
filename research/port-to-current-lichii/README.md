# The patch series on Lichii `nx2` `4a95ffd493`: the pinned build since 2026-12-15

**Question:** what does the series become on current upstream sources, and is the result at least as good as the
build pinned before it?

**Answer (2026-12-15):** the Lichii series is 9 patches on `nx2` `4a95ffd493`, the MoltenVK series 15 patches on an
unchanged base, and the build measures no worse than the one pinned before it (Lichii `d2ca32974d` with 7 patches,
MoltenVK with 12): with the shared JIT cache, walking 17.82 ms p50 against 18.34 ms, with clean pictures. That is not
a proven gain: `tools/harness/harness.py accept` accepted none of the comparisons. The owner waived the "clear gain"
rule for this one catch-up (decided 2026-12-15); the rule itself stands ([CLAUDE.md](../../CLAUDE.md), "Changing the
pinned build"). The patches are [`patches/lichii/`](../../patches/lichii/) and
[`patches/moltenvk/`](../../patches/moltenvk/), the ids are in [versions.lock](../../versions.lock).

| | |
| --- | --- |
| Lichii base | `zortos293/Lichii` `nx2` `4a95ffd493` (2026-12-14) |
| Lichii series | 9 patches, commit `f009929c14`, tree `7bc7b24810` |
| MoltenVK base | `main` `5189f8de86`, unchanged (upstream has not moved since 2026-10-13) |
| MoltenVK series | the 12 patches as before plus `0013`–`0015`, commit `aae6221404`, tree `100c198e6f` |
| SPIRV-Cross | `41c2648c` (2026-12-04), set by MoltenVK patch `0014` |
| Pipeline cache id | `41c2648c`; inputs hash `ad1f4f6b05217b6a` |
| Toolchain | built 2026-12-15 with clang 2100.4.1.1, macOS 27.2.1, cmake 4.5.1, Homebrew qt 6.12.1, ffmpeg 9.1, openssl@3 3.5.10, sdl3 3.4.22 (the full list in `versions.lock`) |
| Installed binaries | built from trees identical to the pinned ones, but on working branches with other commit ids: Lichii's window title and log say `ecc580dcd9-final`, where a build from `patches/` says `f009929c14-gold` |
| The build before | kept at `build/keep/gold-d2ca32974d-lichii.app` (local, not tracked; `/Applications/lichii.app.before-20261215-055603` is the same app) |

## The Lichii series

| Patch | What | Relation to the series on `d2ca32974d` |
| --- | --- | --- |
| `0001-Mesh-demotion-shared-64-bit-exchange-and-Apple-arm64` | The parts of Lichii PR #1970 (HyperCed, still open, head `288a8c7d86`) the Mac build needs: mesh programs over the threadgroup memory limit emulated (`mesh_fallback_limits.h`, `EDEN_NX2_MESH_NATIVE_ALWAYS`), the mesh shader property chain, the spin-locked 64-bit shared exchange, the Apple arm64 wall clock (reads `cntvct_el0`) | Replaces the squash of the whole PR. What was left out: below |
| `0002-vulkan-demote-a-mesh-program-only-when-its-native-MS` | Demote a mesh program only when its native threadgroup memory exceeds the device limit | unchanged |
| `0003-native-mesh-NaN-guard-for-unwritten-vertices` | Every vertex position starts as NaN on the native mesh path | Same purpose, rewritten for upstream's new mesh prologue: the compute path has its own helper now, and the patch adds the NaN stores to the native path, branch-free, with the vertex index clamped to the last vertex |
| `0004-core-JIT-invalidation-entry-points-for-the-debug-too` | The System-level JIT invalidation calls, the debug server's `jit_clear`, `EDEN_NX2_JIT_FLUSH_ON_STALL` | unchanged |
| `0005-path-60-frame-trace-CPU-widening-of-8-bit-indices-an` | The frame trace (`p60_trace.h`, `P60_SYNC_TRACE`), CPU widening of 8-bit indices on MoltenVK (`P60_UINT8_HOST`, on unless `=0`), `P60_RUN_AHEAD` | Smaller: upstream now has the shuffle-free upscaler multiply and accepts MoltenVK's list-indirect limit itself, so `P60_HMMA_MEM` and `P60_LIST_INDIRECT` do not exist; the bilinear stand-in upscaler `P60_OOT_BILINEAR` is not in the build |
| `0006-dynarmic-arm64-one-A64-code-cache-shared-by-a-proces` | One A64 code cache shared by a process's cores on arm64 ([shared-jit-cache](../shared-jit-cache/README.md)) | Re-ported: uses upstream's code-page cache, its invalidation generation counters and its `fastmem_faults` field (upstream took the x64 shared cache in commit `8ff6f22848`, a port of PR #3166), extends upstream's x86-64-only hooks to arm64, and is adapted to upstream's compacted arm64 block metadata (#2904). Now also carries the shared-cache tests (`src/dynarmic/tests/A64/block_table.cpp`, `jit_cache_replay.cpp`, the arm64 cases in `src/tests/core/jit_shared_cache.cpp`). Still switched on only by `EDEN_NX2_SHARED_JIT_CACHE=512`. KI-15 (no `ISB` on the other cores after a full clear) is unchanged |
| `0007-vulkan-P60_RENDER_THREAD_MVK-1-lets-the-render-threa` | `P60_RENDER_THREAD_MVK=1` lets upstream's GPU render thread (setting `render_thread`, default on) run on MoltenVK, which upstream excludes in `Scheduler::DeviceSupportsRenderFollower`. Off by default | new |
| `0008-cpmfile-ten-fetched-libraries-at-their-newest-versio` | httplib v0.70.0, VulkanMemoryAllocator v3.5.0, sirit v1.0.7, SimpleIni v4.28, Opus `8d6e81ca73`, cubeb `a68c257442`, QuaZip `2e2d636c84`, enet `5a9c537fd4`, frozen `6791f856c7`, cpp-jwt `365dcc9b84` | new; two libraries stay at Lichii's pins (below) |
| `0009-nup-let-Add-Ons-switch-off-a-NUP-s-bundled-updates` | Lichii PR #2672 (ours, open upstream; head `dba11d7e29`): the Add-Ons tab lists a `.nup`'s bundled updates, and the loader boots the newest one left on, else the base. With `Update` among the title's switched-off add-ons the dump boots as game 1.0.0 (main build id `33FA6C2C…`); left on, it is 1.1.1 as before (run ab-20261215-065037, local). On 1.0.0 the harness's own drivers stop at the title (they read 1.1.1's memory layout); sloperinaGZ's remote control on a held game loads a save there (`tools/harness/README.md`, "The game version") | new |

Tests on the new base: `dynarmic_tests` 151 cases, 0 failed; `jit_shared_cache_tests` 7 cases, 0 failed.

### What upstream now does itself

| Upstream | What it does | What it replaces in the series |
| --- | --- | --- |
| Lichii PR #3246 | Skips unchanged native uniform bank uploads with a hash per bank | Lichii PR #1902 (Terobyte, still open), which did the same and is no longer carried |
| Lichii PRs #2772 and #2779 | The upscaler's tensor multiply staged through workgroup memory (`software_hmma_stage`) | Our shuffle-free multiply (`P60_HMMA_MEM`). Whether upstream's output is bit-identical to ours was not compared |
| (no PR number recorded) | Accepts MoltenVK's limit for list-indirect draws | Our list-indirect switch (`P60_LIST_INDIRECT`) |
| commit `8ff6f22848` (a port of PR #3166) and #2904 | The shared x64 JIT cache, code-page cache and generation counters; compacted arm64 block metadata | Patch `0006` builds on them instead of its own versions |
| Lichii PR #2254 | Its own Hypervisor CPU backend (`cpu_backend=2`) | PR #1970's backend, which is not taken. Upstream's hangs every boot and is not used ([KNOWN-ISSUES.md](../../KNOWN-ISSUES.md), KI-11; [wip/hypervisor](../../wip/hypervisor/README.md)) |
| Lichii PR #2263 | Inside an app, Lichii reads its switches file only from `Contents/Resources/nx2_switches.txt` | `build.sh` writes it there. The file takes `EDEN_NX2_*` and a few named switches only (`src/lichii/nx2_switches.h`), so `P60_*` switches go in the environment |
| Lichii PRs #2536 and #3294 | #2536 fixes the fence thread / GPU back thread deadlock (KI-31); #3294 a second deadlock under the buffer cache lock | KI-31's planned patch. Three held boots with about 25 spawns were clean on this build (below) |

New upstream settings that matter here: `render_thread` (default on; refused on MoltenVK unless
`P60_RENDER_THREAD_MVK=1`), `skip_unbuilt_mesh_draws` (default off), `use_graphics_pipeline_library` (default off).

### What was left out of PR #1970

Its Hypervisor backend (`src/core/arm/hvf/`; upstream has its own), sparse textures and tile release (they need sparse
binding, which our MoltenVK from Khronos `main` does not have: `vkQueueBindSparse` returns "Sparse binding is not
supported"), the macOS commit room (texture-cache memory pressure; it fires only at a footprint of about 45 GiB on this
48 GiB Mac), the per-submission buffer usage tracking and its barrier, and the profile counters. The wall clock change
is active on every Mac, not only under the Hypervisor; its gain was never measured on its own.

## The MoltenVK series

The 12 patches as before, plus:

- `0013-mesh-subgroup-stages-as-MoltenVK-PR-2842-head-b93bde`: the subgroup-stage lines as PR #2842's head `b93bdef3`
  has them (the same bits on Apple silicon), replacing the three lines patch `0004` added.
- `0014-SPIRV-Cross-at-main-41c2648c-the-mesh-position-pass-`: SPIRV-Cross at `41c2648c` (2026-12-04). SPIRV-Cross
  now flips Y for mesh position outputs itself (its PR #2757) but leaves out the clip-space depth fixup, so the mesh
  position pass in `MVKShaderModule.mm` (from patch `0005`) adds the depth fixup always and the Y flip only when
  SPIRV-Cross did not. Seen in the game: every mesh shader got the fixup, none lacked the expected line, the slim
  texture pass (patch `0012`) never fell back, and the picture was correct. The generated source changes, so the
  pipeline cache id is `41c2648c`.
- `0015-SPIRV-Headers-SPIRV-Tools-and-cereal-at-their-heads-`: SPIRV-Headers `7944ae8122`, SPIRV-Tools `00be4b3072`,
  cereal `22a1b369f3`.

## Where the libraries stop at older versions

- **Vulkan headers.** Lichii keeps the Vulkan headers and utility libraries at its own v1.4.345: v1.4.371 drops the
  portability subset declarations Lichii and MoltenVK use. MoltenVK keeps Vulkan-Headers, Volk and Vulkan-Tools at
  its own pins: MoltenVK `main` does not compile against the newest Vulkan-Headers
  (`VkPhysicalDevicePortabilitySubsetFeaturesKHR`).
- **zstd** stays at Lichii's pin: 1.6.0 drops `ZSTD_copyCCtx` and `ZSTD_copyDCtx`, which the prebuilt `nxformat`
  library links.

## Measured (2026-12-15)

Apple M4 Pro, harness, the fixed stick route (`"walk": "route"`), 600-frame phases. Run folders are local run data,
not tracked.

**Against the build before, Kokiri Forest** (run ab-20261215-021322, mean of 3 alternating rounds):

| Build | Walk p50 | Walk p95 | Walk p99 | Stand p50 | Load | Footprint |
| --- | --- | --- | --- | --- | --- | --- |
| Build pinned before (`d2ca32974d` + 7, MoltenVK + 12) | 18.34 ms | 23.76 ms | 35.24 ms | 17.24 ms | 37.2 s | 20.5 GB |
| The same source rebuilt with the 2026-12-15 toolchain | 18.35 | 23.90 | 33.91 | 17.13 | 38.0 | 20.5 |
| `nx2` `4a95ffd493` + patches `0001`–`0005` (private JIT caches) | 18.88 | 29.06 | 47.82 | 17.12 | 40.0 | 20.1 |
| `nx2` `4a95ffd493` + patches `0001`–`0006` (shared JIT cache) | 17.82 | 22.88 | 33.28 | 16.65 | 39.0 | 18.8 |

`harness.py accept` accepted none of the three against the build before (no lower bound above 1.1). In this batch the
harness's picture score flagged every run, the build before's too: the two lanterns in view where the fixed route
ends put the vivid-pixel share at 0.17–0.22 %, over the 0.15 % limit. The pictures were clean by eye.

**The render thread on MoltenVK** (run ab-20261215-030409, rounds 2 and 3 only, because round 1 ran on a loaded Mac;
mean of 2):

| Map | Build | Walk p50 | Walk p95 | Walk p99 | Stand p95 |
| --- | --- | --- | --- | --- | --- |
| Kokiri Forest | build pinned before | 18.52 | 25.22 | 34.08 | 19.92 |
| Kokiri Forest | new base, render thread refused (default) | 18.66 | 25.76 | 38.24 | 19.96 |
| Kokiri Forest | new base, `P60_RENDER_THREAD_MVK=1` | 18.52 | 25.71 | 39.81 | 23.71 |
| Hyrule Field | build pinned before | 17.38 | 23.51 | 40.04 | 17.81 |
| Hyrule Field | new base, render thread refused (default) | 17.26 | 22.42 | 35.74 | 18.43 |
| Hyrule Field | new base, `P60_RENDER_THREAD_MVK=1` | 16.87 | 24.26 | 44.39 | 19.15 |

The render thread ran in 9 boots on MoltenVK with a correct picture and no crash, and gained nothing outside the
spread between rounds. The switch stays in the build, off.

**The full build, four maps** (run ab-20261215-033420: both series, in a private data root, the stutter trace on, one
run a map after a discarded first visit): walk p50 (p95) Kokiri Forest 18.57 ms (24.19), Hyrule Field 18.44 (23.12),
Gerudo Valley 16.55 (18.53), Castle Town 21.67 (26.76). All pictures clean; the JIT totals lines show one shared
cache. Hyrule Field without the stutter trace, run after it, two runs each: the full build 16.87 and 17.16 ms; the
new Lichii base with the MoltenVK pinned before 16.99 and 17.14 ms. The MoltenVK changes and the library bumps were
not compared with the build pinned before beyond this.

## The first boot of a new Lichii

On its first boot from a pipeline file an older Lichii wrote, the new Lichii logs "Uncached read texture type" and
"Uncached read texture pixel format" errors (98–164 seen) and builds those pipelines again during play; they are gone
on the next boot.

A test app's first boot from an empty Metal cache took 78–105 s with the new Lichii and the previous cache id, and
213 s with a new cache id.

How a Lichii build treats records another build wrote (read at `d2ca32974d`; not re-read at `4a95ffd493`): Lichii
stamps its shader sources at build time (`LoweringStamp`, `EmissionStamp`; `src/video_core/CMakeLists.txt`,
`CMakeModules/GenerateShaderLoweringStamp.cmake`). Every stored program record with another build's stamp is lowered
again at boot and rewritten with this build's stamp, and the other build then does the same in reverse; with
"precache shaders" on, the precache marker is rebuilt the same way. Nothing is deleted for a stamp mismatch, but the
caches are rewritten. So a build other than the installed one runs only in a private data root under its own
bundle id (`tools/harness/harness.py apps make NAME --home`), never on the shared folders.

How the data directory is chosen (`src/common/fs/path_util.cpp`, read at `d2ca32974d`): if
`<working directory>/user` exists, everything lives in it (portable mode; on macOS the working directory, not the
binary's folder); otherwise `XDG_DATA_HOME`, `XDG_CACHE_HOME` and `XDG_CONFIG_HOME` (absolute paths only), each with
`/lichii` appended, defaulting to `~/.local/share`, `~/.cache` and `~/.config`. The config file can redirect single
folders, so a copied `qt-config.ini` must be checked for absolute paths. Metal's cache is per bundle id, outside
both.

## Not verified

- **KI-31**, the deadlock that #2536 fixes: expected fixed by the base. Evidence so far: about 25 actor spawns by sloperinaGZ in three held boots on 2026-12-15 (holds ab-20261215-061247, -065745 and -070341, local run data: Hyrule Field, Lost Woods, Kokiri Forest), none hung and no "Waited N s for the GPU thread" line in the logs. The build pinned before hung in 10 of 35 boots with spawns; the 15-boot test
  in [wip/fence-read-deadlock](../../wip/fence-read-deadlock/README.md) has not been run.
- Frame times of the installed build on the real folders on a quiet Mac: the runs after the install were taken
  under load (Hyrule Field walk 18.2–19.4 ms, standing 16.6–16.7 ms; `TRACKER.md`, "Open").
- Cold-boot time of the new build against the build before, beyond the single boots above.
- The MoltenVK changes and the library bumps on their own, beyond the Hyrule Field pair above.
- Areas other than Kokiri Forest, Hyrule Field, Gerudo Valley and Castle Town.

## Notes for the next move

- `build/src/lichii` is a partial clone whose config has lost its promisor settings, so a plain `git fetch` in it
  or in a copy fails with "pack has 1 unresolved delta". `git config remote.origin.promisor true` and
  `git config extensions.partialClone origin` make the fetch work.
- `build.sh` applies a series with the author as committer and `--committer-date-is-author-date`, which reproduces
  the commit ids in `versions.lock`; a series made on another branch gets other ids, as the installed binaries did.
