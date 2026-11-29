# Upstream Lichii `d2ca32974d` → `nx2` `148dd9c3c4`: what changes for the OoT-on-Mac setup

**Question:** what do the 138 non-merge commits (516 files) between the pinned base and the current `nx2` head
change for this setup, before the pinned build is rebased onto them?

**Setup read against:** Ocarina of Time `0400486024DEC000` v1.1.1 (main build id `E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348`,
booted from one `.nup`), Apple M4 Pro, Vulkan → patched MoltenVK (native mesh shaders, keep-encoder) → Metal. Handheld,
1x, GPU accuracy Low, async shaders, `native_async_draws=1`, Dynarmic with `EDEN_NX2_SHARED_JIT_CACHE=512`, multicore,
`MVK_P60_NO_APPNAP=1`. Config `~/.config/lichii/qt-config.ini` (most keys `\default=true`, so they follow upstream
defaults), per-game `custom/0400486024DEC000.ini` (all `use_global=true`); add-ons Max Resolution, FPS Unlock and
Dynamic FPS disabled.

**Method:** code reading only, no emulator run. Old tree = `d2ca32974d`, new tree = `148dd9c3c4` (scratch worktrees).
Every claim is marked **[code]** with a file:line in the new tree (old tree where it says so), or **[needs run]** with
the run that would settle it. Log evidence comes from the pinned build's `~/.local/share/lichii/log/eden_log.txt`
(and `.old.txt`).

## The answer in brief

1. **One change breaks the pinned setup silently: #2263.** The app now reads its switches file from
   `Contents/Resources/nx2_switches.txt` and never from `Contents/MacOS/` **[code]** `src/lichii/nx2_switches.h:84-92`.
   `build.sh:127` writes our file (with `EDEN_NX2_SHARED_JIT_CACHE=512`) to `Contents/MacOS/`, so after a rebase the
   shared JIT cache is off and the six private caches come back (TRACKER row 18: hitched walks 3 of 3, walk p95
   46–51 ms, +3 GB). `build.sh` must write the Resources file. Nothing else in the range needs a change outside the
   patch rebase.
2. **One always-on submission change applies to us: #2481.** Switch 2 titles now submit at a render-pass boundary
   once half of the 128-op budget is used. That gives up to twice as many `vkQueueSubmit`s (Metal command buffers) per frame. There is no MoltenVK
   exemption and no switch that restores the old schedule **[code]** `vk_rasterizer.cpp:6025-6066`,
   `submission_policy.h:38`. Frame-time sign unknown **[needs run]**.
3. **The render follower / render thread (#2319, #2350, #2425, #2449) cannot run here**: off by default and excluded
   on MoltenVK even if asked **[code]** `gpu_split.cpp:163-166`, `vk_rasterizer.cpp:614-617`. After #2449 its
   restructuring takes the old path behind gates; one small always-on change (query payload reports synced by value).
4. **All Ocarina FPS-unlock commits are inert for us** (#2179, #2313, #2314, #2317, #2318): they either modify FPS
   Unlock itself or are new built-ins with `requires_patch = FPS Unlock`, which are skipped unless FPS Unlock was
   applied **[code]** `patch_manager.cpp:1449-1452`. #2323 (texture heap compaction) is `off_by_default` **[code]**
   `patch_manager.cpp:862-875, 1453-1457`.
5. **First boot after the rebase will do extra work**: the shader lowering stamp changes (#2416), so every stored
   program is lowered again. #2384 drops texture classifications in old records, so some pipelines are built in play
   instead of at boot. #2421 rounds FragDepth for Z24 targets on Apple GPUs, so those fragment shaders get new
   SPIR-V and miss the Metal cache. The pipeline cache version (54) is unchanged.
6. **Picture-risk changes that apply to us:** #2384 (handles that are multiples of 32 past the pool no longer
   redirected), #2421 (D24 depth rounding), #2296 (an invalid texel-buffer view now skips the draw), #2305 (BC7 with a
   load/store hint decoded with Maxwell GOBs, if OoT has any), #2416 (one TEX rule).
7. **Frame-time changes that apply to us besides #2481:** #2237/#2247 (GPU front and command-list copy waits sleep
   instead of yield), #2173 (a seq_cst fence per trapped guest write, fewer fast-draw resolves), #2215 (buffer-cache
   memos), #2354 (shader jobs on 32 MiB-stack threads; inline stages spawn a thread).
8. **Harness:** every debug-server tool it uses is unchanged; one tool added (`render_follower`). New config keys
   appear on first quit. The log gets an `eden_log.txt.lock`. What's New is not shown on a content launch.
9. **Not changed for us:** CPU backend default (#2246: already Dynarmic on macOS), Hypervisor (#2254: no VM without
   `cpu_backend=2`), NCE (#2249: Linux/Android), inline counter (#2315: x64), fence-released presents (#1640: needs
   `frames_ahead==0`, OoT is forced to 1), the 240 fps hold (#2178: needs an unlocking patch), core_timing (#2252:
   only expired events).

## Ranked: the changes most likely to move frame time, picture, stability or the harness

Most likely to matter first. Each item names the run that would show it. "A/B" means the harness Kokiri Forest walk
and stand spec (600-frame phases, three runs each), pinned build against the rebased build. Run the rebased build in
a private data root with a copied cache, as the previous port did (see Cache and stamp effects).

| Rank | Change | Kind | Why it ranks here | Run that settles it |
| --- | --- | --- | --- | --- |
| 1 | #2263 switches file read from `Contents/Resources` | stability, frame time | **[code]** Our `EDEN_NX2_SHARED_JIT_CACHE=512` line is ignored unless `build.sh` moves it. The private caches come back with the 312–960 ms flush hitch | Build, then `cat lichii.app/Contents/Resources/nx2_switches.txt`. One harness walk: JIT blocks compiled per load should be about 0.6 M (shared), not 2.2 M (private) |
| 2 | #2481 early submits at pass boundaries | frame time | **[code]** Applies to us with no switch. Up to 2× command buffers a frame. Each commit ends all Metal encoders, which costs the keep-encoder patch encoders only at compute dispatches (render passes end at the other boundaries anyway). Earlier submits can also shrink the 1.5 ms GPU idle | A/B with `MVK_FRAMEPROF` (command buffers and encoders per frame, GPU busy/idle), plus a third build with `submission_policy.h:38` reverted. `EDEN_NX2_FLUSH_DRAWS=256` gives a cheap middle point |
| 3 | #2384 handle rule now Switch Sports only; old records lose classifications | picture, first-boot stutter | **[code]** Always on for OoT. On first boot, pipelines whose program reads a handle that is a non-zero multiple of 32 are not prebuilt. With Bounded draws they are skipped until built in play | First boot on a copy of the real cache: compare `shader_load_end` counts and the in-play pipeline builds against a second boot. Side-by-side screenshots against the pinned build at the test spot and in Gerudo Valley |
| 4 | #2416 lowering stamp change; #2421 D24 FragDepth rounding | first-boot time, picture | **[code]** Every stored program is lowered again once. Z24-target fragment shaders that write depth get new SPIR-V and miss the Metal cache | First boot time to in-game, and the "Shader cache v2: N programs … lowered again, M to other code" line (M = 0: no OoT program changed). Pictures where decals and fog meet geometry |
| 5 | #2237 / #2247 front and copy waits sleep instead of yield | frame time | **[code]** Always on with split mode 2. Fewer spinning cores, but a wake-up latency on each long wait | A/B; `EDEN_NX2_GPU_PROFILE=1` split waits by site; P-core share of the GPU front thread |
| 6 | #2173 fast-draw delta skip and memory-change fence | frame time | **[code]** A seq_cst fence on each write to a GPU-watched page, and a compare per constant-buffer upload. Fewer resolves | A/B; `fast_draw_stats` in the GPU profile |
| 7 | #2296 texel buffer views validated; invalid ones skip the draw | picture | **[code]** Before, MoltenVK got whatever view the guest asked for; now a misaligned or oversized one drops the draw | `grep "Invalid texel buffer binding\|vkCreateBufferView failed"` in a session log; pictures if found |
| 8 | #2354 shader jobs on 32 MiB-stack pthreads | stability, stutter | **[code]** Guards a SPIRV-Cross stack overflow seen on an OoT program. An inline `RunOrWait` stage now creates and joins a thread | Cold-Metal-cache boot (TRACKER row 15 run): boot time, no crash; stutter on a walk through new areas |
| 9 | #2305 BC7 with a load/store hint decoded with Maxwell GOBs | picture | **[code]** Gated by the texture header. Unknown whether OoT has such textures | A one-boot temporary log where `maxwell_gob_layout` is set, or side-by-side screenshots |
| 10 | #2215 buffer-cache memos and lock-free tick check | frame time | **[code]** Always on, less back-thread work per draw. Conflicts with patch 0003 | A/B (bundled with 2, 5, 6) |
| 11 | #2304 page-aligned format-2 window images | picture, stability | **[code]** Only if OoT asks for variant 2 | Boot: first frame correct; a log line at `Nx2CalculateNativeImageRequirements` |
| 12 | #2329 / #2332 / #2340 NUP program and NACP selection | boot | **[code]** Expected to pick the same program. The game may now see the dump's own NACP | One boot: same program id and title line, English, no profile prompt, same save |
| 13 | #2420 POSIX VFS cache on rename and delete | saves | **[code]** Always on for save commits | Save, leave an area (autosave to `slot_00`), quit, reload |
| 14 | #2415 split GPFIFO methods resumed across calls | picture | **[code]** Applies to the Switch 2 command stream | `grep "Split method"` in a session log |
| 15 | #2262 native storage bindings past 8 MiB | picture | **[code]** Read-only native graphics bindings take a declared size | The "Native graphics storage bindings: N reach past 8 MiB" log line; compare pictures if N > 0 |
| 16 | Harness surface: new config keys, `eden_log.txt.lock`, `render_follower` tool | harness | **[code]** No used tool changed. The master config lacks new keys, so each run's quit adds them again (harmless) | One harness run end to end |

Not ranked, because the code shows no change for us: #2246, #2249, #2254 (with Dynarmic), #2315, #2248, #1640,
#2178, #2288, the Ocarina FPS Unlock commits, #2323, #2289, #2319/#2350/#2425 (follower), #2331/#2344/#2349, the
frame-generation commits, #2167, #2316, #2311, #2393.

## Settings and switches diff

### `src/common/settings.h` / `settings_enums.h` / `settings.cpp`

| Setting | Old → new | User's config | Effect for us |
| --- | --- | --- | --- |
| `cpu_backend` default | `HAS_NCE ? Nce : Dynarmic` → `Dynarmic` (#2246); max `Nce` → `Hypervisor` when `HAS_HYPERVISOR` (#2254) | `cpu_backend=0`, `\default=true` | **[code]** `HAS_NCE` is never defined on macOS (`CMakeLists.txt:337-340`), so the default was Dynarmic before and is now. Index 0 = Dynarmic in both enums (`settings_enums.h:141-145`). No change. `HAS_HYPERVISOR` is now defined on every Darwin arm64 build (`CMakeLists.txt:342-349`). It collides with patch 0001's `HAS_HVF`/`CpuBackend::Hvf`, which uses the same index 2 |
| `CpuBackend` enum | `Dynarmic, Nce` → `Dynarmic, Nce, Hypervisor` (Apple) | – | Same indices for 0 and 1 |
| `frame_gen_type` default | `Fsr3` → `OpticalFlow` (#1633); enum `Lsfg, Fsr3, NvidiaDlssG` → `Lsfg, OpticalFlow, NvidiaDlssG, FlyHigh` | `frame_gen_type=1`, `\default=true`, `frame_gen=false` | **[code]** Index 1 is the same generator renamed. Frame generation is off. No change |
| `frame_gen_flyhigh_protect_hud` | new, true (#2406) | absent | Written on first quit; Windows feature, off |
| `skip_unbuilt_mesh_draws` | new, false (#2289) | absent | **[code]** `settings.h:710`. Off: mesh draws still wait for their pipeline. Written on first quit |
| `render_thread` | new, false (#2425) | absent | **[code]** `settings.h:775`. Off, and MoltenVK is unsupported anyway. Written on first quit |
| `SetNceEnabled(bool)` | logic moved to the caller (#2249) | – | **[code]** `settings.cpp:246-248`; only NCE builds call it with true |

No other default in `settings.h` changed **[code]** (`git diff d2ca32974d 148dd9c3c4 -- src/common/settings.h` is the
rows above). Every setting the user pinned in `config/settings.txt` keeps its meaning and value.

### `src/frontend_common/config.cpp` seeding and writing

- **[code]** No new seeding of defaults. Changes: `Config::SaveGameValue` writes one setting into
  `custom/<id>.ini` (used only by "Precompile All Shaders", #2344, `config.cpp:88-137`). `WriteToIni` now `fsync`s the
  temporary file and the folder (#1972, `config.cpp:209-262`).
- **[code]** New keys on first quit, from the Qt side: `mod_store_api_url` (#2405) and `last_seen_release` (#2342,
  which replaces `whats_new_version`/`show_whats_new`), plus the three settings above. `apply-settings.py --check` only
  compares the keys in `settings.txt`, so it still passes. The harness master copy differs from the live config by
  these keys after each run.

### Environment switches (`getenv`)

Compared by every `getenv("…")` literal and every `EDEN_*`/`LICHII_*`/`P60_*`/`MVK_*` string in `src/` of both trees.
**None were removed or renamed.** Added:

| Switch | Default | Meaning | For us |
| --- | --- | --- | --- |
| `EDEN_NX2_RENDER_FOLLOWER` | unset → setting `render_thread` (false) | GPU render follower | Off; unsupported on MoltenVK **[code]** `gpu_split.cpp:163-166`, `vk_rasterizer.cpp:616` |
| `EDEN_NX2_BUFFER_ARENA`, `EDEN_NX2_RENDER_{RING,PLAYED,OWNS,UNLEND,UNLEND_CLEAR,UNLEND_DISPATCH,UNLEND_FAST_DELTA,UNLEND_MESH}`, `EDEN_NX2_RENDER_*_E`, `EDEN_NX2_RENDER_POST_*` | "on unless `=0`", read only when the follower starts | follower sub-switches | Inert **[code]** `vk_scheduler.cpp:115-116`, `gpu_split.h:678` |
| `EDEN_NX2_RENDER_SPIN_US`, `EDEN_NX2_RENDER_VERIFY_EVERY`, `EDEN_NX2_RENDER_VIEW_VERIFY` | unset | follower tuning and checks | Inert |
| `EDEN_NX2_GPU_WATCHDOG` | unset (off) | exit after N s (≥ 30) without GPU progress | Leave unset: a hidden harness window could trip it **[code]** `vk_master_semaphore.cpp:34-47` |
| `EDEN_NX2_JIT_INLINE_CNTPCT` | unset | inline guest counter | x86-64 only **[code]** `core_timing.cpp:47-79` |
| `EDEN_NX2_MME_STARTUP_CAPTURE` | unset | capture the first split-front MME failure | Off **[code]** `nx2_mme_capture.cpp:52` |
| `EDEN_NX2_FRAME_DUMP_FIRST_PASS` | unset | frame dump starts at a late pass | Off **[code]** `vk_frame_dump.cpp:336` |
| `EDEN_NX2_HWACOD_TRACE` | unset | audio codec trace | Off |
| `EDEN_DKB_GPU_SITES` | unset | per-command GPU timestamps, now also required for them under `EDEN_DKB_FRAME_TRACE` | **[code]** `vk_scheduler.cpp:159`. A frame trace with only `EDEN_DKB_FRAME_TRACE=1` is cheaper than before, so older frame-trace numbers are not comparable one to one. Added to the switches-file allow-list (`nx2_switches.h:109`) |
| `LICHII_LOG_LOCK_DIR` | unset | where the log lock lives | Default: beside the log |
| `LICHII_TEST_COMPACT_BC6H_MIP` | unset | test hook | Inert |

Switches the setup uses, checked in the new tree **[code]**:
- `EDEN_NX2_SPLIT` is still read with `'2'` as the default (`gpu_split.cpp:174-177`).
- `EDEN_NX2_FENCE_BATCH` is still 64 unless `=0` (`fence_manager.h:281-284`).
- `EDEN_NX2_FLUSH_DRAWS` is unchanged in parsing, but now also sets the half-budget boundary threshold (#2481).
- `EDEN_NX2_FRAMES_AHEAD` is unchanged, and OoT still defaults to 1 (`nx2_gsv.h:2113-2119`).
- `EDEN_NX2_SHARED_JIT_CACHE`, `EDEN_NX2_MESH_TG_LIMIT`, the `P60_*` switches and `EDEN_NX2_HVF_CTL` come from the
  pinned patches and are untouched upstream. `P60_*`/`MVK_*` are still not accepted from the switches file, whose
  allow-list is unchanged except for `EDEN_DKB_GPU_SITES` (`nx2_switches.h:106-116`). They must stay in the launch
  environment, as they are now.
- `dist/nx2_switches.txt` is unchanged (`EDEN_NX2_SPLIT=2`, `EDEN_NX2_FENCE_BATCH=1`, both equal to the code
  defaults).

### #2263 in detail: where the switches file is read now

- **[code]** `LoadNx2Switches` (`nx2_switches.h:81-124`) finds the executable with `_NSGetExecutablePath` plus
  `canonical` (`:65-74`, new). When the folder is `X.app/Contents/MacOS` it reads `X.app/Contents/Resources/nx2_switches.txt`
  (`:86-91`). It no longer reads `Contents/MacOS/nx2_switches.txt` at all. The old code read `exe_dir/nx2_switches.txt`
  (old `nx2_switches.h:69`). Next it reads `$XDG_CONFIG_HOME` or `~/.config` + `lichii/nx2_switches.txt` (`:117-124`),
  where the later file wins. The real environment always wins (`:125-128`).
- **[code]** The harness starts `…/lichii.app/Contents/MacOS/lichii` directly (`tools/harness/engine.py`, `_one_run`). That still
  resolves to `Contents/MacOS`, so it reads Resources too.
- **[code]** CMake now adds `dist/nx2_switches.txt` to the bundle as a resource (`MACOSX_PACKAGE_LOCATION Resources`)
  and deletes any copy next to the binary after each build (`src/lichii/CMakeLists.txt:280-292`). `build.sh app` uses
  `ditto` to copy the built bundle, so its `Resources/nx2_switches.txt` holds upstream's two lines only. Then
  `build.sh:127` writes the full file (with our JIT line) to `Contents/MacOS/`, where nothing reads it.
- Fix: write the assembled file to `"$app/Contents/Resources/nx2_switches.txt"` in `build.sh step_app`, before the
  codesign. The README line in `config/README.md` ("to make the app's `Contents/MacOS/nx2_switches.txt`") changes with it.
  The user file `~/.config/lichii/nx2_switches.txt` would also work without a rebuild, but it applies to every Lichii
  on the machine.
- **[needs run]** After building: confirm the Resources file holds three lines, and that a boot uses the shared cache
  (the patch 0007 log line, or JIT stats from the harness).

## Cache and stamp effects (detail: appendix B)

- **Lowering stamp changes** **[code]**. It hashes `src/shader_recompiler/frontend/ampere/*`, `mkw_wave_workaround.h`
  and `native_lowering.{cpp,h}` (`src/video_core/CMakeLists.txt:571-589`, `CMakeModules/GenerateShaderLoweringStamp.cmake`,
  same rule in both trees). #2416 edits `frontend/ampere/lower_to_maxwell.h`. No pinned patch touches a lowering input,
  so the rebased build's stamp differs from the pinned build's because of #2416 alone.
  - At the first boot, every stored program is decoded and lowered again on the shader job threads.
  - Programs whose output is unchanged keep their keys, and their pipeline records still hit the Vulkan pipeline file.
  - Programs whose output changed get new records, and their pipelines are rekeyed (`vk_pipeline_cache.cpp:1565-1624`).
- **Emission stamp changes** **[code]**. Its inputs are all of `shader_recompiler/` except GLSL/GLASM, plus
  `pipeline_shader_emission.h` and `shader_environment.{cpp,h}`. #2291, #2301, #1763, #2480, #2421, #2416 and #2384
  edit them. The stamp only feeds the precache marker, and precache never runs here (`precache_shaders=0`, no request
  file). The same goes for `WarmBuilderVersion` 3 → 4 (#2331, `warm_records.h:28`).
- **Lichii pipeline cache version** unchanged: `VulkanPipelineCacheVersion = 54`, with 53 and 52 accepted
  (`pipeline_cache_files.h:30-35`, not in the diff). `WarmCacheVersion` is unchanged too.
- **The MoltenVK cache id** still decides whether `vulkan_pipelines.fork-v54.bin` is accepted, because Lichii's
  handling is unchanged (`vk_pipeline_cache.cpp:3974-3985`). With the pinned `libMoltenVK.dylib` and
  `MVK_PIPELINE_CACHE_REV`, the file stays valid. New behaviour: when the file is not restored, a precache progress
  file is deleted (`:1366-1372`); none exists here.
- **Record rewrites on first boot** **[code]**:
  - #2384: records without the new rule marker drop texture classifications at handles that are non-zero multiples
    of 32 (`shader_environment.cpp:1298-1311`). Affected pipelines are marked incomplete, built in play, and recorded
    again.
  - #2421: the SPIR-V of Z24 FragDepth-writing fragment shaders changes, so MoltenVK compiles new Metal libraries for
    them. Their Lichii keys stay.
- **Consequence for A/B runs:** builds alternating on one cache each re-lower every program whenever the other build
  ran last, and #2384 rewrites records under the pinned build. Run the rebased build in its own data root with a
  copied cache, as in `research/port-to-current-lichii/`.
- **Config on first launch:** no migration. Keys are added on quit (above). `whats_new_version`/`show_whats_new`
  are left in the file and no longer read.

## Ocarina built-in patches (#2179, #2313, #2314, #2317, #2318, #2323)

Every one is gated on `title_id = 0x0400486024DEC000`, module `main`, build id
`E0F3CCFAF50065AE4EA01EB5AEB13B1A45DA3348`. That build is ours: the pinned build's log shows "Applying built-in patch
"Texture Pool x2 (built-in)"" and "Skipping "FPS Unlock (built-in)": disabled in Add-Ons". So the gate is the add-on
state, not the title.

- **[code]** **#2313** (cloth step cap 1/60 → 4/60) only edits `CLOTH_DT_ROUTINE_*` bytes, which are records of FPS
  Unlock (`patch_manager.cpp:383-415`, routines at `:393`). FPS Unlock is in `[DisabledAddOns]`, so PatchNSO logs "Skipping … disabled in
  Add-Ons" (`:1458-1461`) and writes none of them.
- **[code]** **#2179** (physics solver steps) adds a hook mechanism (`BuiltinPatchHook`, `:62-76`) and
  `FPS_UNLOCK_HOOKS` (`:452-457`), installed only in the apply branch of FPS Unlock (`:1579-1636`). Inert for us.
- **[code]** **#2314** "Epona jump (FPS Unlock)" (`:774-781`), **#2317** "OoT day/night clock (FPS Unlock)"
  (`:790-798`) and **#2318** "Deku Tree floor web (FPS Unlock)" (`:853-861`) all set `requires_patch = FPS_UNLOCK_NAME`.
  PatchNSO skips such a patch unless FPS Unlock is already in `applied` (`:1449-1452`). They are also hidden from
  Add-Ons (`:2231`), so the user's disabled list does not need new names.
- **[code]** **#2323** "Texture heap compaction interval (built-in)" is `off_by_default` (`:862-875`). It applies only
  if `EnabledAddonKey(name)` is in the add-on list (`:1453-1457`), and it is not.
- **[code]** Shared plumbing that runs anyway: cheats are now loaded lazily (`load_cheats`), and `HasNSOPatch` now
  also checks the build id and the off-by-default state (`:1675-1690`). For our build it returns true as before
  (Texture Pool x2 applies), so the NSO is still patched. `GetPatches` adds a description string for the Add-Ons list.
- **Texture Pool x2** (on for us) and **Max Resolution** (off) are byte-identical in both trees: the diff touches only
  the `MAX_RESOLUTION_NAME` context and adds `FPS_UNLOCK_NAME`.
- **[needs run]** Only as a check: the first boot's log should list the same "Applying"/"Skipping" lines as now, with
  no new built-in applied.

## Mandatory items: where each is answered

| Item | Answer | Where |
| --- | --- | --- |
| #2481 | Applies on MoltenVK; budget 128 (or `EDEN_NX2_FLUSH_DRAWS`), early flush from 64 at a pass boundary (compute dispatch, no open pass, or render targets about to change); keep-encoder loses nothing at render-pass ends, may split compute encoders at dispatches | Appendix A |
| #2425/#2350/#2449 | Fully off (setting false, env unset, MoltenVK unsupported); off-path restructuring checked piece by piece (BufferArena `Exec` immediately, `arena->Now()` = scheduler tick, `NoteOcarinaDraw` is the old inline code, recorder joins gated after #2449); one always-on query-cache change | Appendix A |
| #2319 | Off: MoltenVK never qualified, even while it defaulted on between #2319 and #2350 | Appendix A |
| #1640 | On by default, but needs `frames_ahead == 0`; OoT is forced to 1, so presents keep the blocking pacer path | Appendix C |
| #2237/#2247 | Always on; waits sleep on atomics | Appendix A |
| #2289 | Opt-in, off | Appendix A |
| #2354 | Always on (macOS); 32 MiB-stack workers, thread per inline stage | Appendix A |
| #2263 | Reads `Contents/Resources` only; breaks our JIT line | above |
| #2246 | No change (default already Dynarmic on macOS) | above, Appendix C |
| #2254 | No change with Dynarmic. The new `Execute` bit in `ConvertToMemoryPermission` (`k_page_table_base.cpp:114-136`) is dropped on this Mac: fastmem uses the 16 KiB-host-page path ("Fastmem maps 0x4000 byte host pages", pinned log), whose `ProtectionFlags` adds `PROT_EXEC` only under `HAS_NCE` (`host_memory.cpp:941-962`), and `Map` returns before the `mmap` that would honour it (`:804-816`). Rebase conflict with patch 0001 | Appendix C (corrected) |
| Ocarina FPS-unlock commits, #2323 | Inert (FPS Unlock off; compaction off by default) | above |
| Shader recompiler (#2301, #2480, #2416, #2291, #2117) | Same SPIR-V except #2416's TEX `.NDV` rule; #2291 NVIDIA only; #2117 tests | Appendix B |
| Texture cache, buffer cache | #2384, #2305, #2485, #2290 always on; others gated to other games or failures; #2215/#2262/#2296 buffer side | Appendices A, B |
| `nx2_gsv.h` pacing, #2178 | 240 fps hold needs a frame-rate-unlocking patch and `fps_limit == 0` and no pacing: inert | Appendix C |
| core_timing, dynarmic (#2315, #2248), kernel/services | No arm64 change; #2252 only expired events; #2250 faster service waits | Appendix C |

## Every commit classified (all 138, in commit order)

"For this setup": *always on* / *on by default but switchable* (setting or switch named) / *opt-in, off for us* / *other platform or game only* / *build, CI, tests, docs*. "Sec" names the appendix with the deep read (D = the main text above). Game-specific gates were read in code: title ids are named in the appendices.

| # | Commit | PR | Subject | Area | For this setup | Effect on this setup | Sec |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `efd7821542` | #2243 | service: avoid shadowing in service loop captures | services | always on | none (capture renames) | C |
| 2 | `70aea39bd2` | #2245 | qt: preserve saves and select the right Ryujinx save when linking | qt/fs | other platform/feature | Ryujinx save linking; save-info reader skips odd folder names | C |
| 3 | `0ed545cef8` | #2252 | core_timing: drop due events whose owner expired | core_timing | always on | expired event popped instead of spinning (shutdown/close only) | C |
| 4 | `32235d9428` | #2248 | dynarmic: count x64 A64 fastmem faults in guest thread stats | dynarmic stats | other platform (x64) | none on arm64; JitStats field added (rebase near patch 0007) | C |
| 5 | `523e50487e` | #2246 | cpu: default to Dynarmic on ARM64 builds | settings | other platform | default was already Dynarmic on macOS | C |
| 6 | `6a60aef72f` | #2249 | nce: validate native ARM64 guest execution on Linux | NCE | other platform (Linux/Android) | none on macOS | C |
| 7 | `159e076e22` | #2242 | core: add opt-in full scene resolution with FXAA for Yoshi 2.0.0 | patch_manager (Yoshi) | other game only | Built-in FXAA patch gated on title `0400245021D2C000`, off by default | D |
| 8 | `1ed27ddeff` | #2254 | cpu: add opt-in Hypervisor execution on Apple Silicon | Hypervisor | opt-in, off for us (`cpu_backend=2`) | inert for a Dynarmic run (the new Execute bit in `ConvertToMemoryPermission` is dropped on this Mac's 16 KiB-page fastmem path); conflicts with patch 0001 | C |
| 9 | `02efb7493a` | #2253 | video_core: capture the first split-front compute MME failure | MME capture | opt-in, off for us (`EDEN_NX2_MME_STARTUP_CAPTURE`) | Parser takes an extra `source` argument; no behaviour change | A |
| 10 | `36402a7b62` | #2263 | macos: put the NX2 switches file in bundle Resources | macOS switches | always on | **switches read from Resources; `build.sh`'s MacOS copy ignored → shared JIT cache off** | C |
| 11 | `64ea088ac6` | #2290 | texture_cache: recover from failed host scratch allocations | texture cache | always on (code path runs on every upload and write-back) | Upload and swizzle now read guest memory through a direct span with a copy fallback; `bad_alloc` is caught and the image retried later. Same bytes; only a host out-of-memory changes anything. | B |
| 12 | `09c0da38c8` | #2187 | local_redirect: send IPv6 sockets' loopback :443 connects to the server | network | other feature | IPv6 loopback redirect | C |
| 13 | `5bcff5fb4b` | #2186 | video_core: run FSR 3.1 for The Duskbloods and fix its motion scale | DLSS replacement, texture cache depth | other game only | Duskbloods/Fire Emblem/Star Fox upscale path; OoT's own network and `EDEN_NX2_DLSS_REPLACEMENT` are not touched by the gated parts. | B |
| 14 | `5c6afafb7a` | #2293 | nvdrv: log GPFIFO submit replies at debug level | nvdrv | always on | debug-level submit log, early return | C |
| 15 | `19ef949bea` | #2303 | docs: add the Xenoblade DE Switch 2 program ID | docs | build, CI, tests, docs | AGENTS.md line | D |
| 16 | `031c8a83e3` | #2299 | sysmix: purge output streams too (Xenoblade DE docked/handheld crash) | audio | other game (fix generic) | output-stream Purge succeeds | C |
| 17 | `46c3ee5010` | #2312 | nvdrv: avoid temporary allocations for small GPFIFO submits | nvdrv GPFIFO submit | always on | Small submit headers held inline, no heap allocation | A |
| 18 | `914d4b1fc2` | #2313 | Ocarina: use the FPS Unlock step for cloth below 60 fps | Ocarina built-in patch | opt-in, off for us (FPS Unlock add-on disabled) | Changes FPS Unlock's cloth routines (cap 1/60 → 4/60); FPS Unlock is skipped for us, so nothing is written | D |
| 19 | `b3119db095` | #2314 | Ocarina: keep Epona's fence jump animation with FPS Unlock | Ocarina built-in patch | opt-in, off for us (`requires_patch` FPS Unlock) | New "Epona jump (FPS Unlock)" built-in; skipped unless FPS Unlock applied | D |
| 20 | `3988c144c7` | #2317 | Ocarina: carry fractional day/night seconds with FPS Unlock | Ocarina built-in patch | opt-in, off for us (`requires_patch` FPS Unlock) | New "OoT day/night clock (FPS Unlock)"; skipped unless FPS Unlock applied | D |
| 21 | `6708d2476c` | #2318 | Ocarina: carry fractional Deku web steps with FPS Unlock | Ocarina built-in patch | opt-in, off for us (`requires_patch` FPS Unlock) | New "Deku Tree floor web (FPS Unlock)"; skipped unless FPS Unlock applied | D |
| 22 | `41119ac1c0` | #2319 | vulkan: record warm direct draws on an ordered GPU follower | render follower (first version) | other platform only (MoltenVK excluded from the start); later made opt-in | None at runtime; the restructured draw path (PreparedBinding) runs with `deferred == nullptr` | A |
| 23 | `15f5adafea` | #2148 | List game-directory titles in HOME Menu as virtual forwarders | ns/HOME | other feature | HOME Menu forwarders | C |
| 24 | `75832a4abb` | #2178 | nx2: hold an unpaced frame-rate-unlocked game to 240 fps | pacing | opt-in, off for us (needs an unlocking patch) | none | C |
| 25 | `f65e1232ab` | #2179 | Ocarina: round up the physics solver's steps with FPS Unlock | Ocarina built-in patch + hook mechanism | opt-in, off for us (part of FPS Unlock) | Solver-step hooks are `FPS_UNLOCK_HOOKS`, installed only with FPS Unlock; the new hook installer runs only for applied patches | D |
| 26 | `be37029a1e` | #2167 | texture_cache: collect a host spill as at the critical threshold, not as out of memory | texture cache collector | other platform only | Spill collects only run when the allocator reports host placement, which it skips on integrated GPUs; MoltenVK's Apple GPU is integrated. | B |
| 27 | `58a067277c` | #2177 | common: record unloaded modules in the crash minidump | crash | other platform | Windows minidump | C |
| 28 | `df46b37751` | #2262 | video_core: honor declared sizes of native NVN storage descriptors | buffer cache, native storage bindings | always on (Switch 2 titles) | Read-only native graphics bindings in NVN slots take a declared size past 8 MiB | A |
| 29 | `9f0d96917b` | #2305 | texture_cache: honor the Maxwell GOB hint for BC7 textures | texture cache, BC7 | always on, gated by texture header | Block-linear BC7 textures (not 3D) with a non-zero TIC `load_store_hint` are decoded with the Maxwell GOB layout instead of native tiling, and their views wait for overlapping GPU writes to land. Applies to OoT only if it has such textures: not known. | B |
| 30 | `94caf4df4f` | #2237 | video_core: sleep while the GPU front waits for ring space or the idle hook | GPU split front | always on (split mode 2) | The front sleeps (atomic wait) after 4096 pauses instead of yielding for ring space or the idle hook | A |
| 31 | `4a3dbf6429` | #2247 | video_core: park the GPU front while a command list copy finishes | DMA pusher | always on | Waits for a command list copy park on an atomic instead of yielding | A |
| 32 | `fd5437067d` | #2250 | service: wake host waiters when a service registers | sm | always on | host service waits wake on registration (boot up to ~100 ms per wait) | C |
| 33 | `118a52ab51` | #2311 | vulkan: cap legacy AMD driver pipeline workers at two | pipeline workers | other platform only (AMD GCN/Polaris) | None | A |
| 34 | `d62a361587` | #2291 | spirv: keep single-candidate routes in NVIDIA compute | SPIR-V backend, global memory routes | other platform only | NVIDIA proprietary driver only; SPIR-V for MoltenVK is the same. Changes the emission stamp. | B |
| 35 | `00b28d5fcd` | #2292 | hid: set Single assignment for newly added lone Joy-Cons | hid | other config | lone Joy-Con assignment | C |
| 36 | `95c469ba0e` | #2323 | [AIO only] Ocarina: add an opt-in texture heap compaction interval | Ocarina built-in patch | opt-in, off for us (Add-Ons tick, `off_by_default`) | Texture heap compaction interval; needs `EnabledAddonKey` in the add-on list, absent | D |
| 37 | `1e89206e31` | #2117 | tests: lock EmitMeshPrologue payload and primitive-count stores | tests | build, CI, tests, docs | Test only. | B |
| 38 | `01fe4e32fd` | #2285 | tests: serve one BCAT package where a check expects Unchanged | tests | build, CI, tests, docs | Test only | D |
| 39 | `c6dd1d0214` | #1858 | common/range_map: look up each end of a Map once instead of twice | `Common::RangeMap` (GPU page kinds) | always on | Same results with fewer tree walks; only map/unmap of GPU memory. | B |
| 40 | `50e903ed9d` | #2309 | ci: build macOS against the OpenSSL Homebrew installs | CI | build, CI, tests, docs | macOS CI OpenSSL paths; build.sh already passes `OPENSSL_ROOT_DIR` | D |
| 41 | `19dcffea0a` | #2301 | Shader recompiler: iterative TrackAddend | shader recompiler, global memory pass | always on | Recursion to explicit stack; same result. SPIR-V unchanged; changes the emission stamp. | B |
| 42 | `3f7cb26224` | #1898 | textures: swizzle 16-byte units GOB by GOB | texture swizzle (CPU) | always on | 16-byte-per-texel swizzles (BC7/BC6H/BC5/RGBA32F…) to block linear walk GOB by GOB. Same bytes, faster write-backs. | B |
| 43 | `68caf5add6` | #2265 | acc: only treat user ID folders as orphaned profiles | acc | always on | non-user-ID folders ignored, not deleted | C |
| 44 | `75c3f06364` | #2288 | nx2: run the Duskbloods network test a frame ahead by default | pacing | other game | Duskbloods only | C |
| 45 | `2ba129f19c` | #2304 | nx2: accept page-aligned format-2 window images | vi2 layout | always on (if OoT uses variant 2) | 4 KiB alignment for variant-2 window images | C |
| 46 | `5abc27a4ba` | #2176 | common: read the HDR state through a new DXGI factory each time | HDR | other platform | Windows DXGI | C |
| 47 | `3e124c2ee5` | #2327 | kernel: expand Xenoblade 2 Switch 2 alias space | kernel | other game | Xenoblade 2 alias space | C |
| 48 | `67f10287eb` | #2326 | qt: show bundled NUP updates in Add-Ons | qt/NUP | UI only | Add-Ons lists bundled updates | C |
| 49 | `5dbd2a787a` | #2296 | vulkan: clamp texel buffer views and contain creation failures | texel buffer views | always on | Views clamped to `maxTexelBufferElements` and alignment; an invalid one now **skips the draw or dispatch** | A |
| 50 | `d083ed3c88` | #1763 | shader: search StorageBufferAddr lists with a predicate (MSVC 14.51 build, #1420) | shader recompiler, global memory pass | always on | `find` to `any_of` (MSVC build fix); same result. Changes the emission stamp. | B |
| 51 | `86b9e57bf5` | #2289 | Add an opt-in to skip Switch 2 mesh draws with pending pipelines | pipeline cache | opt-in, off for us (`skip_unbuilt_mesh_draws`, default false) | None; mesh draws still wait for their pipeline | A |
| 52 | `528dae4bc0` | #2151 | memory: throttle unmapped-write logging like the read side | memory log | always on | unmapped-write log throttled | C |
| 53 | `25cbaebf6a` | #2219 | tests: make the system data font and version test's services on the heap | tests | build, CI, tests, docs | Test only | D |
| 54 | `77ecf754b3` | #1540 | vulkan: recognize core Vulkan 1.2 buffer device address for FSR 4 on RADV | FSR 4 detection | other platform only (RADV; `amd_fsr4=false`) | Descriptor-buffer gate for FSR 4 | D |
| 55 | `9ff4c759e4` | #1971 | frontend_common: save play times on destruction only from an instance that changed them | frontend | always on | play time saved only by the changing instance | C |
| 56 | `b95a089a46` | #2294 | tests: give each test's temporary folder a name of its own | tests | build, CI, tests, docs | Test only | D |
| 57 | `5b9507b964` | #2217 | nextendo: don't save a sign-in for a profile cleared while it ran | nextendo | other feature | sign-in save guard | C |
| 58 | `41acf9f304` | #2283 | tests: make the keys install tests forget the keys they load | keys/tests | tests | none | C |
| 59 | `1d142ccfc3` | #2282 | common, file_sys: don't pass null pointers to memcpy | common | always on | null-memcpy guards | C |
| 60 | `20869bf77a` | #2218 | core, tests: don't shadow members in the native HOME scratch code | acc | always on | none (shadowing) | C |
| 61 | `1c2aff95b2` | #2067 | tests: start the log for tests in one temporary folder, and read it from the ring | tests | build, CI, tests, docs | Test only | D |
| 62 | `613fb977da` | #2336 | network: preserve room proxy endpoints and ENet source identity | network | other feature | room proxy | C |
| 63 | `0d01c0e1cb` | #1633 | frame gen: call the built-in frame generation "Lichii Optical Flow", not FSR 3 | frame gen rename | opt-in, off for us (`frame_gen=false`) | Enum value 1 keeps its meaning (`Fsr3` renamed `OpticalFlow`) | A |
| 64 | `d4704e7ab9` | #2284 | core: start a System with an empty content provider | core | always on | empty content provider at start | C |
| 65 | `a1bfa53c4a` | #2328 | [AIO only] Layer matching Switch 2 Edition upgrade packs in NUP RomFS | NUP | other game (needs add-on pack) | upgrade-pack layering | C |
| 66 | `f80824016c` | #2315 | dynarmic: port Frizti's opt-in inline A64 guest counter | dynarmic/timing | other platform (x64, opt-in `EDEN_NX2_JIT_INLINE_CNTPCT=1`) | none on arm64 (rebase near patch 0007) | C |
| 67 | `78b25fe2d2` | #2316 | vulkan: use smaller device-buffer blocks on small discrete GPUs | memory allocator | other platform only (discrete GPUs) | None: M4 Pro is integrated | A |
| 68 | `0cdca5f111` | #1972 | frontend_common: sync the config's temporary file before renaming it | config | always on | fsync config on save | C |
| 69 | `5929f95d7d` | #2329 | Preserve Switch 2 Edition control and program identity | loader/NACP | always on | raw NACP from the NUP if present; language fallback | C |
| 70 | `4dfc0585ee` | #2334 | qt: show offline release highlights after an update | qt | always on (UI) | What's New dialog; not on content launch | C |
| 71 | `df080dd88c` | #2331 | shader_warm: per-game Precompile All Shaders and compute programs from asset packs | shader precache | opt-in, off for us (per-game request file; `precache_shaders` Off) | None at boot; `build_all` also honours a request file (none exists) | A |
| 72 | `6edc1cc679` | #2332 | loader: pick the matching Switch 2 Edition boot inputs | loader | always on | `SelectProgram`; same program for OoT | C |
| 73 | `be934445a4` | #2338 | nup: preserve update control metadata when packing dumps | NUP writer | other feature | packer keeps update NACP | C |
| 74 | `31b3ac2112` | #2340 | loader: keep loose and NUP boot inputs on the matching program | loader | always on | loose-dir rules; NUP id check | C |
| 75 | `7e2316d429` | #2342 | qt: skip empty What's New notices and label staged previews | qt | UI | `last_seen_release` key | C |
| 76 | `7e7bd04b4c` | #2344 | frontend: Precompile All Shaders sets the game's precache_shaders to Always | config | UI action | per-game precache only via Precompile All | C |
| 77 | `95f5519ea8` | #1811 | vk_scheduler: time GPU sites only with EDEN_DKB_GPU_SITES=1 | frame trace | opt-in, off for us (`EDEN_DKB_GPU_SITES=1` with `EDEN_DKB_FRAME_TRACE=1`) | Per-command timestamps leave `EDEN_DKB_FRAME_TRACE`; the plain trace gets cheaper | A |
| 78 | `8e7348b260` | #2256 | common: don't move a log another Lichii still writes | logging | always on | `.lock` beside the log; second instance gets `_2` | C |
| 79 | `ef51faa0ec` | #1770 | i18n(zh_CN): graphics settings, menus, recommended-settings and What's New dialogs | i18n | build, CI, tests, docs | zh_CN strings only | D |
| 80 | `cd5745dadb` | #2350 | gpu_split: make the GPU render follower opt-in (EDEN_NX2_RENDER_FOLLOWER=1) | render follower gate | opt-in, off for us | Follower starts only with `EDEN_NX2_RENDER_FOLLOWER=1` (later also the `render_thread` setting) | A |
| 81 | `784309c56f` | #2362 | nup: boot a native update over a base packed without an executable | NUP | other game | base without NPDM | C |
| 82 | `29327d8df3` | #2349 | shader_cache_v2: reuse driver blobs stored in the same session, log shader cache deletions | shader cache v2 driver blobs | other platform only (needs `VK_KHR_pipeline_binary`) | Likely none on MoltenVK | A |
| 83 | `605e974fcd` | #2347 | gpu_logging: name the compute shader on compute pipeline binds | GPU logging | always on (`gpu_log_vulkan_calls=true`, but only when GPU logging is active) | Log text only | A |
| 84 | `e97adbec0d` | #2354 | shader_jobs: run shader jobs on a 32 MiB stack on macOS | shader jobs | always on (macOS only) | Workers run on 32 MiB-stack pthreads; a `RunOrWait` that runs a stage itself makes and joins a new thread | A |
| 85 | `249d889b1c` | #2346 | common: make UniqueFunction own a callable given as an lvalue | common | always on | none visible | C |
| 86 | `35aa214ad4` | #2358 | common: use a cheaper Windows commit query in the texture cache | host memory query | other platform only | Windows-only commit query. | B |
| 87 | `4a55845462` | #2360 | texture_cache: skip sparse segments that no longer translate | texture cache, sparse | always on (rare path) | A sparse segment with no device address is skipped with a warning instead of an assert. | B |
| 88 | `b198feba34` | #2367 | hwacod: EDEN_NX2_HWACOD_TRACE logs instances and per-second tasks by instance | audio | opt-in (`EDEN_NX2_HWACOD_TRACE`) | trace | C |
| 89 | `3165970aa1` | #2370 | ci: keep release caches warm, ccache and ThinLTO cache on Windows, cache apt | CI | build, CI, tests, docs | Release cache warming | D |
| 90 | `b0da9f6ac1` | #2377 | ci: spell out the platform in the release cache prune | CI | build, CI, tests, docs | Cache prune | D |
| 91 | `0d4e54926f` | #1800 | lichii: show how many shader builds are left in the status bar | Qt status bar | always on (UI) | Status bar shows shader builds left; reads a counter in `shader_notify.h` | D |
| 92 | `1886e6df27` | #1841 | tests: run the missing header key tests on machines with keys installed | keys/tests | tests | none | C |
| 93 | `590c1bd34f` | #1799 | vulkan: count a compute pipeline build as done when it is dropped before it runs | shader notify | always on | "Building: N shaders" count balances dropped compute builds | A |
| 94 | `20a16f0914` | #2384 | video_core: read header byte-offset texture handles only for Switch Sports Resort | texture handles, cache records | always on (Switch 2 titles other than Switch Sports) | Ocarina no longer reads out-of-pool handles as byte offsets; old cache records with handles that are multiples of 32 are re-captured | A |
| 95 | `8a8d6efca5` | #2402 | vulkan: wait for GPU ticks in slices, opt-in GPU-unresponsive watchdog | master semaphore | always on (slices); watchdog opt-in `EDEN_NX2_GPU_WATCHDOG` | Timeline waits wake every 250 ms; no behaviour change unless the GPU stalls | A |
| 96 | `b912dba499` | #2393 | vulkan: decode large ASTC arrays in batches the free pool keeps on every GPU | ASTC to BCn transcode | always on, likely unreached | Batching was already on for integrated GPUs; Apple decodes ASTC natively, so this path likely never runs | A |
| 97 | `7088f677d2` | #2406 | frame gen: add FlyHigh as a Windows opt-in | frame gen FlyHigh | other platform only (Windows) | New setting `frame_gen_flyhigh_protect_hud` written on first quit | A |
| 98 | `de5ae0d8ed` | #2405 | lichii: add the desktop Mod Store | Mod Store | UI | `mod_store_api_url` key | C |
| 99 | `8b84a70d86` | #2414 | texture_cache: bound the linear unswizzle copy by its destination | texture unswizzle, pitch linear | always on (rare path) | Linear copy bounded by the destination size instead of an assert. | B |
| 100 | `e0ba4255ae` | #2361 | common: preserve Windows fastmem protections across partial unmaps | host memory | other platform | Windows | C |
| 101 | `9f389a7f9f` | #2386 | frame gen: coarse-to-fine block matching for Lichii Optical Flow | frame gen optical flow | opt-in, off for us | None | A |
| 102 | `a31af51d4d` | #2411 | Wonder S2 Edition: built-in 60 FPS patch | patch_manager (Wonder) | other game only | 60 FPS built-in for `040015100B514001` | D |
| 103 | `afb1c3af45` | #2415 | dma_pusher: resume split register writes after interleaved GPFIFO calls | GPFIFO parser | always on (Switch 2 titles) | A register method split across a non-contiguous entry is parked and resumed when the stream comes back | A |
| 104 | `168924ad52` | #2416 | shader: lower Hyrule Warriors' gloom decal shader | Ampere-to-Maxwell lowering | always on, gated by opcode | Lowers convergence markers `0xf55/0xf56`, single-lane MOV masks, `FSWZADD.NDV`, and TEX `.NDV`; a depth-compare TEX with `.NDV` moves off the fast path. **Changes the lowering stamp**: every stored program is lowered again at the first boot. | B |
| 105 | `4ba3257f24` | #2420 | vfs: close cached Windows handles before replacing files | vfs | always on (POSIX part) | rename/delete keep the file cache consistent | C |
| 106 | `047de9468d` | #2421 | vulkan: round FragDepth to D24 values when the host has no D24 depth | SPIR-V FragDepth, pipeline runtime info | always on for us (no D24S8 on Apple GPUs) | Fragment shaders that write FragDepth into a Z24 depth target with depth on now round the depth to the 24-bit grid (FragCoord.z passes through). Changes the SPIR-V of those shaders only. | B |
| 107 | `3784c71598` | #2425 | nx2: opt-in GPU render thread (Fritchii-style render follower), off by default | render follower, buffer arena, query cache | opt-in, off for us, and unsupported on MoltenVK even if asked | Off path is the old code behind thread-local and member checks; one always-on change: payload reports synced by value | A |
| 108 | `ec3f3c135c` | #2430 | docs: map Super Smash Bros. Ultimate in game bug reports | docs | build, CI, tests, docs | AGENTS.md line | D |
| 109 | `106454f438` | #2428 | tools/nx2: expect render_follower in the debug adapter's tool list | tools/nx2 | build, CI, tests, docs | Debug-adapter test expects `render_follower` in the tool list | D |
| 110 | `d95ff1821e` | #2432 | lichii: import verified GitHub patches in the Mod Store | Mod Store | opt-in (UI), not used | Imports GitHub patches from the Mod Store dialog | D |
| 111 | `d392c624d6` | #2434 | lichii: archive build 366 and stage the next What's New notes | What's New data | build, CI, tests, docs | `dist/whats-new/*.json` | D |
| 112 | `10f0e18f79` | #2436 | OpenGL: lock the caches during compute dispatch | OpenGL | other platform or backend only | None (Vulkan) | A |
| 113 | `00f580a94b` | #2437 | lichii: fix Mod Store shadow warnings on macOS | Mod Store | build, CI, tests, docs | Warning fixes | D |
| 114 | `597618aa82` | #2435 | texture_cache: honor Maxwell GOBs for Xenoblade 2 colour lookup volumes | texture cache | other game only | Xenoblade 2 (`0400E95004038001`) colour LUT volumes. | B |
| 115 | `f3970cc9cc` | #2439 | mod store: serve catalog pages from memory under load | Mod Store | opt-in (UI), not used | Catalog cache | D |
| 116 | `9583a1e1b2` | #2440 | lichii: keep Mod Store results still on mouse press | Mod Store | opt-in (UI), not used | UI behaviour | D |
| 117 | `c363fafe26` | #2449 | vulkan: skip render follower work on direct GPU paths | render follower off-path cost | always on (it removes work) | Restores the old Ocarina camera gate, skips recorder joins and arena work when the follower is off | A |
| 118 | `13635e27db` | #2456 | ci: port Eglantine's obsolete-issue workflows | CI | build, CI, tests, docs | Issue workflows | D |
| 119 | `8db244737a` | #2461 | docs: map Switch 1 Super Mario Bros. Wonder | docs | build, CI, tests, docs | AGENTS.md line | D |
| 120 | `1c310d3774` | #2459 | vulkan: back oversized Mario Kart World lightmaps at lower detail | texture cache, image allocation | always on, only under device out-of-memory | BC6H mip-tail compaction, and a too-large image with `may_fail` is now refused instead of getting an unbacked sparse image; unbacked images need sparse residency (MoltenVK has none). Nothing changes without an allocation failure. | B |
| 121 | `437c35bfb4` | #2464 | Share Vulkan SMAA and FSR 3 present images | SMAA, FSR 3, present layer | SMAA/FSR off for us; lazy raw images always on | Present raw images made on first use; SMAA edge fix not used | A |
| 122 | `18bfa2a997` | #2173 | video_core: keep constant buffer rewrites memory already holds out of the fast draw delta (DK Bananza) | fast draws, guest memory writes | always on | Constant-buffer rewrites equal to memory stay out of the fast-draw delta; every write to a rasterizer-watched page adds an atomic pair and a seq_cst fence | A |
| 123 | `de919f34f6` | #2215 | video_core: trim per-draw back-thread work in the buffer cache and GPU tick work (DK Bananza) | buffer cache, GPU tick | always on | Disabled vertex streams resolved once; LRU touch once a frame; FindBuffer and single-range memos; TickWork skips the mutex | A |
| 124 | `beaf9c350d` | #1640 | nx2: release presented buffers through fences once composited and due | presentation | on by default, off for OoT (needs `frames_ahead==0`; OoT forced to 1; `EDEN_NX2_FRAMES_AHEAD=0` would enable) | none for us | C |
| 125 | `ec2208fe73` | #2470 | texture_cache: reuse Bananza targets at their unpadded width | texture cache, render targets | other game only | DK Bananza (`040074A01BF12000`) padded targets; the shared `IsPaddedSquare` keeps its old result. | B |
| 126 | `66c555ad9a` | #2473 | lichii: clarify per-game shader precache in What's New | What's New data | build, CI, tests, docs | Text | D |
| 127 | `ab19c9c409` | #2452 | texture_cache: turn on overlap write-backs and stale uploads for Kirby NS2E | texture cache write-back switches | other game only | Turns on write-backs for Kirby NS2E (`04004D300C5AE001`) besides the Duskbloods test. | B |
| 128 | `f6a3e6ece6` | #2480 | shader: guard immediate inputs in 3D gradient recognition | constant propagation, 3D gradients | always on | An immediate input no longer goes through `InstRecursive` (was undefined behaviour); same output otherwise. Changes the emission stamp. | B |
| 129 | `136b9a60d7` | #2485 | texture_cache: keep retired images through their delete tick | texture cache, image lifetime | always on | A deleted image with a queued download is held until its delete tick completes; async unswizzles are dropped with their image. A use-after-free fix; adds a "Free guard (session)" info line every 600 frames when counts change. | B |
| 130 | `91d9de62de` | #2488 | texture_cache: initialize the async unswizzle cooldown | texture cache, async unswizzle | opt-in, off for us | Initialises a counter read only when the async unswizzle queue is non-empty, which needs `gpu_unswizzle_enabled` (false). | B |
| 131 | `9283648848` | #2481 | vulkan: end native submissions at render-pass boundaries | Vulkan submit policy | always on (no dedicated switch; `EDEN_NX2_FLUSH_DRAWS` moves both thresholds) | Native titles now submit at a render-pass boundary once 64 of the 128 counted ops are recorded: up to about twice the submissions (MTLCommandBuffers) per frame | A |
| 132 | `f15da464e9` | #2495 | vulkan: let frame dumps start at a late graphics pass | frame dump | opt-in, off for us (`EDEN_NX2_FRAME_DUMP_FIRST_PASS`) | None | A |
| 133 | `63cde5321e` | #2498 | caps: restore decoding of PNG screenshots in Album | caps | other feature | Album PNG | C |
| 134 | `e7893bead9` | #2502 | am, lichii: prevent repeated shutdown when stopping a game | am/qt | always on | single exit request | C |
| 135 | `13ae202180` | #2512 | vulkan: log when Z24 depth is emulated without D24S8 attachments | device log | always on | Logs "No D24S8 depth attachments" on Apple | A |
| 136 | `2c8ded897d` | #2505 | frontend_common: compare portable EdenDir with fs::equivalent | tests | build, CI, tests, docs | Test assertion only (`profile_import.cpp`) | D |
| 137 | `4e66b50a84` | #2504 | tests: wait for the pool between layouts in the unswizzle snapshot test | tests | build, CI, tests, docs | Test only | D |
| 138 | `148dd9c3c4` | #2507 | dynarmic: limit JIT random-blocks fuzz to x86_64 | tests | tests | none | C |

## Rebase overlap with the pinned patches (not behaviour, for planning)

From the per-file overlap in appendices A and C: patch 0001 (PR #1970) collides with #2254 in `settings.h`, `settings_enums.h`, `memory.cpp`, `k_process.cpp`, `physical_core.cpp`, `configure_cpu.cpp`, `shared_translation.cpp`, root `CMakeLists.txt` and `src/lichii/CMakeLists.txt`. Both add a Hypervisor backend at enum index 2 (`Hvf` against `Hypervisor`), so one has to go; the harness's `EDEN_NX2_HVF_CTL` (set in `engine.py`'s `_one_run`) is read only by 0001's. 0001 also overlaps in `vk_pipeline_cache.cpp`, `vk_buffer_cache.*`, `vk_scheduler.cpp`, `vk_master_semaphore.h`, `vk_texture_cache.*`, `texture_cache.h`, `vulkan_device.*`. Patch 0003 collides with #2215 in `BindHostGraphicsUniformBuffer`. Patch 0005 overlaps in `vk_rasterizer.cpp`, `vk_scheduler.*`, `vk_buffer_cache.*`, `gpu_split.cpp`, `nx2_list_slots.cpp`, and in `nx2_gsv.h` (the `gpu_behind` block #2288 edited). Patch 0006 shares the `nx2_debug_tools.cpp` handler table with #2425. Patch 0007 sits next to #2315/#2248 in `arm_dynarmic_64.cpp` and `A64/config.h`. `build.sh:127` needs the #2263 path change.

## Appendix A: GPU, Vulkan and shader-job commits

Tree references are to the new head `148dd9c3c4` (worktree `up-new`) unless "old" says `d2ca32974d`.
Setup assumed: MoltenVK on Apple M4 Pro (integrated GPU, no D24S8), Ocarina `0400486024DEC000` (a Switch 2 title, so
`UsesNativeTiling()` is true), `gpu_accuracy` Low, async shaders, `native_async_draws=1`, `EDEN_NX2_SPLIT` unset
(= `2`), `EDEN_NX2_FENCE_BATCH=1`, handheld 1x, frame generation, SMAA and FSR off, `precache_shaders` Off.


### #2481: end native submissions at render-pass boundaries

- **[code]** The policy applies to us. `FlushWork` takes the native branch when `gpu_memory->UsesNativeTiling()`
  (`vk_rasterizer.cpp:6025`), which is set for Switch 2 titles (`memory_manager.h:66-71`). Nothing tests for MoltenVK
  on the native branch; `IsMoltenVK()` only sets the *legacy* (non-native) budget to 128 (`vk_rasterizer.cpp:6055`).
- **[code]** Thresholds: budget `DefaultNativeBudget = 128` (`submission_policy.h:13`), or `EDEN_NX2_FLUSH_DRAWS`
  (`vk_rasterizer.cpp:6035`). New rule (`submission_policy.h:38`): flush when `counter >= budget`, or when
  `pass_boundary && counter >= budget/2`. `pass_boundary` is computed only for `budget/2 <= counter+1 < budget`
  (`vk_rasterizer.cpp:6057-6061`) and is true when any of these holds:
  - the caller is a compute dispatch: `DispatchCompute` and `PlayUnlentDispatch` call `FlushWork(true)` (`vk_rasterizer.cpp:3387, 3475`);
  - the scheduler has no render pass open and no deferred clear (`Scheduler::IsBetweenRenderPasses`, `vk_scheduler.h:192-195`);
  - the render-target dirty flag is set while a pass is open, so the next draw will switch pass (`texture_cache.h:3283`).
- **[code]** Counted ops: every draw (`PrepareDraw`), clear, `DrawTexture` and compute dispatch reaches `FlushWork`
  (`vk_rasterizer.cpp:998, 1139, 2129, 2752, 2961, 2988, 3387, 3475`). Before this commit a native title flushed after
  exactly 128 ops. Now, in every 128-op window, it flushes at the first boundary after op 64. Ocarina mixes compute
  dispatches (the upscaling network and others) and render-target changes through the frame, so most windows will
  likely end early. Submissions per frame rise from about N/128 to between N/128 and N/64 (at most double).
- **[code]** `Action::Flush` is `scheduler.Flush()` (`vk_rasterizer.cpp:6070`): one `vkQueueSubmit`, so one MoltenVK
  `MTLCommandBuffer` commit, plus Lichii's worker handoff.
- **Interaction with the keep-encoder MoltenVK patch** (`moltenvk/0007`/`0008`, which keeps the Metal render encoder
  across pipeline barriers inside one command buffer):
  - **[code]** In two of the three boundary cases (between passes; render targets about to change) the Vulkan render
    pass ends anyway, so the flush does not close an encoder the patch would have kept.
  - In the compute case (`ends_pass=true`), the flush comes before the dispatch is recorded, so the next compute
    encoder opens in a new command buffer. Compute encoders that MoltenVK would have kept running across dispatches
    can now split at that point. Each extra command buffer starts fresh encoders.
  - The patch's barrier coalescing within a command buffer is untouched.
- **[code]** No switch restores the old schedule: `EDEN_NX2_FLUSH_DRAWS=N` moves both thresholds (N and N/2). Only a
  revert of `submission_policy.h:38` brings back exactly 128.
- **[needs run]** Frame time and command-buffer count, A/B against a build with line 38 reverted. Use the
  Kokiri Forest walk/stand harness spec with `MVK_FRAMEPROF=<path>`, which writes command buffers and encoders per
  frame (TRACKER row 11). Upstream's intent is earlier GPU start, so less idle time; the cost is more commits. Which
  side wins on Metal is not knowable from code.

### #2319, #2425, #2350, #2449: render follower and render thread

#### Gate: fully off for us, and unsupported on MoltenVK anyway

- **[code]** `GpuSplit::RenderThreadOn()` (`gpu_split.cpp:163-166`) returns `EDEN_NX2_RENDER_FOLLOWER` when that is
  set (anything but `0` is on), else the new setting `render_thread`, which defaults to `false` (`settings.h:775`).
  The user's config has no `render_thread` key, so it is off.
- **[code]** The scheduler latches the gate at construction: `render_recorders{RenderThreadOn()}` and
  `buffer_arena{render_recorders && RenderSwitch("EDEN_NX2_BUFFER_ARENA")}` (`vk_scheduler.cpp:115-116`).
  `RasterizerVulkan` passes these to `ConfigureRenderFollower(requested, arena, supported)` (`vk_rasterizer.cpp:614-617`).
- **[code]** `supported` requires `!device.IsMoltenVK()` (`vk_rasterizer.cpp:616`), as it has since #2319. With
  `EDEN_NX2_RENDER_FOLLOWER=1` on MoltenVK, `MaybeStart` logs "GPU render follower: unsupported on this renderer or
  driver" and starts nothing. Whatever the gate says, the follower can never run on this setup.
- **[code]** Between #2319 and #2350 the follower defaulted on for supported devices. MoltenVK never qualified, so no
  build in the range ran it here.

#### What it restructured that runs with it off, and whether that is the old behaviour

| Restructured piece | Off path | Same as old? |
| --- | --- | --- |
| `BufferArena`: every buffer-side Vulkan command (render-pass exits, uploads, copies, barriers, clears, quad index tables, null and MoltenVK-tail fills, index/vertex/transform-feedback binds) | `enabled=false` (`vk_buffer_arena.cpp:70`), so `Submit` calls `Exec` at once (`vk_buffer_arena.cpp:98-115`). `Now()` returns `scheduler.CurrentTick()` (`:193`). `IsFree` and `TickOf` pass the tick straight through | **[code]** Yes. `Exec(BindIndexBody)` keeps the old epoch-based rebind skip, line for line with old `vk_buffer_cache.cpp:774-786`. The other `Exec` bodies were compared by shape only |
| Staging pool clock | `clock=nullptr` and divisor 1 (`vk_rasterizer.cpp:568-569`). `Now()`/`IsFree` use the scheduler (`vk_staging_buffer_pool.cpp:132`). `AreRegionsActive` keeps the old `KnownGpuTick` form (`:203`) | **[code]** Yes. The stream size is now `AlignDown(size, MAX_ALIGNMENT)`, a no-op for aligned sizes |
| `Scheduler::JoinRecorders` at every scheduler entry | `if (render_recorders)` only (`vk_scheduler.h:62-66`); before #2449 it called `JoinRender` and `PlayPending` unconditionally | **[code]** Yes, after #2449 |
| `RENDER_LEND` at rasterizer entries, `RenderOwned`/`BackOwned` checks in the texture cache, query cache and descriptor queue | `LendsToRender()` = `on_back_thread && render_owns` (`gpu_split.h:236-238`): a thread-local and a member load | **[code]** Yes, plus a few loads per entry |
| `PrepareDraw` deferred binding (`PreparedBinding`, #2319) | `deferred==nullptr` unless `scheduler.RenderRecordersEnabled() && split.CanPostRender()` (`vk_rasterizer.cpp:1386`). `ConfigureDraw` then calls `RecordBinding` at once | **[code]** Yes. The recorded lambda now captures a `PreparedBinding` (rescaling words, a null `shared_ptr`, optionals) instead of separate scalars: a slightly larger closure per draw |
| Ocarina hooks (`NoteOcarinaDraw`, camera/actor capture) | `NoteOcarinaDraw` (`vk_rasterizer.cpp:1583`) is the old inline code moved into a function. Direct path: `if (OcarinaTemporalEnabled()) TrackOcarinaDraw(...)` (`:1435-1437`) | **[code]** Yes after #2449. Between #2425 and #2449, `CaptureOcarinaFacts` ran for every Ocarina draw into a B10G11R11 target whatever the upscaler: a heap allocation of more than 13 KiB plus a camera-buffer read. #2449 restored the gate. `CaptureOcarinaFacts` (`:5238`) now serves only the posted path (`:2094`) |
| `BufferCache::WriteMemory` | `owner \|\| collects` with `collects = BufferArena::Collecting()` false. The inline-page-write check moved into `InlinesPageWrite` (`buffer_cache.h:307`) | **[code]** Yes |
| Query cache payload reports | see the next row | **No (always on).** `CounterReport` with Low accuracy and `Payload` writes immediately and queues the value itself (`AddSyncValue`, `query_cache.h:309-313`). Old code allocated a query, queued its id, wrote, then freed the id; a reused id could sync another query's value. A correctness fix with slightly less work per report |
| Query sync (`SyncValues`) | the else branch is the old `ObtainCPUBuffer` loop | **[code]** Yes |
| GPU split waits (`Drain`, `WaitFor`) | `on_engine` false, so `consumed_cache >= target` (#2449 `gpu_split.cpp`). `FrontPosition` reads `consumed` while `two_positions` is false | **[code]** Yes |
| `GPU::Impl` sync requests | `WaitRender` only if `on_back_thread && RenderPending()`. #2215's lock-free check also sits here | **[code]** Yes |
| Memory manager write guards (`GuardStreamWrite`, `StampWrite`) | `split.Guarding()` false | **[code]** Yes, plus a branch per write |
| Debug server | new tool `render_follower` (`nx2_debug_tools.cpp:790`), which throws "not running" here | **[code]** The harness tool list grows by one; nothing else changes |

- **[needs run]** The off path was checked by its gates, not by reading every one of #2425's ~10,000 lines. To confirm
  no regression, A/B the frame time at the test spot against the pinned build.

#### Switches added (all off unless the follower runs)

- The gate: `EDEN_NX2_RENDER_FOLLOWER`, read through `RenderThreadOn`, and the setting `render_thread`.
- Port switches, each "on unless `=0`", read only when the follower starts:
  - `EDEN_NX2_BUFFER_ARENA`, `EDEN_NX2_RENDER_RING`, `EDEN_NX2_RENDER_PLAYED`, `EDEN_NX2_RENDER_OWNS`;
  - `EDEN_NX2_RENDER_UNLEND` and its `_CLEAR`, `_DISPATCH`, `_FAST_DELTA`, `_MESH` variants;
  - `EDEN_NX2_RENDER_WAITS_E`, `EDEN_NX2_RENDER_INVAL_E`, `EDEN_NX2_RENDER_GATHER_E`, `EDEN_NX2_RENDER_PAYLOAD_E`,
    `EDEN_NX2_RENDER_FLUSH_E`, `EDEN_NX2_RENDER_QUERY_FLUSH_E`, `EDEN_NX2_RENDER_QUERY_SYNC_E`,
    `EDEN_NX2_RENDER_SOFT_RELEASE_E`;
  - the `EDEN_NX2_RENDER_POST_*` family (`gpu_split.cpp` post_switches).
- Tuning and diagnostics: `EDEN_NX2_RENDER_SPIN_US`, `EDEN_NX2_RENDER_VERIFY_EVERY`, `EDEN_NX2_RENDER_VIEW_VERIFY`,
  `EDEN_NX2_PENDING_WRITE_TRACE`.
- `EDEN_NX2_INLINE_PAGE_WRITES` and `EDEN_NX2_INLINE_DEFER` only moved, with the same meaning.

### #2173: constant-buffer rewrites out of the fast-draw delta (DK Bananza)

- **[code]** Fast draws are on for every title (`nx2_fast_draw.h:79`; only tests turn them off).
- **[code]** `WriteBoundConstantBuffer` now notes a write in the delta only when one of these holds
  (`maxwell_3d.cpp:1269-1273`):
  - the page may be GPU-written;
  - the data differs from memory (`ConstantBufferDataMatches`);
  - a memory change landed since the last full resolve;
  - the range is not cached.
- **[code]** This costs a compare per constant-buffer upload. Unchanged rewrites no longer break kept draws, so it can
  only reduce resolves.
- **[code]** Every guest write that reaches `HandleRasterizerWrite`, and every change in a page's watched state, now
  runs `BeginMemoryChange`/`EndMemoryChange`: an atomic add, a seq_cst fence, an atomic sub (`memory.cpp:449-452, 1086, 1098`;
  `nx2_fast_draw.h:146-158`). These are slow-path writes to watched pages, so it adds little.
- **[needs run]** Any frame-time change. A walk A/B would show it; the profile line `fast_draw_stats` counts kept
  against looked-up draws (`EDEN_NX2_GPU_PROFILE=1`).

### #2215: per-draw buffer-cache work (DK Bananza)

- **[code]** All always on:
  - a disabled vertex stream clears its dirty flag after one resolve (`buffer_cache.h:3225`);
  - LRU touches happen once a frame per slot (`:2517, 2679`);
  - memos on `ResolveMultiRangeStorage` (`:2825`) and `FindBuffer` (`:3694`; off when the GPU fence is Accurate; ours is Immediate);
  - `TickWork` skips the mutex when no sync request is queued (`gpu.cpp:229`).
- **[code]** Each is a cache of a lookup with an `Nx2Perf::Verify` cross-check. Expect slightly less back-thread time per draw.
- Pinned patch `0003` (PR #1902) edits `BindHostGraphicsUniformBuffer`, which this commit also edits (`:2636-2679`):
  expect a rebase conflict.

### #2262: declared sizes of native NVN storage descriptors

- **[code]** A read-only native graphics binding from bank 0 whose next qword is a valid size larger than the bare
  8 MiB range is bound to that size (`buffer_cache.h:1913`, `:4544-4549`). Before, only compute bindings took the size.
- Applies to any Switch 2 title. Ocarina's comments here concern table pointers (grass, light probes), which are a
  separate branch.
- **[needs run]** Whether Ocarina has such slots: the log line "Native graphics storage bindings: N reach past 8 MiB
  through their size word" (`:4601`) every 10 s. If N > 0, compare pictures.

### #2296: texel buffer views clamped; invalid ones skip the draw

- **[code]** `BindTextureBuffer` (`vk_buffer_cache.cpp:~440-495`):
  - clamps the range to the buffer, to `maxTexelBufferElements` and to whole blocks (`vk_texel_buffer_range.h`);
  - checks the offset against `GetTexelBufferOffsetAlignment` (from `VK_EXT_texel_buffer_alignment` / Vulkan 1.3
    limits, else `minTexelBufferOffsetAlignment`);
  - checks format support.
- **[code]** On failure it logs "Invalid texel buffer binding: …" (up to 32 times) and `RejectTexelBuffer()`s.
  `GraphicsPipeline::ConfigureDraw` then returns false (`vk_graphics_pipeline.cpp:1737`) and
  `ComputePipeline::Configure` returns Failed (`vk_compute_pipeline.cpp:737`): **the draw or dispatch is skipped**.
- **[code]** Before, Lichii created the view with whatever offset and size the guest gave. MoltenVK may have accepted a
  misaligned or oversized view.
- **[code]** `vkCreateBufferView` exceptions are now contained (a null view; device loss reported).
- **[needs run]** Grep a session log for "Invalid texel buffer binding" and "vkCreateBufferView failed". If either
  appears, missing geometry or effects are possible. Watch the picture at the test spot and Gerudo Valley.

### #2402: GPU tick waits in slices; watchdog

- **[code]** `MasterSemaphore::Wait` waits in 250 ms slices (`vk_master_semaphore.cpp:24`) and re-reads the counter.
  Normal waits are unaffected.
- **[code]** The watchdog `EDEN_NX2_GPU_WATCHDOG=<s>` (30 s minimum, any non-number means 45; `:34-47`) is off unless
  set. When set, it exits the process after no GPU progress.
- AGENTS.md warns that a hidden window can trip it. That matters for harness runs with a covered window: leave it unset.
- Pinned patch `0001` edits `vk_master_semaphore.h`; this commit adds members to it, so check the rebase there.

### #2393: ASTC arrays transcoded in batches on every GPU

- **[code]** The batching change only removes the `IsIntegrated()` condition (`vk_texture_cache.cpp:5604`). M4 Pro is
  integrated and was batched before, so nothing changes for us.
- **[code]** The path runs only for ASTC images Lichii decodes itself (`AccelerateImageUpload`,
  `WillUseGpuBcnTranscode`, `:5516`). Apple GPUs sample ASTC natively.
- **[needs run]** Whether Ocarina's 90-layer ASTC array is decoded at all on MoltenVK: log "ASTC" lines at load.

### #2237 and #2247: the GPU front and command-list copies sleep instead of yielding

- **[code]** `GpuSplit::WaitForSpace` pauses 4096 times, then calls `SleepForBack(target)` (`gpu_split.cpp:515-536`).
  `Drain`'s wait for the back's idle hook sleeps too. `SleepForBack` (`:1028-1042`) parks on `front_wake.wait`
  (libc++ uses `__ulock_wait` on macOS); the back calls `NotifyFront` after `back_quiet`.
- **[code]** Command-list copy waits park on `completed.wait` (`dma_pusher.cpp:196`).
- Effect: the front thread (guest submit side) gives up its core instead of spinning on `yield`. The cost is wake-up
  latency on each long wait.
- **[needs run]** Frame time and the P-core share of the GPU front thread in a walk. `EDEN_NX2_GPU_PROFILE=1` gives
  split waits by site.

### #2415: split register writes across interleaved GPFIFO calls

- **[code]** A non-macro method whose data is split, followed by an entry that is neither contiguous nor the same size,
  is treated as a call when a later entry in the list starts at the split end (`dma_pusher.cpp:568-584`). The method
  is parked and resumed there.
- **[code]** Logs "Split method … is a call" (up to 8 times). Applies to every Switch 2 title's command stream.
- **[needs run]** That log line in an Ocarina session. If it appears, check the picture.

### #2312: GPFIFO submit headers inline

- **[code]** `ioctl_serialization.h` / `nvhost_gpu.cpp`: small submits avoid a heap allocation. CPU-side only; no
  behaviour change.

### #2289: skip mesh draws with pending pipelines

- **[code]** The setting `skip_unbuilt_mesh_draws` defaults to false (`settings.h:710`); the check is in
  `vk_pipeline_cache.cpp:2721`. Off: mesh draws still wait for their pipeline, as before.
- Pinned patches `0001`/`0002` touch `vk_pipeline_cache.cpp`: rebase overlap.

### #2331, #2344, #2349: per-game precache, driver blobs

- **[code]** `build_all` is now `build_all_cached_shaders || WarmRequested(…)` (`vk_pipeline_cache.cpp:1650`). Ours is
  already true. No `warm-compute.requested` exists in `~/.cache/lichii/shader/0400486024dec000/`, which holds
  `warm-compute.bin` and `.count` only.
- **[code]** `precache_shaders` stays Off by default (`settings.h:717-718`), so no precache runs at boot.
- **[code]** The precache marker variant gained an input (`WarmVariant(persisted)`), which only matters when a precache
  runs.
- **[code]** Driver blobs (#2349) are the `VK_KHR_pipeline_binary` store (`vulkan_device.h:1279-1282`).
- **[needs run]** Whether MoltenVK exposes `VK_KHR_pipeline_binary` (the boot log's extension list). If it does not,
  #2349 does nothing here.

### #2354: shader jobs on a 32 MiB stack (macOS)

- **[code]** Each shader worker runs its loop inside a pthread created with a 32 MiB stack (`shader_jobs.cpp:30, 230`).
  The outer `std::thread` stays alive, joined on the inner one. Name and priority are set on the inner thread.
- **[code]** `RunOrWait`, when the caller runs a job's stage itself, wraps it the same way (`:364, 369`). This is the
  scheduler thread when a draw or dispatch needs a pipeline now. It costs a `pthread_create` and `pthread_join` per
  such stage, on a thread with default priority.
- Purpose: a SPIRV-Cross `CFG::walk_from` stack overflow on an Ocarina compute program during Precompile All Shaders
  (Apple M6, #1366). On our path it guards the same overflow in MoltenVK's SPIR-V to MSL conversion. It removes a
  crash risk on cold caches.
- **[needs run]** A cold-Metal-cache boot (the TRACKER row 15 measurement): boot time and stutter on first sight of
  shaders. A walk where `RunOrWait` fires (pipelines not yet built) would show any extra cost.

### #2384: header byte-offset handles only for Switch Sports Resort

- **[code]** `UsesHeaderByteOffsetHandles` is true only for `0x04008E001F098000` (`texture.h:167-169`). Before this
  commit it was true for every native-tiling title, including Ocarina.
- **[code]** The rule only fired for handles past the pool limit that are multiples of 32 (`texture.h:175-179`). Such
  a handle in Ocarina now stays out of range instead of being redirected to `index/32`.
- **[code]** Shader cache v2 records gain a rule marker (`shader_environment.cpp:104, 416`). Loading an older record
  of a native program drops every texture classification whose handle is a nonzero multiple of 32
  (`shader_environment.cpp:1298-1310`). A translation that reads one throws, and `LacksRecordedValue` reports it
  (`shader_environment.h:313-316`).
- **[code]** The prebuild marks the record incomplete (`vk_pipeline_cache.cpp`, `incomplete_prebuilds`), and the
  pipeline is recorded again at first use.
- **On the first boot after the rebase**, some share of Ocarina's cached pipelines (those with any texture handle
  that is a multiple of 32) fail their prebuild and build in play. With `native_async_draws=1` their draws can be
  skipped while they build: stutter and missing draws once.
- **[needs run]** Two boots after the rebase. Count prebuild failures and "incomplete" records in the first; the
  second should be clean. Check the picture for textures that changed since the pinned build (the out-of-pool case).

### Diagnostics and other-platform commits

- **#1811** `EDEN_DKB_GPU_SITES` (`vk_scheduler.cpp:159`, `vk_scheduler.h:259`): the per-command timestamp pool now
  needs this switch as well as `EDEN_DKB_FRAME_TRACE`. Our `P60_SYNC_TRACE`/frame-trace measurements with
  `EDEN_DKB_FRAME_TRACE=1` get cheaper than before. Older frame-trace numbers are not comparable one to one.
- **#2464**:
  - present raw images are made on first use (`layer.cpp:225`);
  - SMAA writes zero where there is no edge;
  - FSR 3/SMAA images are shared.
  With `anti_aliasing=0` and FSR off, only the lazy raw images apply.
- **Frame generation:**
  - #1633 renames `FrameGenType::Fsr3` to `OpticalFlow` at the same index 1, so the user's `frame_gen_type=1` keeps
    its meaning;
  - #2406 adds `FlyHigh` (Windows) and `frame_gen_flyhigh_protect_hud`;
  - #2386 is shader work on the optical-flow path.
  All are off with `frame_gen=false`.
- **#2253** `EDEN_NX2_MME_STARTUP_CAPTURE` (`nx2_mme_capture.cpp:52`). With it off, the parser only passes a label
  string. `CheckLiveRead` gating is equivalent, since `submitted_copy` was only set with `EDEN_NX2_LIVE_READ_CHECK`.
- **#2316** applies to discrete GPUs only (`SelectDeviceBufferPoolBlockSize(discrete, …)`, `vulkan_device.cpp:2572`).
- **#2311** applies to AMD GCN/Polaris only (`vulkan_device.cpp:752`).
- **#1799** status-bar count only.
- **#2347** log text only.
- **#2512** logs "No D24S8 depth attachments: Z24 depth is stored as a float" (`vulkan_device.cpp:640`). Expect it on
  Apple Silicon.
- **#2495** `EDEN_NX2_FRAME_DUMP_FIRST_PASS` (`vk_frame_dump.cpp:336`), off.
- **#2436** OpenGL only.

### Outside this section's list but relevant (noted for the parent)

- **#2421 047de9468d** (FragDepth rounded to D24 values when the host has no D24 depth). Apple Silicon has no D24S8,
  so this applies to us.
  - `info.quantize_frag_depth_d24` is set for fragment shaders drawing into Z24 targets (`vk_pipeline_cache.cpp:342`).
  - Those shaders get rounding code: new SPIR-V and MSL, so those pipelines miss the Metal cache once.
  - This can change depth-equal tests and decals.
  - **[needs run]** First-boot compile count, and the picture where decals and fog meet geometry.

### Overlap with the pinned Lichii patches (rebase conflicts to expect)

| Pinned patch | Files these commits also change |
| --- | --- |
| `0001` (PR #1970, Mac support) | `vk_buffer_cache.cpp/.h` (#2296, #2425, #2449), `vk_master_semaphore.h` (#2402), `vk_pipeline_cache.cpp` (#2289, #2331, #2384, #2421, #2425, #2449), `vk_scheduler.cpp` (#2425, #2449, #2393, #1811), `vk_texture_cache.cpp/.h` (#2393, #2459, #2186), `texture_cache.h`/`texture_cache_base.h` (many), `vulkan_device.cpp/.h` (#2296, #2316, #2311, #2402, #2512) |
| `0002` (mesh demotion) | `vk_pipeline_cache.cpp` |
| `0003` (PR #1902, uniform re-uploads) | `buffer_cache.h` (`BindHostGraphicsUniformBuffer`: #2215; `WriteMemory`: #2425), `buffer_cache_base.h`, `vk_query_cache.cpp` (#2425) |
| `0005` (path-60) | `vk_rasterizer.cpp` (#2319, #2425, #2449, #2481: the `PrepareDraw` and Ocarina upscale hunks), `vk_scheduler.cpp/.h` (#2425, #2449, #2481), `vk_buffer_cache.cpp/.h` (`CanReorderUpload` area: #2425, #2296), `gpu_split.cpp` (#2237, #2319, #2425, #2449), `nx2_list_slots.cpp` (#2425) |
| `0006` (JIT entry points) | `nx2_debug_tools.cpp` (#2425 adds `render_follower` next to the handlers table) |

## Appendix B: texture cache, shader recompiler, stamps and caches

Scope: commits in `d2ca32974d..148dd9c3c4` that touch the texture cache, `range_map`, the shader recompiler and the
shader caches, read for this setup (MoltenVK on an Apple M4 Pro, OoT `0400486024DEC000`, native tiling, gpu_accuracy
Low, 1x, precache_shaders Off). Paths are in the new tree (`148dd9c3c4`) unless a line says otherwise. Evidence from
logs is from `~/.local/share/lichii/log/eden_log.txt` and `.old.txt` (pinned build, sessions of 2026-11-19).


### Commit by commit

#### #2290 64ea088ac6: recover from failed host scratch allocations

- `UploadImageContents` reads the guest image through `gpu_memory->GetSpan` and falls back to
  `ReadBlockUnsafe` into `swizzle_data_buffer` [code] `src/video_core/texture_cache/texture_cache.h` (the
  `std::span<const u8> swizzle_data` block in `UploadImageContents`, about line 4050). Before, the same was done by
  `GpuGuestMemory<…UnsafeRead>`. Same bytes.
- `SwizzleImage` (write-back of GPU-written images to guest memory) takes one direct span over all layers when the
  range is contiguous, else per layer, else a scratch copy with `ReadBlockUnsafe`/`WriteBlockUnsafe`
  [code] `src/video_core/texture_cache/util.cpp` `SwizzleImage` and `SwizzleBlockLinearImage` (about lines 535–580,
  1590–1640). Same writes as the old `GpuGuestMemoryScoped<…UnsafeReadWrite>`.
- `std::bad_alloc` in an upload or a collector write-back is caught: the image keeps `CpuModified`, images of 64 MiB or
  more wait 60 frames, one error line per 10 s [code] `texture_cache.h` `NoteHostOutOfMemory`, `RefreshContents`.
  `ScratchBuffer::resize_destructive` frees before growing [code] `src/common/scratch_buffer.h:76-82`.
- For us: no change unless the host runs out of memory. [needs run] none needed; a picture check of a normal walk
  covers the rewritten swizzle path.

#### #2186 5bcff5fb4b: FSR 3.1 for The Duskbloods

- The texture-cache part accepts D24 depth (besides D32F) for the DLSS-replacement depth view
  [code] `texture_cache.h:3120`, `src/video_core/dlss_contract.h` `IsUpscalerDepthFormat`. The capture of the
  depth/motion inputs and the retry chain are in `KeplerCompute::ScaleDlssRenderRegion`
  [code] `src/video_core/engines/kepler_compute.cpp:1585-1645`, reached through `CapturedPasses(program_id)`, which
  knows Fire Emblem, Star Fox and The Duskbloods only [code] `src/video_core/fire_emblem_upscale.h:53-60`.
- OoT's network goes through `BypassOotNetwork` [code] `kepler_compute.cpp:1219-1250`, not touched. Other game only.

#### #2167 be37029a1e: spill collect

- `RunGarbageCollector(out_of_memory, at_critical)` [code] `texture_cache.h:1765`. `spill_collect` is set only when
  `runtime.TakeSpilledBytes()` is non-zero [code] `texture_cache.h:1441-1480`, which comes from
  `MemoryAllocator::NoteHostPlacement`; that returns early when `device.IsIntegrated()`
  [code] `src/video_core/vulkan_common/vulkan_memory_allocator.cpp:354`. MoltenVK reports the Apple GPU as an
  integrated GPU, so no spill is ever counted. The only "spill" word in the pinned build's log is unrelated.

#### #2305 9f0d96917b: Maxwell GOB hint for BC7

- Gate: `maxwell_gob_layout = load_store_hint != 0 && type != 3D && format is BC7_UNORM/BC7_SRGB`, block linear only
  [code] `src/video_core/texture_cache/image_info.cpp:49-51`. Such an image is stored and decoded without native
  tiling [code] `texture_cache.h:4277`, `texture_cache.h:4690`.
- Always-on cost: `VisitImageView` now calls `bytes_ready` per bound view (a flag test when the image is not hinted)
  [code] `texture_cache.h:2443-2456`; CPU writes covering a GPU-written native image set `GuestReplacedContents`
  [code] `texture_cache.h` (the block after `ColorTargetWrittenBeforeThisFrame`, about line 2520).
- For OoT: whether any BC7 texture carries the hint is not known from code. The only assert that names the hint is in
  the cube-array case [code] `image_info.cpp:112`, so the absence of assert lines in the log proves nothing.
  If OoT has such textures, the old build decoded them with the native layout and the new build with Maxwell GOBs:
  a picture change on those textures. [needs run] one boot with a temporary log line where `maxwell_gob_layout` is
  set (or a GPU trace of TICs), plus side-by-side screenshots in Kokiri Forest and Gerudo Valley.

#### #1898 3f7cb26224: swizzle 16-byte units GOB by GOB

- The `TO_LINEAR` (linear to block linear) branch for 16-byte units walks the block-linear side in address order
  [code] `src/video_core/textures/decoders.cpp:85-118`. Used for write-backs of 16-byte formats. Same bytes (the
  commit's microbenchmark and tests); faster write-back copies. No picture effect expected.

#### #2360, #2358, #2414, #2488

- #2360: `ForEachSparseSegment` skips untranslatable segments with up to 8 warnings [code] `texture_cache.h:5334-5346`.
  Sparse images only.
- #2358: Windows API only [code] `src/common/memory_detect.cpp:219-230`.
- #2414: the pitch-linear unswizzle copies `min(output, guest_size)` bytes instead of asserting
  [code] `src/video_core/texture_cache/util.cpp:930-940`.
- #2488: `current_unswizzle_frame{}` [code] `src/video_core/texture_cache/texture_cache_base.h:1007`; read only by
  `TickAsyncUnswizzle` after `unswizzle_queue.empty()` returns [code] `texture_cache.h:4560-4567`; the queue is filled
  only with `gpu_unswizzle_enabled` [code] `texture_cache.h:3721-3730`, which the user's config has false.

#### #2435, #2470, #2452: other games

- #2435: `Settings::GetCurrentProgramID() == Xc2ProgramId` (`0x0400E95004038001`) [code] `texture_cache.h:56` and its
  uses.
- #2470: `UsePaddedTargetWidths()` needs `DkbProgramId` (`0x040074A01BF12000`) [code] `texture_cache.h` (definition after
  `FindColorBuffer`, about line 5245). `IsPaddedSquare` keeps the old test, now through `IsPaddedWidth(info, height)`
  [code] `util.cpp` (`IsPaddedWidth`/`IsPaddedSquare`), so OoT's padded-depth lookup is unchanged.
  `RequireBlockLayout` is passed only from the DKB blit path.
- #2452: `WritebackDefault` is Duskbloods test or Kirby NS2E (`0x04004D300C5AE001`)
  [code] `src/video_core/texture_cache/writeback_switches.h`.

#### #2459 1c310d3774: Mario Kart World lightmaps

- `CanCompactLayers` (BC6H arrays) runs only when `OutOfMemory()` after the normal allocation
  [code] `src/video_core/renderer_vulkan/vk_texture_cache.cpp` (Image constructor, the `CompactBc6hFirstMip` block).
- The allocator change is general: a too-large image (`IsTooLargeToBack`) for a caller that may fail is refused at
  once [code] `vulkan_memory_allocator.cpp:270-281`; an unbacked sparse image needs 2D sparse residency and a
  non-zero `vkGetPhysicalDeviceSparseImageFormatProperties` count [code] `vulkan_memory_allocator.cpp` (`CreateUnbackedImage`).
  MoltenVK offers no sparse residency, so on this Mac an image that does not fit now fails (logged) where it used to
  get an unbacked image. Only matters when an image allocation fails, which the pinned build's log never shows.
- The loader now requires `vkGetPhysicalDeviceSparseImageFormatProperties` [code] `src/video_core/vulkan_common/vulkan_wrapper.cpp`
  (`Load` of the instance table). MoltenVK exports it (`MoltenVK/MoltenVK/Vulkan/vulkan.mm:636` in the pinned
  MoltenVK tree), so instance creation is unaffected.
- `CalculateGuestSizeInBytes` and `LayerMipOffset` move to 64-bit sizes [code] `util.cpp`, `src/video_core/texture_cache/image_base.cpp`;
  the sub-image test is now `diff >= guest_size_bytes` (was `>`), which rejects an address exactly at the end of an
  image. Same for every in-range lookup.

#### #2485 136b9a60d7: keep retired images through their delete tick

- `DeleteImage` hands a retained image to `retained_image_keepers` with the current tick
  [code] `texture_cache.h` (`DeleteImage`, about lines 5905-5925); `TickFrame` frees them once `runtime.IsFree(tick)`
  [code] `texture_cache.h:1366-1384`. Async unswizzles of a deleted image are dropped [code] `texture_cache.h` (`DeleteImage`,
  about line 5823). Always on; fixes a possible use-after-free; images live a few frames longer when a download is
  queued.
- New log lines: "Free guard (session): …" every 600 frames when a count changed, and up to 8 "Free guard: …"
  warnings. The harness reads no such line, but anything that greps warnings counts them.

#### #1858 c6dd1d0214: RangeMap

- `InternalMap` computes both bounds once and erases the range in one call [code] `src/common/range_map.h:106-130`.
  The map always holds the sentinel at the minimum key [code] `range_map.h:23-25`, so the reordered `begin()` test
  is never hit with an empty map; results are the same. Used by the GPU memory manager's `kind_map`
  [code] `src/video_core/memory_manager.h:326`.

#### #2301, #1763, #2480: shader IR passes, same output

- #2301 `TrackAddend` with an explicit stack visits the same terms in the same order and returns `nullopt` on
  ambiguity as before [code] `src/shader_recompiler/ir_opt/global_memory_to_storage_buffer_pass.cpp:486-512`.
- #1763 `ContainsAddr` replaces `std::ranges::find` in five places, each only compared with `end()`
  [code] same file, `ContainsAddr` near line 45.
- #2480 `check_through_shuffle` returns false for an immediate [code] `src/shader_recompiler/ir_opt/constant_propagation_pass.cpp:776-778`.
  Before, `InstRecursive()` on an immediate was undefined behaviour (a crash or garbage); a shader that compiled
  before compiles the same.
- All three change the emission stamp (they are in `shader_recompiler/`), not the SPIR-V for OoT.

#### #2291 d62a361587: single-candidate routes on NVIDIA

- `select_global_memory_buffer` is set only for `VK_DRIVER_ID_NVIDIA_PROPRIETARY`
  [code] `src/video_core/renderer_vulkan/vk_pipeline_cache.cpp:689`; `route_single_candidates` only when that is set
  [code] `src/video_core/renderer_vulkan/pipeline_shader_emission.h` (the `routed_profile` block). With both false,
  `DefineGlobalMemoryFunctions` takes the same branches as before [code] `src/shader_recompiler/backend/spirv/spirv_emit_context.cpp:1099-1110, 1229-1260, 1532-1546`.
  Same SPIR-V on MoltenVK; changes the emission stamp.

#### #2416 168924ad52: Hyrule Warriors' gloom decal shader (lowering)

- Not gated by game: opcode rules in `LowerToMaxwellWith` [code] `src/shader_recompiler/frontend/ampere/lower_to_maxwell.h`:
  `0xf55/0xf56` lowered to nothing (`:4024-4027`, also accepted in the control-flow and gather proofs `:143`, `:182`,
  `:2710`, `:2781`); MOV with a single-lane write mask lowered to a lane-id predicated MOV (`:3195-3213`); FSWZADD
  ignores the `.NDV` bit (`:1262-1263`); TEX keeps `.NDV` as Maxwell bit 35 (`:2908-2965`).
- Programs that failed lowering before (they threw "Native shader at …" and the draw was lost,
  [code] `src/video_core/shader_environment.cpp:793-799`) can lower now. The pinned build's two kept logs hold no
  "Native shader at" line, so OoT hit none of those in those sessions.
- One rule changes output for a program that lowered before: a depth-compare TEX of dimension 5 with `.NDV` set no
  longer takes the depth-compare fast path (`!insn.Bits(77, 1)` added at `:2880`) and is lowered by the general TEX
  path with the NDV bit kept. Whether OoT has such an instruction is not known from code. Its lowered code, so its
  `unique_hash`, would change, its pipelines would be rebuilt, and its sampling could change.
- [needs run] the first boot's line "Shader cache v2: N programs of another build lowered again, M to other code or
  texture bound buffer, K pipeline records moved to it" [code] `vk_pipeline_cache.cpp:1620-1624`: M = 0 means no OoT
  program's lowered code changed.

#### #2421 047de9468d: FragDepth rounded to D24

- Gate: `quantize_frag_depth_d24 = depth_enabled && !device.SupportsD24DepthBuffer() && zeta format is one of the
  four Z24 formats` [code] `vk_pipeline_cache.cpp:341-347`; emitted only when the fragment shader stores FragDepth
  [code] `src/shader_recompiler/backend/spirv/spirv_emit_context.cpp:2082-2086`,
  `src/shader_recompiler/backend/spirv/emit_spirv_context_get_set.cpp:517-555`.
- `SupportsD24DepthBuffer()` is `IsFormatSupported(VK_FORMAT_D24_UNORM_S8_UINT, DEPTH_STENCIL_ATTACHMENT, Optimal)`
  [code] `src/video_core/vulkan_common/vulkan_device.cpp:636-641` (same test in the old tree). In the pinned MoltenVK,
  `supportsDepth24Stencil8 = mtlDev.isDepth24Stencil8PixelFormatSupported` (`MoltenVK/MoltenVK/GPUObjects/MVKDevice.mm:128`),
  false on Apple GPUs; the format's caps are then cleared (`MVKPixelFormats.mm:1494`) and its Metal format set
  invalid (`MVKPixelFormats.mm:1507`), and format properties come from that invalid format, so no feature bits.
  So for us the rounding is on wherever the game writes FragDepth into a Z24 target. Lichii already stores Z24 as
  D32_SFLOAT_S8 here; that is not new.
- The adreno LRZ workaround that adds FragDepth to every fragment shader is Adreno only
  [code] `src/shader_recompiler/frontend/maxwell/translate_program.cpp:528`, so only shaders that write depth
  themselves are affected.
- Effect: such shaders get about a dozen extra ALU instructions and a FragCoord input; depths they write snap to the
  24-bit grid unless equal to FragCoord.z. That brings equal-depth tests between passes closer to the console; a
  picture change only where two passes wrote depths a few ULPs apart. Their SPIR-V changes, so MoltenVK compiles
  those pipelines again (a Metal cache miss); Lichii's own record keys do not change.
- [needs run] whether OoT writes FragDepth into Z24 at all: a frame dump or a temporary log line counting pipelines
  built with `quantize_frag_depth_d24`; and the D24 info line from #2512 at boot.

#### #2384 20a16f0914: header byte-offset handles only for Switch Sports (cache effect)

- `UsesHeaderByteOffsetHandles(native_tiling, program_id)` is true only for `0x04008E001F098000`
  [code] `src/video_core/textures/texture.h:167-169`. Before, every Switch 2 title read a handle as a byte offset
  when `index > limit && index % 32 == 0 && index / 32 <= limit`; now OoT reads such a handle as a plain index
  [code] `texture.h:171-176`, `texture_cache.h:1942-1955`, `shader_environment.cpp:480-483, 1158-1161`.
  If OoT ever bound a handle past the TIC limit that was a multiple of 32, it now gets another texture (likely a
  null one). [needs run] picture comparison at the test spots.
- Records written before carry no `HEADER_BYTE_OFFSET_RULE_KEY` marker, so for every native program the load drops
  its texture classifications at non-zero handles that are multiples of 32
  [code] `shader_environment.cpp:1298-1311`. A pipeline whose translation then reads a dropped handle throws,
  is marked incomplete and is not built at boot [code] `vk_pipeline_cache.cpp:1484-1487, 1838-1845`; it is built when
  the game first draws it and recorded again, superseding the record [code] `vk_pipeline_cache.cpp:3606-3610`.
  With async shaders and Bounded draws, those draws are skipped until the build finishes: possible pop-in and
  more in-game builds in the first session after the update, none after. All 3,480 graphics and 619 compute
  records (pinned build's `shader_load_end` line) are candidates; how many read such a handle is not known.
  [needs run] first boot on a copy of the real cache, compare the boot's `shader_load_end` `queued=` and the number
  of pipelines built during the first walk against a second session.

### Stamps and caches

#### What is hashed

- **Lowering stamp** (`ShaderCacheV2::GeneratedLoweringStamp`): SHA-256 over `src/shader_recompiler/frontend/ampere/*`,
  `src/video_core/mkw_wave_workaround.h`, `native_lowering.cpp`, `native_lowering.h`
  [code] `src/video_core/CMakeLists.txt:571-589`, `CMakeModules/GenerateShaderLoweringStamp.cmake`. Same rule in both trees.
- **Emission stamp** (`ShaderWarm::GeneratedEmissionStamp`): all of `src/shader_recompiler/**/*.{cpp,h,inc}` except
  the GLASM/GLSL backends, plus the lowering inputs, `renderer_vulkan/pipeline_shader_emission.h`,
  `shader_environment.{cpp,h}` [code] `src/video_core/CMakeLists.txt:590-620`.

#### Files in the range that are hashed

| File | Commits | Stamp |
| --- | --- | --- |
| `shader_recompiler/frontend/ampere/lower_to_maxwell.h` | #2416 | lowering and emission |
| `shader_recompiler/backend/spirv/emit_spirv_context_get_set.cpp`, `runtime_info.h` | #2421 | emission |
| `shader_recompiler/backend/spirv/spirv_emit_context.cpp` | #2291, #2421 | emission |
| `shader_recompiler/profile.h` | #2291 | emission |
| `shader_recompiler/ir_opt/global_memory_to_storage_buffer_pass.cpp` | #2301, #1763 | emission |
| `shader_recompiler/ir_opt/constant_propagation_pass.cpp` | #2480 | emission |
| `video_core/renderer_vulkan/pipeline_shader_emission.h` | #2291 | emission |
| `video_core/shader_environment.{cpp,h}` | #2384 | emission |

Both stamps change [code]. The pinned patches touch emission inputs (0001: `emit_spirv.cpp`, `emit_spirv_atomic.cpp`,
`spirv_emit_context.{cpp,h}`, `collect_shader_info_pass.cpp`, `shader_info.h`; 0004: `emit_spirv_mesh.cpp`; 0005:
`emit_spirv.cpp`, `emit_spirv_instructions.h`, `emit_spirv_tensor.cpp`, `spirv_emit_context.h`) but no lowering
input, so the pinned build's lowering stamp equals stock `d2ca32974d`'s and the rebased build's will differ from
both because of #2416 alone [code] (`grep '^diff --git'` over `patches/lichii/*.patch`).

#### What a changed lowering stamp does at the first boot

- Every Program record whose stamp differs is decoded and lowered again on the shader job threads before any
  pipeline is built (`build_at_boot`) [code] `vk_pipeline_cache.cpp:1565-1600`,
  `src/video_core/renderer_vulkan/vk_shader_cache_v2.cpp:295-330`. Programs whose code and texture-bound buffer come
  out the same are re-recorded with the new stamp; the others get new records, their pipeline records are rekeyed and
  the old keys tombstoned [code] `vk_shader_cache_v2.cpp:332-365`, `vk_pipeline_cache.cpp:1600-1624`. Lookups of a
  stale program in play count as `Stale` and lower again [code] `src/video_core/shader_cache_v2/cache.cpp:72-106`.
- Cost: one extra lowering of every stored program at the first boot (CPU, parallel); pipelines whose programs did
  not change keep their keys, so the Vulkan pipeline file still hits. [needs run] first boot time to in-game and the
  "lowered again" line, against a second boot.
- An A/B harness that alternates the pinned and the rebased build on one cache makes each build re-lower every
  program at each switch (each sees the other's stamp), and #2384 and #2416 rewrite records under it. Run the
  comparison in a private data root with a copied cache, as the previous port did.

#### What a changed emission stamp does

- It only feeds the precache marker `WarmVariant` [code] `vk_pipeline_cache.cpp:2066-2081`. The precache runs only
  with `precache_shaders` Always, Ask-and-agreed, or a per-game request [code] `src/video_core/shader_warm/shader_warm_builder.h:120-124`,
  `src/lichii/main_window.cpp:5466-5474`. The user has `precache_shaders=0` (Off, global; per game `use_global=true`)
  and no request file next to `warm-compute.bin`, so nothing runs. `WarmBuilderVersion` 3 → 4 (#2331)
  [code] `src/video_core/shader_warm/warm_records.h:28` is read by `WarmFilesStale` only on that same path
  (`main_window.cpp:5476`); the existing `warm-compute.count` ("4794 69478628 3") would be rebuilt only if a precache
  is asked for.
- SPIR-V that actually changes for OoT: only #2421's FragDepth shaders (if any) [code, see above]. Those are compiled
  again by MoltenVK (new Metal library); their Lichii keys stay.

#### Version constants

- `VulkanPipelineCacheVersion = 54`, compatible `{53, 52}` [code] `src/video_core/pipeline_cache_files.h:30-35`: not
  changed in the range (`pipeline_cache_files.h` is not in the diff). The file stays `vulkan_pipelines.fork-v54.bin`.
- `WarmCacheVersion = VulkanPipelineCacheVersion` [code] `warm_records.h:22`: unchanged.
- Shader cache v2 file format: `AppendToLog` gained an optional out-parameter only (#2349)
  [code] `src/video_core/shader_cache_v2/cache_file.cpp:114-182`; no format or version change.

#### The MoltenVK cache id (TRACKER row 21)

- Lichii's handling of the stored Vulkan pipeline file is unchanged apart from a new `vulkan_pipeline_cache_restored`
  flag and a `bool` result from `SerializeVulkanPipelineCache` [code] `vk_pipeline_cache.cpp:3857-3912, 3926, 3974-3976`.
  The driver still decides whether the blob is accepted (`vkCreatePipelineCache` with the file's data; a rejected blob
  starts empty) [code] `vk_pipeline_cache.cpp:3974-3985`. So MoltenVK's `pipelineCacheUUID` from `versions.lock`
  keeps the file valid across the rebase as long as the MoltenVK library is the pinned one.
- New: when the pipeline file was not restored, the precache progress file is deleted
  [code] `vk_pipeline_cache.cpp:1366-1372`; with precache Off there is none.

## Appendix C: CPU, core, kernel, services, loader, frontend, debugger

File:line references are in the new tree (`148dd9c3c4`, worktree `up-new`) unless marked old (`d2ca32974d`, `up-old`).
"Us" means: macOS arm64, Dynarmic, multicore, OoT `0400486024DEC000` booted from one `.nup` file (`roots.py`, `find_game`;
`dump/... [0400486024DEC000][v131072].nup`), FPS Unlock / Max Resolution / Dynamic FPS add-ons disabled, `fps_limit=0`,
speed limit on at 100 %, `cpu_backend=0` with `\default=true`.

### The finding that matters most: #2263 drops our switches file

**#2263 `36402a7b62` (switches file moved to bundle Resources).** Inside an `.app`, Lichii now reads
`Contents/Resources/nx2_switches.txt` and no longer reads `Contents/MacOS/nx2_switches.txt` **[code]**
`src/lichii/nx2_switches.h:84-92` (the `MacOS`/`Contents`/`.app` test swaps the folder; the old code read
`exe_dir / "nx2_switches.txt"`, old `nx2_switches.h:69`). The executable path is now taken from `_NSGetExecutablePath`
and canonicalised (`nx2_switches.h:65-74`), so starting `Contents/MacOS/lichii` directly (the harness, `engine.py`'s `_one_run`)
or through a symlink also lands on Resources. CMake now ships `dist/nx2_switches.txt` as a bundle resource and deletes
any `nx2_switches.txt` next to the binary at build time (`src/lichii/CMakeLists.txt:269-281`).

`oot26-on-mac/build.sh:127` still writes Lichii's file plus our append (`EDEN_NX2_SHARED_JIT_CACHE=512`) to
`$app/Contents/MacOS/nx2_switches.txt`. After a rebase that file is ignored: Lichii's own defaults
(`EDEN_NX2_SPLIT=2`, `EDEN_NX2_FENCE_BATCH=1`, unchanged in `dist/nx2_switches.txt`) still arrive through
Resources (if the build places the resource, see below), but **the shared JIT cache silently goes back to six private
128 MiB caches**, which TRACKER row 18 measured as hitched walks 3 of 3, p95 46–51 ms, +3 GB memory. **[code]**
The user-level file `~/.config/lichii/nx2_switches.txt` is still read after the bundle file (`nx2_switches.h:117-124`;
it does not exist now). The installed app today has `Contents/MacOS/nx2_switches.txt` and no Resources copy.

- Fix (not done): `build.sh` writes to `Contents/Resources/nx2_switches.txt` (and keeps the codesign after it).
  Whether `build.sh app` produces a bundle where CMake's `MACOSX_PACKAGE_LOCATION Resources` file lands is
  **[needs run]**: build, then `ls lichii.app/Contents/Resources/nx2_switches.txt`; boot and check the log for the
  shared-cache line / the harness's JIT stats (blocks compiled per load 0.60 M shared vs 2.2 M private).
- `EDEN_DKB_GPU_SITES` was added to the file allowlist (#1811, `nx2_switches.h:109`); `P60_*` and `MVK_*` names are
  still not accepted from the file (they never were) — they must stay in the launch environment.

### CPU backend

**#2246 `523e50487e` (default to Dynarmic on ARM64).** Removes the `HAS_NCE ? Nce : Dynarmic` global default. On
macOS `HAS_NCE` is never defined (`CMakeLists.txt:337-340`: arm64 **and** Android/Linux only, same in old tree), so the
default was already Dynarmic for us; value 0 = `Dynarmic` before and after (`settings_enums.h:141-145`). No change.
**[code]** `settings.h:260-271`.

**#2254 `1ed27ddeff` (opt-in Hypervisor on Apple Silicon).** Defines `HAS_HYPERVISOR` and
`HAS_NATIVE_PAGE_PROTECTION` on every Darwin arm64 build (`CMakeLists.txt:342-349`), adds `CpuBackend::Hypervisor`
(index 2) and makes it the *upper bound* of the setting, not the default (`settings.h:263-264`). With
`cpu_backend=Dynarmic`:
- `Memory::Impl::SetCurrentPageTable` creates no VM (`memory.cpp:72-89`, requires `cpu_backend == Hypervisor`), so
  `hv_vm` and `nce_pages` stay null; every new branch in `MapMemoryRegion`/`UnmapRegion`/`ProtectRegion`/
  `RasterizerMarkRegionCached`/`RasterizerArmReadTraps` is skipped (`memory.cpp:107-190, 593, 714`), cost one null
  test (and a deferred `unique_lock` construction) per call. **[code]**
- `core.cpp:586-599, 630-633`, `cpu_manager.cpp:26-50`, `k_process.cpp:184,329,435,1327-1350`, `kernel.cpp:151`:
  all gated on `GetHypervisor()` non-null. `SetApplicationProcess` now runs before `ReadProgramId` (`core.cpp:585`),
  order only. **[code]**
- **One change that runs, with no effect here:** `ConvertToMemoryPermission` (`k_page_table_base.cpp:114-136`) now strips non-user bits, returns no access for `NotMapped`, and passes `Execute` for user-executable pages under `HAS_HYPERVISOR`, which is now defined on Darwin arm64. On this Mac fastmem runs the 16 KiB-host-page path (pinned log: "Fastmem maps 0x4000 byte host pages whose guest pages are contiguous"). `Map` stores the bits in `page_states` and returns before the `mmap` that would add `PROT_EXEC` (`host_memory.cpp:804-816`), and `ProtectionFlags`/`Protect` add `PROT_EXEC` only under `HAS_NCE` (`host_memory.cpp:878-884, 948-962`). `ResolveHostPage` ANDs the four guest pages' bits, so mixed exec and non-exec pages cannot split a host page either. `NotMapped` never comes with user bits (IPC locks clear them through `IpcLockChangeMask`, `k_memory_block.h:172, 636-642`), so the result is the same. **[code]** No change for a Dynarmic run. (This corrects an earlier draft that flagged a `PROT_EXEC` mmap risk.)
- Our patch 0001 (PR #1970) adds its own `HAS_HVF` / `CpuBackend::Hvf` with the same index and the same settings
  hunk (`patches/lichii/0001…:291-318`), plus `src/core/memory.cpp`, `k_process.cpp`, `physical_core.cpp`,
  `configure_cpu.cpp`, `shared_translation.cpp` — all files #2254 rewrote. The rebase will conflict there; two
  Hypervisor backends are redundant. The harness still sets `EDEN_NX2_HVF_CTL` (`engine.py`, `_one_run`), which only patch 0001
  reads. (Rebase work, not behaviour.)

**#2249 `6a60aef72f` (NCE on Linux).** Everything new is under `HAS_NCE` (Linux/Android) except refactors that are
identical on macOS: `PatchCollection` now keyed on `fastmem_base != 0` (always 0 without NCE,
`deconstructed_rom_directory.cpp` `constexpr u64 fastmem_base = 0`), `ResetVirtualMappings()` = the old
`Unmap(0, VirtualSize)` when not direct-mapped (`host_memory.cpp:1442-1453`, `kernel.cpp:160`), removal of
`AdjustMap` (only active when `virtual_base == nullptr`, NCE direct mapping), `ChooseVirtualBase` rewrite
(`#if defined(ARCHITECTURE_arm64) && !defined(__APPLE__)`, `host_memory.cpp:553`). No behaviour change for us.
**[code]**

**#2315 `f80824016c` (inline A64 guest counter).** All new code is `#if defined(ARCHITECTURE_x86_64)` and opt-in
(`EDEN_NX2_JIT_INLINE_CNTPCT=1`): `core.cpp:415-418`, `core_timing.cpp:47-79`, `arm_dynarmic_64.cpp:404-414`, x64
emitter. On arm64 `GetCNTPCT` only moved the `EDEN_NX2_CNTPCT_PAUSE` read into a static helper (`arm_dynarmic_64.cpp:
289-312`), same behaviour; `GetClockTicks` reads `cpu_clock`/`sync_core_speed` into locals first, same result.
No change for us. **[code]** Rebase note: it edits `arm_dynarmic_64.cpp` `MakeJit` and `A64/config.h` next to where
patch 0007 (shared code cache) works.

**#2248 `32235d9428` (x64 fastmem fault counts).** Adds `fastmem_faults` to dynarmic's `JitStats` (x64 only fills it)
and two thread-stats fields; reported only when thread stats are on, and the x64 line is `#if x86_64`
(`nx2_thread_stats.cpp:249-255`). arm64 behaviour unchanged; the struct layout change touches `A64/config.h:212-228`,
again next to patch 0007. **[code]**

**#2507 `148dd9c3c4`.** Test-only (`src/tests/core/jit_codegen_options.cpp`). **[code]**

### Core timing, kernel, services

**#2252 `0ed545cef8` (drop due events whose owner expired).** In `AdvanceEvents`, a due event whose type `weak_ptr`
expired is now popped (`core_timing.cpp:451-454`); before it stayed at the heap top and the loop spun on it. Always
on; only reachable when an event type is destroyed with an event still queued (session close, shutdown). Can only
remove a stall. **[code]**

**#2327 `3e124c2ee5` (Xenoblade 2 alias space).** 128 GiB alias region only for `0x0400E95004038001`
(`k_address_space_info.cpp`); OoT passes its own id and gets the old size. **[code]**

**#2250 `fd5437067d` (wake host waiters when a service registers).** `WaitForService` on host threads (audio, vi)
waited in 100 ms polls; it now waits on the condition variable that `RegisterService` notifies (`sm.cpp:51,58`).
Always on; can shorten boot by up to 100 ms per host-side service wait. **[code]**; the boot-time effect
**[needs run]** (boot-to-title time, inside the 2 s run-to-run noise).

**#2243 `efd7821542`.** Lambda capture renames in `services.cpp`. No change. **[code]**

**#2502 `e7893bead9`.** Exit request sent once (`window_system.cpp`), stop-game re-entry guard in `main_window`.
Harness kills with SIGKILL, unaffected. **[code]**

**#2498 `63cde5321e`.** PNG decoding in Album (caps) restored. Only the Album applet. **[code]**

**#2148 `15f5adafea` (HOME Menu virtual forwarders).** ns/am/game-list changes for HOME Menu listing game-directory
titles. Our gamedirs are SDMC/UserNAND/…, and the harness boots the file directly; the game's own ns calls
(`ReadOnlyApplicationControlData`) now go through the refactor. Not expected to change OoT. **[code]** for scope;
**[needs run]** only implicitly (a normal boot).

**#2265 `68caf5add6`, #2245 `70aea39bd2`, #2217 `5b9507b964`, #2218 `20869bf77a`.** Profile folder scan ignores
non-user-ID folders (no longer deletes them), Ryujinx save linking, nextendo sign-in, shadowing. The save-data info
reader skips title folders whose names are not 16 hex digits instead of `stoull` throwing. Our save layout is
standard: no change. **[code]**

**#2292 `00b28d5fcd` (lone Joy-Con assignment mode).** Only when a single left/right Joy-Con is added
(`npad.cpp`). Our player 1 is a Pro-Controller-type virtual pad in handheld; debug-server input does not go through
this. **[code]**

**#2336 `613fb977da`, #2187 `09c0da38c8`.** Room/LDN proxy and local-redirect IPv6. Not used offline. **[code]**

#### Presentation and pacing in `nx2_gsv.h`

**#2178 `75832a4abb` (240 fps hold).** `UnpacedFpsCap` returns 240 only when the process is frame-rate-unlocked, not
paced and `fps_limit == 0` (`nx2_present_pacer.h:42-45`). `IsFrameRateUnlocked` is set only when an applied built-in
patch has `unlocks_frame_rate` (`patch_manager.cpp:1643-1645`, `nso.cpp:533`); FPS Unlock is disabled for our title,
and the speed limit (on, 100 %) paces us anyway (`nx2_gsv.h:2660-2668`). Inert for us. **[code]**

**#1640 `beaf9c350d` (release presented buffers through fences).** Default on, no switch, but the new path needs
`frames_ahead == 0` (`nx2_gsv.h:2165-2169`). For OoT `frames_ahead` is forced to 1 when `EDEN_NX2_FRAMES_AHEAD` is
unset (`nx2_gsv.h:2117-2119`), so `queueable` is false and every present takes `PaceToVblank(pacing)` — the old
blocking sleep with the same pacer, interval and catch-up (`nx2_gsv.h:2699-2730`). What changed on our path:
`PresentInterval` (frame-rate word, MKW/FPS-limit logic, `g_nx2_guest_frame_interval_ns`) now runs before the
composite request instead of after it, and `Pacer.Advance(now)` still takes `now` after the composite, so deadlines
are unchanged; the composite request carries an empty `std::function` through `DueComposites` (`due_composites.h`,
`gpu.cpp:430-490`). Reply words 2-5 stay zero. No pacing change for OoT. **[code]** With `EDEN_NX2_FRAMES_AHEAD=0`
(we do not set it) the fence-release path would apply. Rebase note: patch 0005's `P60_RUN_AHEAD` hunk sits in the
`gpu_behind` block that #2288 also edited (`nx2_gsv.h:2141-2153`) — textual conflict.

**#2288 `75c3f06364` (Duskbloods frame ahead).** Gated on `0x0400D1D02399A000`; for OoT the only change is the
`WaitForFrame(..., duskbloods_auto_ahead=false)` argument, identical to the old default. **[code]**
`nx2_gsv.h:2120-2125, 2152`.

**#2304 `2ba129f19c` (page-aligned format-2 window images).** `Nx2CalculateNativeImageRequirements` now also gives
`alignment = 0x1000` when `preference[7] == 2` (was only `== 1`) (`nx2_image_layout.h:67-77`). If OoT's window
images use the variant-2 block format, their reported alignment drops to 4 KiB, which moves where the game places
them in its memory pool. Whether OoT sends `preference[7] == 2` is **[needs run]**: boot with the present log and
compare image addresses (`nx2:vi2 229 present` lines give the image ids; a debug log of the image layout call), or
compare a screenshot/frame time — a wrong alignment would show as a broken first frame.

#### nvdrv, audio, memory

**#2293 `5c6afafb7a`.** GPFIFO submit logging at Debug, returns early when Debug is off for `Service_NVDRV`
(`nvhost_gpu.cpp` `LogGPFIFOSubmit`). One level check per submit. **[code]**

**#2312 `46c3ee5010`.** GPFIFO submits up to 512 entries use a `small_vector` and default-init instead of heap
vectors (`ioctl_serialization.h`, `nvhost_gpu.cpp`). Always on for nvdrv GPFIFO submits; a micro-saving on the
submitting guest thread if OoT submits through nvdrv (NX2 titles mostly submit through nx2 services). **[code]**;
size of effect **[needs run]** (not separable from noise; skip).

**#2299 `031c8a83e3`, #2367 `b198feba34`.** sysmix `Purge` now also accepts output streams (Xenoblade DE); hwacod
trace behind `EDEN_NX2_HWACOD_TRACE`. Only if OoT purges an output stream, where it used to get 2153-0002.
**[code]**; audio is muted in our config.

**#2151 `528dae4bc0`.** Unmapped-write log throttled to the first 1000, then 1 in 100,000 (`memory.cpp:943-946`).
Log volume only. **[code]**

**#2173 `18bfa2a997`, core part.** Every guest CPU write that reaches `HandleRasterizerWrite` (writes to pages the GPU
caches watch: Dynarmic's slow path for protected fastmem pages) now does `BeginMemoryChange` (an atomic add plus a
`seq_cst` fence) and `EndRasterizerWrite` (relaxed load/store, atomic sub) (`memory.cpp:449-516, 839`,
`nx2_fast_draw.h`); every `UpdatePagesCachedCountNoLock` call does the same pair (`device_memory_manager.inc:828-893`).
Always on (fast draws are always enabled, `nx2_fast_draw.h:77-81`). On the GPU side, inline constant-buffer
writes now `memcmp` the data against guest memory and leave unchanged ones out of the fast-draw delta
(`maxwell_3d.cpp:1264-1275`). For OoT this can change how many draws take the delta path (faster) and adds a fence
per trapped write (slower). Size and sign **[needs run]**: Kokiri Forest walk/standing A/B, same build ± this commit
not separable by switch; read frame time and the fast-draw stats if the debug server exposes them.

### Loader and NUP (we boot one `.nup`)

**#2329 `5929f95d7d`, #2332 `6edc1cc679`, #2340 `31b3ac2112`, #2362 `784309c56f`, #2328 `a1bfa53c4a`, #2326
`67f10287eb`, #2338 `be934445a4`.**
- Program choice: `AppLoader_NUP` and `FindSwitch2Program` now call `NupContainer::SelectProgram`
  (`nup_container.cpp:890-960`, `nup.cpp:120-135`, `core.cpp` `FindSwitch2Program`). For a base+update pair where
  both NPDMs are Switch 2 with the same id, it picks the update's ExeFS and the same program id as before; it adds a
  check that the ExeFS has `main` and `main.npdm` (`IsDirectoryExeFS`) and refuses an update whose NPDM id differs
  from the base's (`:952-954`). Expected unchanged for OoT. **[code]**; the boot itself confirms **[needs run]**.
- Control data: the NUP parser now keeps a raw `control.nacp` from the package metadata (`MetaNacp`,
  `nup_container.cpp:800-803`); when present, `BuildNacp` returns it instead of the NACP synthesized from title name
  and publisher (`nup.cpp:57-63, 196`). If our dump carries one (it depends on the tool that packed it; #2338 makes
  Lichii's own packer keep it), the game now sees its real NACP: real `supported_languages` (desired-language choice,
  `application_functions.cpp`, #2329), save sizes, startup user account. With `language_index=1` (US English) and
  OoT shipping English no change of language is expected. **[needs run]**: boot, check the log's title/version line and
  that the game starts in English with the same save; a profile selector at boot would mean the startup-user field
  changed.
- Upgrade packs (#2328) only when the NUP has an add-on package and a Switch 2 NPDM (`nup.cpp:174-181, 293-302`);
  `program1/romfs` layering only for an update with id `0x01…` and no base ExeFS (`nup_container.cpp:909-921`).
  Neither applies to a base+update OoT NUP. **[code]**
- #2326/#2338: Add-Ons dialog listing and the NUP writer. No boot effect. **[code]**

**#2284 `d4704e7ab9`.** `System` starts with an empty `ContentProviderUnion` instead of null (`core.cpp`); the
frontend replaces it. No change. **[code]**

**#2420 `4ba3257f24` (vfs).** Besides Windows handle closing, the POSIX path changed too: `RealVfsFilesystem` now
renames a cached file's entry to its new path and reopens it there, detaches references on create/delete, and maps
`remove` errors to specific results (`vfs_real.cpp:180-260`). Always on for every guest file create/rename/delete
(save data commits, autosave on leaving an area). **[needs run]**: save in game, leave an area (autosave into
`slot_00`), quit, reload the save.

### Frontend and config

**#1972 `0cdca5f111`.** Config save `fsync`s the temp file and its folder before/after rename (`config.cpp`,
`#ifndef _WIN32`). A few ms on quit. **[code]**

**#2344 `7e7bd04b4c`, #2405 `de5ae0d8ed`, #2342 `7e2316d429`, #2334 `4dfc0585ee`.**
- Per-game `precache_shaders=Always` is written to `custom/<id>.ini` only when the user runs "Precompile All Shaders"
  for that game (`Config::SaveGameValue`, `config.cpp`); nothing on first launch. **[code]**
- New keys written to `qt-config.ini` on the first quit: `mod_store_api_url` (`uisettings.h`, default
  `https://lichii-api.zortos.me`, `\default=true` written empty) and `last_seen_release` (replaces
  `whats_new_version`/`show_whats_new`, which are no longer read). `apply-settings.py --check` compares only the keys
  in `settings.txt`, so it is unaffected; the harness master copy (`qt-config.ini.harness-master`) will differ by these
  keys after the first quit. **[code]**
- What's New at launch: shown only if the build tag parses as `build-N`, differs from `last_seen_release`, and no
  content is being launched (`whats_new_dialog.cpp:112-131`); the harness passes the game path (`engine.py`, `_one_run`), so
  `launching_content` is true and nothing is shown; even when shown it is a non-modal `show()` deferred until no boot
  is running (`main_window.cpp:5093-5132`). It cannot block a harness boot. **[code]**
- Mod Store: the network fetch is from the Mod Store dialog; not opened by the harness. **[code]** (startup fetch not
  found in `main_window.cpp`'s startup path).

**#2256 `8e7348b260` (log lock).** Outside Windows each log holds `eden_log.txt.lock` (`logging.cpp:389`); a second
concurrent Lichii writes `eden_log_2.txt`…`_8` instead of moving the first's log. With one emulator at a time the
harness keeps reading `data/log/eden_log.txt` (`roots.py`, `Home`) and `log_tail` reads the ring. A SIGKILLed Lichii's lock is
released by the OS. **[code]**

**#1971, #2283, #1841, #2282, #2346, #2176, #2177, #2361.** Play-time save only from the instance that changed it;
key-manager test hooks; null-memcpy guards; `UniqueFunction` ownership; Windows HDR/minidump/fastmem. No effect on
us. **[code]**

### Debug server (harness)

`git diff d2ca32974d 148dd9c3c4 -- src/core/debugger/` is one addition: tool `render_follower` (#2425,
`nx2_debug_tools.cpp:580-588, 790`), which throws unless `EDEN_NX2_RENDER_FOLLOWER=1`. No tool removed or renamed.
Every tool the harness calls still exists with an unchanged handler: `input` (`:794`), `input_sequence`,
`read_memory`, `search_memory`, `screenshot`, `capture_frame`, `log_tail`, `speed_limit`, `status`. **[code]**
Patch 0006's `jit_clear` must be re-applied. Input reaches HID through the same path (only `npad.cpp`'s lone-Joy-Con
hunk changed under `src/hid_core`). **[code]**


### Runs that would settle the open points

1. **Switches file** (highest): build, check `Contents/Resources/nx2_switches.txt` content; boot via the harness and
   confirm the shared cache is on (JIT stats / log). Without a `build.sh` change, expect private caches.
2. One boot to in-game on the real `.nup`: same program id and title in the log
   (#2329/#2332), English text and no profile prompt (raw NACP).
3. Save, leave an area, reload (#2420 vfs rename path).
4. Kokiri Forest walk/standing A/B against the current pin, three runs each: #2173's write fence and delta skip,
   #2304 if it applies.
