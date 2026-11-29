# Syncing the pinned emulator with upstream: what changes, what to decide, what only runs can settle

Read-only analysis of 2026-11-23. Nothing was rebased, built or run. The sync was stopped the same day (no clear
gain); this is kept for a later attempt. The full audit of the 138 upstream Lichii commits is [upstream-commits.md](upstream-commits.md); the other
findings are below. Tags: **[code]** read from the source (file:line at the commit named), **[needs run]** only an
emulator run can settle it.

| Part | Pinned on 2026-11-23 | Upstream at the analysis | New |
| --- | --- | --- | --- |
| Lichii `nx2` | `d2ca32974d` + 7 patches | `148dd9c3c4` (2026-11-24) | 138 commits, 516 files |
| dynarmic (in Lichii) | same | same | 2 commits (#2315, #2248), both x86-64 only |
| MoltenVK `main` | `5189f8de86` + 11 patches | `5189f8de86` | none |
| SPIRV-Cross | `98cbb7c0` | `main` | 6 commits |

## Decisions for the owner

1. **Which Hypervisor backend to carry** (section 1). Upstream merged its own (#2254); PR #1970 carries the one the
   owner measured. They cannot both take `cpu_backend=2`.
2. **How to split `0001`** (PR #1970): keep its mesh demotion group (needed), drop or keep the rest (section 2).
3. **The per-submission buffer tracking and its barrier** from PR #1970: keep (adapted), or go back to upstream's
   tracking. Settled by a run (section 2.3).
4. **MoltenVK:** take PR #2842's new head and drop three lines of `0004`; leave SPIRV-Cross (section 4).

## Proposed series (owner's direction: upstream's Hypervisor, our shared JIT cache)

PR #1970 stops being carried as a squash. Three subsets of it, cut from its diff (`aa423acb17..288a8c7d86`) by file
and applied to `148dd9c3c4` with `git apply --3way` (checked 2026-11-23), become our own commits, credited to the PR:

| # | Commit | Content | Conflicts on `148dd9c3c4` |
| --- | --- | --- | --- |
| 0001 | Mesh demotion from PR #1970 | `vk_pipeline_cache.cpp`, `vulkan_device.{cpp,h}`, `mesh_fallback_limits.h`, the shader recompiler pieces `0002` relies on (`SharedAtomicExchange64LockSize`), test; 11 files, +316 −8 | `vulkan_device.cpp` (keep both chains), `mesh_fallback.cpp` (signature trap, 2.2) |
| 0002 | Per-submission buffer usage tracking from PR #1970 | `vk_buffer_cache.{cpp,h}`, `vk_scheduler.cpp` barrier; 3 files, +24 −4 | `vk_buffer_cache.cpp`: adapt for the arena (2.3) |
| 0003 | WallClock from PR #1970 | `cpu_features.{cpp,h}`; +5 −3 | none |
| 0004–0009 | Our `0002`–`0007` as now | | `0003` re-indent, `0005` three, `0007` `fastmem_faults` |

Dropped: the PR's Hypervisor backend, sparse arrays and tile release, macOS commit room, profile counters and
`source_location` plumbing, the "Large image" log, the MoltenVK bundle, its tools and `AGENTS.md` row. With the
backend dropped, `0006` applies cleanly and `0007` (shared JIT cache) conflicts only in `A64/config.h`; its
`k_process.cpp` hunk applies cleanly on upstream. Plus the `build.sh` switches-file path. `cpu_backend=2` now means
upstream's backend; the default stays Dynarmic with the shared cache. `wip/hypervisor/` stays as the record of PR
#1970's backend.

Checked: no identifier that the kept subsets or our patches add or use is defined only in the dropped part of the PR
(a scan of added lines against `148dd9c3c4`; the compile is the final check).

## Merge plan and fallbacks

### Plan A (most likely)

**Pins.** Lichii `nx2` head at the start of the work (`148dd9c3c4` today; `nx2` moved 138 commits in five days, so
re-run the conflict check on whatever head is taken, and do not chase later heads mid-port). MoltenVK base unchanged.
SPIRV-Cross unchanged.

**Lichii series** (branch `gold-next` in a separate clone, as in the previous port):

| # | Commit | Source |
| --- | --- | --- |
| 0001 | Mesh demotion | PR #1970 subset (11 files) |
| 0002 | Per-submission buffer usage tracking, arena-safe (2.3) | PR #1970 subset (3 files), adapted |
| 0003 | Apple arm64 WallClock | PR #1970 subset (2 files) |
| 0004 | Demote a mesh program only when its native MSL threadgroup memory exceeds the limit | our `0002` |
| 0005 | PR #1902 | our `0003` (re-indent) |
| 0006 | NaN guard | our `0004` |
| 0007 | path-60 | our `0005` (three small conflicts) |
| 0008 | JIT invalidation entry points | our `0006` |
| 0009 | Shared A64 code cache | our `0007` (`fastmem_faults` merged) |

**MoltenVK series:** `0001` re-squashed from PR #2842 head `b93bdef3`; `0004` without its three subgroup lines; the
rest unchanged. Cache id `04ac9bef` and the inputs hash stay.

**`build.sh` and docs:** the switches file to `Contents/Resources/`; the five docs that name the old path; new ids in
`versions.lock`.

**Gates, in order** (each must pass before the next):

| Gate | Check | Pass |
| --- | --- | --- |
| G1 Build | `build.sh` flags, Lichii and MoltenVK | 0 errors |
| G2 Tests | `dynarmic_tests` (with the shared-cache cases); Lichii `tests` target for `mesh_fallback.cpp` and `submission_policy` | All pass; every `EmitProgram` call reviewed for the `u32` trap |
| G3 First boot, private data root with copied caches | Log | Switches file read (`EDEN_NX2_SHARED_JIT_CACHE=512`, one shared cache in the JIT totals); MoltenVK pipeline file accepted; re-lowering pass reported once; no "Threadgroup memory size … exceeds"; mesh demotions logged for the foliage programs; sloperinaGZ splash and menu |
| G4 A/B against `gold` | Kokiri Forest and Gerudo Valley, 600-frame phases, 3 runs each, `MVK_FRAMEPROF`; pictures looked at | Walk and standing medians within ±1 ms; p95 not worse; pictures clean |
| G5 Variants | Builds without `0002`, without `0003` | Keep each only if it is no worse than without |
| G6 Promote | Export patches, `versions.lock`, `TRACKER.md`, `KNOWN-ISSUES.md` (no sparse binding), install, `pinned-validate` on the real folders | Same as G4 on the real folders |

The upstream Hypervisor (`cpu_backend=2`) is a separate track after G6; it does not gate adoption, because the default
stays Dynarmic with the shared cache.

### Fallbacks

| If | First response | Then | Last resort |
| --- | --- | --- | --- |
| G1: a kept subset needs something from the dropped part | Take the missing piece from the PR diff into the subset commit, recorded | — | Full squash minus the `hvf/` backend and its settings/CMake/`memory.cpp` hooks |
| G1/G2: the arena-safe tracking (0002) is hard to get right | Drop 0002 (upstream's tracking is safe as is) | Measure what it cost in G4 | — |
| G2: shared-cache tests fail | Recheck the `fastmem_faults` merge and the process-wide invalidation counter against upstream's `arm_dynarmic_64.cpp` | Build `dynarmic_tests` at `gold` for comparison | Ship without the shared cache (`EDEN_NX2_SHARED_JIT_CACHE` unset): works, but the walk hitches of TRACKER row 18 return |
| G3: foliage missing or threadgroup errors | Check the demotion log lines and `EDEN_NX2_MESH_TG_LIMIT` | `EDEN_NX2_MESH_NATIVE_ALWAYS` off; compare the demoted set with `research/mesh-threadgroup-memory/mesh-shader-sizes.csv` | Carry the PR's whole pipeline-cache diff |
| G3: switches not read | Path in `build.sh`; `strings` on the binary for the reader | — | — |
| G3: pictures wrong or draws missing | Find the commit: #2384, #2421, #2296, #2305, #2416 are the candidates; revert one at a time in a diagnostic build | Root cause, fix in source, report upstream | Stay on `gold` |
| G4: frame time worse by more than 1 ms | `MVK_FRAMEPROF` and `EDEN_NX2_GPU_PROFILE` for submissions per frame and render-pass ends; `EDEN_NX2_FLUSH_DRAWS` to move #2481's thresholds | A diagnostic build with #2481's pass-boundary rule reverted (`submission_policy.h`), then #2237/#2247 | Bisect the upstream range (138 commits: about 7 builds); or take an earlier base, e.g. before #2425 |
| G4/G5: a crash or a hang | Log and stutter trace; repeat once | Bisect as above | Stay on `gold` |
| MoltenVK `b93bdef3` misbehaves | Keep the pinned MoltenVK series (independent of the Lichii port) | — | — |
| Harness or debug server breaks | Upstream says its tools are unchanged; fix the harness side | — | — |
| Anything not fixable in reasonable time | `gold` stays installed and untouched until G6; `build/keep/` has the previous apps | — | — |

**Hypervisor track** (upstream backend, after G6):

| Result | Next |
| --- | --- |
| "Hypervisor unavailable" in the log | Read which condition failed (`memory.cpp:74-82`) |
| Data abort or a hung guest thread | As feared (section 1): report upstream with the log; the fix is the interpreter path (port PR #1970's, 150–250 lines) |
| Runs, slower than the JIT | Count exits and global pauses (add counters); decide whether the interpreter port is worth it |
| Runs, faster | Ten boots with every picture scored, then a 5-minute walk; a candidate for the default only after that |

## 1. The two Hypervisor backends

Upstream `src/core/arm/hypervisor/` (#2254, `HAS_HYPERVISOR`, `CpuBackend::Hypervisor`) and PR #1970
`src/core/arm/hvf/` (`HAS_HVF`, `CpuBackend::Hvf`) are independent implementations (`arm_hvf.cpp` 808 lines and
`arm_hypervisor.cpp` 531 lines differ on 1,085 lines). The PR's `hvf/` files are byte-identical to `gold`.

| | Upstream #2254 | PR #1970 |
| --- | --- | --- |
| VM | One per application process, released at process end (`memory.cpp:72-89`, `k_process.cpp:1328-1336`) | Static singleton, never destroyed (`hvf_vm.cpp:66-76`) |
| vCPUs | One per guest core; multicore required; reload with Dynarmic if setup fails (`cpu_manager.cpp:40-58`, `core.cpp:587-596`) | One per host thread; runs single-core too |
| Fastmem | Off while the VM exists (`memory.cpp:91`) | Required; the guest tables mirror the fastmem arena (`HostMap`/`HostUnmap`/`HostProtect`) |
| Execute permission | Kept (UXN on non-X pages) | Ignored: every mapped page executable (`hvf_vm.cpp:38-46`) |
| Page-table changes | Every Map/Unmap/Protect pauses all vCPUs, broadcast `TLBI VMALLE1IS` (`hv_vm.cpp:190-290`) | PTEs written live; vCPUs kicked only when access is removed; local `TLBI VMALLE1` |
| GPU-cache tracking | Own page state `nce_pages`, changed under `nce_page_mutex`, which the fault handler also takes (`memory.cpp:593-691`, `1238-1247`) | The fastmem state, mirrored; protect happens before marking, no lock shared with the handler (`memory.cpp:565`, `576-600`) |
| Store to a GPU-cached page | Invalidate the GPU caches for that 4 KiB page, page becomes writable, retry; if it stays protected, `DataAbort` and the guest thread is suspended (`memory.cpp:1230-1280`, `arm_hypervisor.cpp:333-336`) | Interpreted through the NCE interpreter; page stays cached (`arm_hvf.cpp:636-648`) |
| Load from a GPU-cached page | Download the whole page, mark read-ready; re-armed by every `RasterizerArmReadTraps`, reactive flushing or not (`memory.cpp:711-727`, `1262`) | One-byte read, then the whole page opened; under reactive flushing never re-armed until it leaves the cache (`memory.cpp:633-649`) |
| SVC vectors | Park x0 before `hvc`, because Hypervisor.framework services an `hvc` whose x0 looks like an SMCCC id (`hv_vm.cpp:40-48`) | `hvc` with the guest's x0 live (`hvf_vm.cpp:103-107`) |
| Preemption | `hv_vcpus_exit` + 1 ms virtual-timer heartbeat | `hv_vcpus_exit` only |
| Unresolvable access | Fail closed: thread suspended | Follows `cpuopt_ignore_memory_aborts` (on in the owner's config): instruction skipped |
| Statistics | None (no exit counters, nothing to `Nx2ThreadStats`) | `EDEN_NX2_HVF_STATS`, `Nx2ThreadStats` |
| Tests | 7 synthetic tests; "the null renderer cannot exercise a tracked write trap" (`arm_cpu_guest.md`) | None |
| State | Merged 2026-11-19 | Open, conflicting |

**The owner's known faults** ([`wip/hypervisor/`](../hypervisor/)):

- The race that made a page writable between protecting it and marking it cached: **cannot happen upstream**
  (one lock over both, and the handler never grants more than base ∩ tracking) **[code]**. Patches 01/02 and
  `ReprotectIfCached` have nothing to fix there.
- The read-open suspect for the ~1-in-12 corrupt boots: **mostly addressed upstream** (whole-page download, re-armed
  on every buffer-cache arm) **[code]**. Remaining gap: texture-cache GPU writes never re-arm a page.
- The loop runner: not needed upstream for stores (one exit per page per caching cycle), but each such exit costs a
  GPU invalidation, possibly a synchronous wait on the GPU thread, and two global pauses **[code]**.

**The main risk upstream:** PR #1970 started with upstream's invalidate-and-retry model and switched to interpreting
in `f57a3a9266` ("hypervisor: freeze after a while"), for pages that "must stay protected (GPU-written data the buffer
cache keeps tracked)" (its doc diff, checked). Upstream turns that case into `DataAbort` and a suspended thread
(checked, `arm_hypervisor.cpp:333-336`).

**A possible PR #1970 bug:** an SVC whose first argument is a pointer in the SMCCC range (0x84xxxxxx) could be
serviced by Hypervisor.framework and skipped silently **[needs run]**.

**Carrying both:** renumber one enum (a config with `2` then switches backend), reconcile opposite designs in
`memory.cpp`, one signing step; the PR's never-destroyed VM blocks upstream's until a restart. **Dropping PR
#1970's backend** loses the measured speed path (17.5 vs 22 ms walking, no walk hitch), the interpreter, the stats
and patches 01–03; none ports as text. Porting the interpreter to upstream's backend (for the loop runner and
`EDEN_NX2_HVF_INTERPRET_READS`) is about 150–250 lines plus the interpreter in the macOS build.

Unaffected under either: debug-server reads (`GetPointerSilent`, no download), harness input, sloperinaGZ (plain
SVCs, IPS at load), patches `0006`/`0007`. Settings: both select with `cpu_backend=2`; both default to Dynarmic on
macOS; the owner's config meets upstream's extra conditions (multicore, Normal clock, `sync_core_speed=false`,
gdbstub off).

## 2. PR #1970 outside the Hypervisor

Its diff is line-for-line the pinned squash; the head only moved by rebase.

### 2.1 What it is made of, on this setup

| Piece | Commits | On our setup | Upstream equivalent | Verdict |
| --- | --- | --- | --- | --- |
| Mesh demotion (programs over the threadgroup limit emulated), `EDEN_NX2_MESH_NATIVE_ALWAYS`, workgroup-memory estimate in `mesh_fallback_limits.h` | `329ca37d0d`, `f6c0d73f84` (part), `8b48f4f3b9` (part), `e80a7548f0`, `246203132c` | Active; `0002` builds on it | None: upstream emulates only when `VK_EXT_mesh_shader` is absent | **Keep** |
| No explicit workgroup layout for mesh; spin-locked 64-bit shared exchange | `e8fa7bf1f9`, `f8c557a13e` | No-op: our MoltenVK has neither feature (`MVKDevice.mm:181-182`); same SPIR-V | None | Harmless |
| Sparse arrays and compressed tiles, tile release, growth logs | `1f4fbe313f` (part), `c0cdf0395d`, `8b48f4f3b9` (part), `2cb350a33b` | **Dead**: our MoltenVK has no sparse binding (section 2.4) | None; conflicts with #2459's image constructor rewrite | Drop |
| "Large image" info log | `1f4fbe313f` | Active (logging only) | None | Optional |
| Profile counters, `source_location` through `CopyImage` | `b012e8dcb9`, `a869e0a20a`, `422d6f4769` | Only under `EDEN_NX2_GPU_PROFILE` | None | Harmless |
| WallClock reads `cntvct_el0` directly on Apple arm64, `IsNative()` true | `2badff3ff8`, `a0e3b949f2` (`cpu_features.cpp`) | **Active**, not gated by the Hypervisor; gain never measured | None | Keep, measure |
| macOS commit room (texture-cache memory pressure) | `memory_detect` | Fires only at a footprint of ~45 GiB on this 48 GiB Mac; at ~25 GiB nothing (from `ab-20261118-000338`) | #2358 renamed it, Windows only | Drop |
| Per-submission buffer usage tracking + upload barrier | `vk_buffer_cache.cpp`, `vk_scheduler.cpp` | Active | Conflicts with #2425 | Decide by run (2.3) |
| Sparse MoltenVK bundle | `e73b71ceec` | Overwritten by `build.sh` | — | Irrelevant |

### 2.2 Conflict resolutions (19 files)

| Conflict | Resolution |
| --- | --- |
| Hypervisor: `CMakeLists.txt`, `src/core/CMakeLists.txt`, `lichii_cmd/CMakeLists.txt`, `settings.h`, `settings_enums.h`, `configure_cpu.cpp`, `shared_translation.cpp`, `memory.cpp` (2), `AGENTS.md` | Per decision 1. Note `lichii/CMakeLists.txt`, `k_process.cpp`, `memory.h` merge without a text conflict but then carry both backends |
| `memory_detect.{h,cpp}`, `texture_cache.h` (2 hunks), `host_memory_limit.cpp` | Take upstream (drop the macOS room) |
| `vk_buffer_cache.cpp` `MarkUsage`/`IsRegionUsed` | Adapt (2.3); the PR's side does not compile (upstream's `Buffer` has no `scheduler`) |
| `vk_texture_cache.cpp` (3) | `UsesSparseTiles`: PR body with `u64 size`. `CopyImage`: PR signature plus upstream's `CompactLayers` early return. Image constructor: upstream's, optionally the log after it |
| `texture_cache.h`, `texture_cache_base.h` includes | Keep both |
| `util.cpp` | `info.native_tiling` plus the PR's comment |
| `vulkan_device.cpp` | Keep both property chains (the mesh one is what `0002` reads) |
| `mesh_fallback.cpp` (test) | `…, task_payload_stride = 0, shared_memory_size = 0, shared_atomic_exchange64 = false` and fix every call. **Trap:** both are `u32` in the same position; a careless merge compiles and passes the sizes as the stride, and tests are not built (`LICHII_TESTS=OFF`) |

### 2.3 Buffer usage tracking

The PR counts a buffer's usage only for the submission being recorded, so uploads into ranges only earlier
submissions used can be reordered into the upload command buffer without ending the render pass; a new barrier at
the start of every upload command buffer orders them after all earlier submissions **[code]**.

- Arena off (our configuration): `BufferArena::Now()` is `CurrentTick()`, so `arena->Now()` reproduces the PR and its
  argument holds **[code]**.
- Arena on: several arena stamps share one tick, so `arena->Now()` lets an upload land in the same submission's upload
  buffer ahead of a draw that already read the old bytes **[code]**. The arena is on when `render_thread=true` or
  `EDEN_NX2_RENDER_FOLLOWER=1` (`vk_scheduler.cpp:116`), even on MoltenVK, where the follower itself is refused
  (`vk_rasterizer.cpp:616`). Off in our config. Safe form: reset/check usage only once the stamp is submitted
  (`BufferArena::IsSubmitted`), or PR semantics only when `arena->Clock() == nullptr`.
- Cost: the barrier chains submissions (T cannot start before T−1 finishes), and #2481 now makes more submissions per
  frame **[needs run]**.

### 2.4 Our MoltenVK has no sparse binding

Stock Lichii bundles HyperCed's fork `v1.4.1-ryujinx-sparse`, whose commit `46d60061` (2026-11-12, +399) implements
`vkQueueBindSparse` (`submitSparse`). Ours, from Khronos `main`, returns "Sparse binding is not supported"
(`vulkan.mm:656-664`). Not recorded in `TRACKER.md` or `KNOWN-ISSUES.md`. For this game it is probably moot: Lichii
makes a texture sparse only inside the game's own sparse GPU regions (`Nx2InSparseRegion`), every log has one 4 MiB
sparse block and "0 MiB of sparse tiles", all 1,314 logged large images say `sparse region: no`, and no log has a
"Sparse tiled/layered image" line. Every one of those logs is from a library without sparse **[needs run]**.

## 3. Upstream Lichii on our path

Full table and appendices: [upstream-commits.md](upstream-commits.md). The points that matter:

- **#2263 silently turns the shared JIT cache off.** Inside an app, Lichii reads only
  `Contents/Resources/nx2_switches.txt` (`nx2_switches.h:84-92`, checked) and the build deletes
  `Contents/MacOS/nx2_switches.txt` (`lichii/CMakeLists.txt:280-286`, checked). `build.sh:127` writes ours to
  `Contents/MacOS/`. Fix `build.sh` and the docs that name the path (`config/README.md:10`,
  `research/shared-jit-cache/README.md:8`, `tools/jit-cache/README.md:5`,
  `tools/harness/build-variants/prebuild-variants.sh:78`). `P60_*` cannot go in that file (it accepts `EDEN_NX2_*` and
  a few named switches, `nx2_switches.h:106-115`).
- **#2481 applies to us with no switch back.** Switch 2 titles submit early at a render-pass boundary once 64 of the
  128-op budget are used; nothing exempts MoltenVK (`submission_policy.h`, checked; `vk_rasterizer.cpp:6025-6066`).
  Up to twice the Metal command buffers per frame. `EDEN_NX2_FLUSH_DRAWS` moves both thresholds **[needs run]**.
- **The render follower** (#2319, #2350, #2425, #2449) cannot run on MoltenVK (`vk_rasterizer.cpp:616`, checked);
  what it restructured takes the old path when off. One small always-on change: query payloads synced by value.
- **Inert for us:** the Ocarina FPS-unlock commits (#2179, #2313, #2314, #2317, #2318; gated on the FPS Unlock patch,
  which is off), #2323 (off), #2246 (Dynarmic was already the macOS default), #2254 with Dynarmic, #2249/#2315/#2248
  (Linux or x86-64), #1640 (OoT forces `frames_ahead` 1), #2178 (needs an FPS-unlocking patch).
- **First boot does extra work:** #2416 changes the lowering stamp (every stored program re-lowered); #2384 drops some
  texture classifications from old records (pipelines built in play); #2421 rounds FragDepth for Z24 on Apple (new
  SPIR-V, Metal cache misses). Pipeline cache version stays 54. Use a private data root with a copied cache.
- **Picture risks:** #2384, #2421, #2296 (an invalid texel-buffer view now skips the draw), #2305 (BC7 load/store
  hint), #2416's TEX `.NDV` rule **[needs run]**.
- **Frame-time candidates:** #2481, #2237/#2247 (waits sleep instead of yield), #2173, #2215, #2354
  **[needs run]**.
- **Settings:** only `cpu_backend` (same result), `frame_gen_type` (same index, renamed) and three new keys that
  default off changed; no switch removed or renamed. The harness's debug-server tools are unchanged.

## 4. Our patches on the new base

Once the known conflicts are resolved, `0002`–`0007` add and remove the same lines as `gold`; none is redundant
(upstream merged none of #1902, `04a`–`04c` or the dynarmic #2101 work).

| Patch | Verdict |
| --- | --- |
| `0002` mesh demotion | Unchanged (`vk_pipeline_cache.cpp:3010-3064`; device limit still read) |
| `0003` PR #1902 | Unchanged on our path. Re-insert `DropNativeUniformShadows` in the re-indented loop (`vk_query_cache.cpp:1850`). For the follower (not reachable on MoltenVK) add it at `vk_rasterizer.cpp:1880`, `:3861` |
| `0004` NaN guard | Unchanged |
| `0005` path-60 | Fixes on the same paths (`WidensUint8IndicesOnHost` still read in `BindHostIndexBuffer`, `buffer_cache.h:2380`, reached from all configure paths; `Nx2ListSlotsSupported` single gate). Conflicts: keep both includes in `gpu_split.cpp`; the `P60Trace` copy event goes before the arena call (use `UploadPool().StreamBuf()`); the bilinear condition moves into `NoteOcarinaDraw` |
| `0006` JIT flush entry points | Unchanged |
| `0007` shared JIT cache | Logic unchanged on arm64: no new invalidation path, #2315's per-core pointer is x86-64 only, arm64 backend untouched. Merge the two `fastmem_faults` fields into one |

## 5. MoltenVK and SPIRV-Cross

- **PR #2842 head `b93bdef3`** adds the same mesh/task subgroup bits as our `0004` on every GPU (`getFeatures` is the
  physical-device query: `meshShader = supportsApple7`, `taskShader = supportsApple9`). Take it, drop `0004`'s three
  subgroup lines (the rest of `0004` stays: `0005` and `0009` build on it). All patches apply; cache inputs hash
  unchanged (`67a426dac8939354`), cache id stays `04ac9bef`; one Metal recompile on first boot. #2843, #2897, #2901:
  no new commits.
- **SPIRV-Cross `main`:** only `5c372ffb` reaches this game's MSL (362 of 2,509 stored shaders have `simd_any(true)`
  in a ternary arm; moved to a temporary; same values). Bumping forces a new cache id (~330 s first boot). Wait for
  SPIRV-Cross PR #2757 (#2717 Y flip). **Before taking #2757**, split our rewrite's guard at
  `MVKShaderModule.mm:322`: it skips the whole rewrite, depth fixup included, when it sees SPIRV-Cross's own flip.

## 6. What only emulator runs can settle

In priority order. All in a private data root with a copied cache, against the installed `gold` app.

1. **Upstream Hypervisor survives the game:** upstream build, `cpu_backend=2`, default spec plus an 1,800-frame walk.
   Pass: log has "Hypervisor: VM created", no "Hypervisor: data abort", no hung thread. Then frame times against the
   JIT and PR #1970's backend (with 03), and ten boots with every picture scored.
2. **Rebased build against `gold`**, Kokiri Forest and Gerudo Valley, 3 runs each, `MVK_FRAMEPROF` on: settles #2481,
   #2237/#2247 and the rest of section 3's frame-time list; pictures looked at for section 3's picture risks.
3. **Buffer tracking:** the rebased build with (a) PR tracking + barrier, (b) upstream tracking, (c) (b) without the
   barrier; `EDEN_NX2_GPU_PROFILE=1` for render-pass ends.
4. **Shared JIT cache on** after the `build.sh` path fix: one boot, JIT totals show one cache.
5. **WallClock change:** an A/B with only that hunk reverted.
6. **Sparse:** stock Lichii (or our build with HyperCed's library) through several map loads; grep for "Sparse
   tiled/layered image".
7. **PR #1970 SMCCC x0:** a log line in `HandleVector` and an SVC with x0 = 0x8400xxxx.
8. **MoltenVK `b93bdef3`:** one boot, judge the second.
