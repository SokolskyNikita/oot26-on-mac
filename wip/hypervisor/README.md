# Hypervisor CPU backend: unfinished work

The owner stopped this thread on 2026-11-23. It is kept as the record of the work.

Everything that survives of the work on Lichii's Hypervisor.framework CPU backend, collected so it can be resumed.
Paths are relative to the `oot26-on-mac` root unless they start with `/`. Every claim is tagged:
**[measured]** (from a harness run), **[code]** (read from the source), **[suspected]** (a hypothesis nobody has
tested yet).

**State in one paragraph.** The backend runs the game's ARM code natively and, with the patches here, is faster
than the JIT at the Kokiri Forest spawn and has no walk hitch [measured]. The render race that broke the picture
(dark band, missing HUD) is found and fixed [measured]. About one Hypervisor boot in twelve still comes up with a
corrupted picture [measured]. A cause is suspected and a fix is written (`EDEN_NX2_HVF_INTERPRET_READS=1`), but
that fix has booted once (2026-11-19: one 1,800-frame walk, picture clean, no cost seen) and has not been tested
against the corruption. Do not make Hypervisor the default until section 5 is settled. The corrupt JIT boots of
KNOWN-ISSUES KI-29 (a lightmap atlas whose guest memory is overwritten around area load) give the same picture, so
the Hypervisor boots may be that fault and not the read path.

## 1. What the Hypervisor backend is, and why it matters

- **What it is [code].** Upstream Lichii PR #1970 (HyperCed) adds `cpu_backend = Hvf` (value `2` in
  `qt-config.ini`). It runs the guest's AArch64 code directly on the Mac's CPU inside a Hypervisor.framework VM.
  It replaces only the JIT (dynarmic) for game code; GPU emulation, services and everything else are unchanged.
  This backend was compiled into the builds pinned until 2026-12-15, which carried the whole PR; the pinned build
  since then takes only the PR's mesh and wall clock parts (`patches/lichii/0001-…`) and not this backend.
  Upstream has its own backend (Lichii #2254), which also takes `cpu_backend=2` and is in the pinned base; it hangs
  every boot (section 9).
- **How it meets the GPU's memory tracking [code].** Pages the GPU holds a copy of are write-protected (and
  read-protected under reactive flushing). A guest store to such a page traps out of the VM; the fault handler
  (`ArmHvf::HandleDataAbort`, `src/core/arm/hvf/arm_hvf.cpp`) runs that one instruction in software
  (`InterpretAccess`) so the GPU caches hear about the write.
- **Why it matters [measured].** Kokiri Forest spawn, 300-frame walk and stand, two runs each, MoltenVK with PR
  2901 and the mesh cull-mode fix (sha1 `17f76f69f2`), load average 6 to 12 (other sessions' builds), batch
  `tools/harness/runs/ab-20261118-000958`. Both apps predate the shared JIT code cache of the pinned build.

  | | Walk p50 / p95 / max (ms) | Frames > 50 ms in the walk | Stand p50 / p95 (ms) | Spawn after |
  | --- | --- | --- | --- | --- |
  | JIT (`build/release`, unpatched) | 22.9 / 45.5 / 653 and 21.8 / 44.0 / 452 | 11 and 14 | 18.9 / 25.4 and 18.2 / 24.1 | 44.2 s |
  | Hypervisor, `03-hvf-final.patch` defaults | 17.5 / 19.7 / 34 and 18.0 / 20.5 / 27 | 0 and 0 | 16.7 / 17.7 and 16.7 / 17.8 | 20.0 s |

  The JIT's 450-650 ms walk frame is its code-cache flush; Hypervisor has none. The pinned build's shared JIT cache
  (512 MiB) reduces the JIT's hitch (its own validation: walk p95 28-30 ms, worst 51-60 ms). Against the pinned
  build (2026-11-19, 1,800-frame walk, run `ab-20261119-144645`): Hypervisor 19.2-19.6 / 22.9-23.5 ms p50 / p95
  and p99 26.5-27.0 ms, the JIT 20.0 / 23.7 ms and p99 28-31 ms; loads in about 20 s against 39 s. Table in
  [wip/walk-tail](../walk-tail/README.md).

## 2. The render race (fixed)

**Symptom [measured, by eye]:** with Hypervisor, a dark band and a missing HUD in motion; the watches panel jumping.

**Mechanism [code, then measured].** Caching a region (`RasterizerMarkRegionCached(cached = true)` in
`src/core/memory.cpp`) was two steps on the GPU thread: (1) protect the region, kicking every vCPU out to flush
its TLB, then (2) mark each page `RasterizerCachedMemory`. The Hypervisor fault handler treats a page that is
protected but not marked as a leftover protection and gives it back read and write. A store that faults between
(1) and (2) therefore made the page writable just before it became cached; every later write to it went unseen by
the GPU until the page left the cache. The JIT does not have this: its slow path writes the bytes and leaves the
protection, so the next write faults again and finds the page marked.

**Evidence [measured]** (`tools/harness/runs/ab-20261117-203916`, load 50-85 so no frame times):

| Build | Race warnings in about 2.5 min | Write faults not interpreted |
| --- | --- | --- |
| patch 01 (log only) | 25 (22 writes, 3 reads; four store sites) | 1-5 a second |
| patches 01 + 02 (mark before protect) | 0 | 0-1 a second |

**The fix, in `patches/03-hvf-final.patch` [code]:** pages are marked before they are protected
(`Memory::Impl::ProtectForCaching`), and after the handler restores a page's kernel permissions it calls
`Memory::ReprotectIfCached`, so every interleaving of the two threads ends with a cached page protected. The log
line "became GPU-cached while its protection was being lifted" counts the re-protections; it did not fire in about
40 boots [measured]. The JIT is unaffected in frame time by mark-before-protect [measured, one run].

**The race step by step [code].** The GPU side holds its own range lock (`counter_guard`) while it caches a region;
the CPU fault handler does not take it. The handler's branch for a page that is protected but not marked
(`arm_hvf.cpp:612`) exists for a real case, a read trap disarmed just after its page left the cache, and a write
fault between steps (1) and (2) takes the same branch:

| Step | GPU thread | vCPU |
| --- | --- | --- |
| 1 | Protects the region; kicks the vCPU out to flush its TLB | In the middle of a `memset` or `memcpy` over that region |
| 2 | Still waiting for the other vCPUs to flush | Re-enters, the next store faults |
| 3 | | Handler: page is protected, type is still plain memory, so it makes the page writable again |
| 4 | Marks the page as cached | Keeps writing, with no faults |

The window is not narrow: step 1 throws every vCPU out of the guest, and the vCPU that was writing the region is
the one most likely to fault on it straight after. A buffer the game rewrites every frame then keeps its old
contents on the GPU side, which fits a HUD that goes missing and a band that stays dark.

**What the logs said before patch 01 [measured]** (run `ab-20261117-160732`, `hvf-stats`, exit counters every
10 s): in each period a few write faults were neither interpreted nor turned into an invalidation.

| Period | Write faults / s | Interpreted / s | Difference / s |
| --- | --- | --- | --- |
| 3 | 375,629 | 375,627 | 2 |
| 4 | 386,005 | 386,003 | 2 |
| 5 | 382,260 | 382,257 | 3 |
| 6 | 383,442 | 383,441 | 1 |
| 7 | 393,943 | 393,942 | 1 |

The rates are whole numbers per second over 10 s, so a difference of 1 to 3 is roughly 10 to 35 faults a period.
The log has no backend error, which an access to unmapped memory would print, so the branch fired a few times a
second. The counters cannot tell the leftover case from the race; patch 01 can. With it, the 25 warnings came from
four store sites: `0x873ffdec` (9), `0x81d36f98` (6), `0x873fff00` (3) and `0x81d36ec4` (3), with `main` at
`0x80a66000`. A narrower race is left with patch 02 alone (the handler reads the type of a page with a real
leftover protection just before the GPU thread caches it); 03's re-protect closes it.

**Store interpreter cleared [measured]:** `scripts/hvf-interp-test/` runs each instruction twice from the same
random registers and memory, once on the Mac's CPU and once through the interpreter, and compares registers and
memory. The general loads and stores run through the emulator's own built object (`interpreter_visitor.cpp.o`);
`DC ZVA` and the single-element `ST1`/`LD1` sit inside `arm_hvf.cpp` between Hypervisor.framework calls, so the
test runs a copy of that code. 8 million random instructions (seeds 3 and 4), 0 mismatches in the 1.26 million that
were compared (890,463 general loads/stores, 110,419 single-element `ST1`/`LD1`, 262,577 `DC ZVA`); most random
encodings are not accesses the interpreter takes, or point outside the test memory. Thin coverage: `STLR`/`LDAR`
about 50, literal loads none. Two kinds of instruction are run by the interpreter but fault on a real CPU, and
compiled game code contains neither: a load or store that writes back into its own base register, and an
acquire/release access at a misaligned address.

**Also read and found sound [code].** TLB shootdown (`hvf_vm.cpp`, `RunThread`): a page that loses access is
flushed on every vCPU before `Protect` returns; the generation counter and the `in_guest` flag cover a vCPU entering
the guest while the flush is requested. Interpreted stores reach `WriteToRasterizer` through `WriteBlock` and
`ZeroBlock`, the same function the JIT's slow path reaches through `Write<T>`.

## 3. Loop runner and tuning

**Why [measured]:** plain Hypervisor took about 380,000 write traps a second (the game's `memset`/`memcpy` loops
over GPU-cached pages) and was 3-5 ms a frame slower than the JIT.

**What the switches do [code]** (from `patches/experiments/hvf-experiments-2026-11-17.patch`, folded into 03):

- `EDEN_NX2_HVF_LOOP=N`, loop runner: after a trapped store, keep interpreting the following instructions (loads,
  stores, add/subtract, compare, branches) up to N, or until one it does not handle. 03 makes 256 the default.
- `EDEN_NX2_HVF_BURST=N`: the same for consecutive loads and stores only.
- `EDEN_NX2_HVF_DIRTY_ONLY`: write back only changed registers after interpreting. 03 makes it on by default.
- Also in the patch: `EDEN_NX2_HVF_STATS` (exit counters every 10 s), `_CTL`, `_SITES`, `_RAW_COUNTER`.

**First speed runs [measured]** (run `ab-20261117-204540`, one run each, Kokiri Forest spawn, load average 9 to
16; ms):

| Run | Backend and switches | Walk p50 / p95 / max | Stand p50 / p95 / max | Spawn after |
| --- | --- | --- | --- | --- |
| `hvffast-jit` | JIT, unpatched | 22.4 / 43.1 / 650 | 18.4 / 24.8 / 50.1 | 42.9 s |
| `hvffast-jit-fix` | JIT, render fix | 21.6 / 34.4 / 124 | 18.0 / 22.6 / 43.1 | 78.3 s |
| `hvffast-plain` | Hypervisor, render fix | 25.7 / 28.8 / 32.2 | 24.2 / 28.9 / 40.2 | 18.8 s |
| `hvffast-loop` | Hypervisor, render fix, `EDEN_NX2_HVF_LOOP=256`, `EDEN_NX2_HVF_DIRTY_ONLY=1` | 17.5 / 19.4 / 21.7 | 16.7 / 18.1 / 20.0 | 19.8 s |
| `hvffast-burst` | Hypervisor, render fix, `EDEN_NX2_HVF_BURST=32`, `EDEN_NX2_HVF_DIRTY_ONLY=1` | 18.6 / 20.7 / 22.4 | 16.9 / 20.0 / 26.5 | 18.8 s |

**Tuning [measured]** (same batch and conditions as section 1, walk p50 ms, two runs):

| Configuration | Walk p50 | Stand p50 | Worst walk frame |
| --- | --- | --- | --- |
| Defaults (loop 256, dirty-only on) | 17.5 / 18.0 | 16.7 / 16.7 | 34 / 27 |
| Loop runner off | 23.4 / 23.9 | 21.6 / 22.4 | 29 / 44 |
| Loop 64 / 1024 / 4096 | 17.4-17.8 | 16.6-16.7 | 20-35 |
| Loop off, burst 32 | 17.8 / 17.3 | 16.6 / 16.5 | 24 / 34 |
| Dirty-only off | 17.5 / 17.4 | 16.6 / 16.6 | 29 / 21 |

The loop runner is worth about 6 ms a frame; its limit does not matter between 64 and 4096; burst 32 does as
well; dirty-only makes no measurable difference. With the loop runner write traps fall to about 120,000 a second,
all interpreted, and system calls (about 160,000 a second) are the largest source of exits. No run logged a
backend error, an invalid access or a store the interpreter could not handle.

## 4. The open corruption

**Seen [measured, by eye and by score]:** `fin-default-r2` (`tools/harness/runs/ab-20261118-000958`): rainbow
shards over the foliage. `shards-hvf-r9` (`tools/harness/runs/ab-20261118-002819`): the whole scene blown out
white and pink. Each was wrong for the whole run; neighbouring boots were clean; the logs match clean runs'.
Frame times of the corrupted runs are normal.

**How often [measured]:** every Kokiri run picture of 2026-11-17/18 scored with `tools/harness/picture_score.py`
`picture_metrics`: Hypervisor after the swap to the #2901 + cull-fix MoltenVK 2 of 26; JIT after the swap 0 of
15; Hypervisor before the swap 0 of 9 (too few to clear anything). The JIT half of the dedicated check
(`shards-jit`, 10 boots planned) stopped after one clean boot.

**The same picture elsewhere [measured, other write-up]:** the JIT with reactive flushing off
(`EDEN_NX2_NO_REACTIVE=1`, `research/emulator-options/README.md`: blown out, rainbow colours). Concurrent-compile
MoltenVK builds (own parallel load, #2905) also produced blown-out pictures on the JIT.

**Suspected cause [suspected, from code]:** under reactive flushing (the default) a GPU-cached page has no read
permission and read traps, which re-arm on a GPU write, are off (`Memory::Impl::ReadTrapsEnabled`). The JIT sends
every such read through its slow path. The Hypervisor handler's `!write` branch does one slow-path read and then
calls `GrantCachedPageRead`, making the page readable; nothing removes that permission while the page stays cached.
Later reads see the guest copy without asking the GPU, so reactive flushing stops working for that page after its
first read. Stale read-backs (exposure, culling results) would give these pictures, timing-dependent per boot.

**Fix not tested against the corruption [code, one boot]:** in 03, `EDEN_NX2_HVF_INTERPRET_READS=1` makes the
handler interpret every load from a GPU-cached page (when read traps are off) instead of opening the page, and adds
`read_interpreted` to the exit statistics. It is opt-in, so 03's default is the behaviour that was measured. An app
built from 03 booted three times in run `ab-20261119-144645` (two with defaults, one with the switch; a second boot
with the switch was cut off), all with clean pictures; four boots say nothing about a 1-in-12 rate.

**Also not excluded [suspected]:** the shared MoltenVK (corruption seen only after the #2901 + cull-fix swap), and
the loop runner's add/compare/branch emulation (read line by line, but only loads and stores were tested against
the CPU).

## 5. Remaining tests, in order

1. **Count the dangerous event.** Add a diagnostic that logs when the GPU writes into a page that
   `GrantCachedPageRead` opened (not written yet). Zero in every boot means the suspected cause is wrong.
2. **Force the fault.** Same spot, pictures compared: Hypervisor default; the JIT with `EDEN_NX2_NO_REACTIVE=1`
   (known bad reference); Hypervisor with `EDEN_NX2_HVF_INTERPRET_READS=1`.
3. **Cost of interpreting every read:** `specs/read-path.json` (6 boots, two with exit statistics).
4. **Only then repetition:** `specs/shards-rate.json`: 10 boots each of Hypervisor default, Hypervisor with the
   read fix, and the JIT on the same MoltenVK, every picture scored, `on_corrupt` capturing a GPU trace and a frame
   with buffers on any corrupted boot. Thirty clean boots alone give only about 92 % confidence at a 1-in-12 rate.
5. If the read path is cleared: test the MoltenVK (same boots on the pre-#2901 library) and extend
   `scripts/hvf-interp-test` to the loop runner's ALU and branch handling.
6. 5-minute walks (18,000 frames, 45 m leash), Kokiri Forest and Gerudo Valley, best Hypervisor against best JIT:
   `specs/walk5.json`. Never run.
7. ThinLTO Hypervisor (`scripts/build-final.sh build/release-lto hvf-final-lto`, after configuring that tree) against the best JIT, then against the current pinned
   build with the shared JIT cache; other maps including a map change.
8. Measure on an idle machine with several runs per setup (every Hypervisor number so far was taken at load 6-16).
9. Smaller open items: the JIT-with-fix run that booted in 52.8 s against 16.5 s (one run, never looked at);
   whether macOS keeps a vCPU's TLB entries when its thread changes core (the flush uses `TLBI VMALLE1`, local to
   the current core); upstream issues zortos293/Lichii #1380 / #1381 and PR #1367 never checked against this race;
   nothing reported upstream.

Smoke-test one boot of any rebuilt app before queueing a batch, and look at the recorded pictures: both
corruptions had clean logs.

## 6. What is here and which source it fits

The patches were made against the series pinned until 2026-11-19 (`8c0558a3d3` plus 8 patches); what follows
describes that source. They also apply to the series pinned from 2026-11-19 to 2026-12-15 (`d2ca32974d` plus 7
patches, the fork branch `oot26-on-mac-d2ca32974d` in `versions.lock`): all three pass `git apply --check`
(2026-11-19, not built). The three files the Hypervisor patches touch (`src/core/arm/hvf/arm_hvf.cpp`,
`src/core/memory.cpp`, `src/core/memory.h`) are byte-identical in every commit of that series from its 0001
(`a5ec919891`, the PR #1970 merge) to its head, and in the tree (HEAD `44532bbe15`) they were made against. The
pinned series on `4a95ffd493` has no `src/core/arm/hvf/` at all, so none of them applies to it; resuming this work
starts from the series on `d2ca32974d` (the app of that build is kept as `build/keep/gold-d2ca32974d-lichii.app`,
local).

| File | What | Applies to the series on `d2ca32974d` (its head and the two commits before) |
| --- | --- | --- |
| `patches/01-count-dropped-protection.patch` | Diagnostic: warn when the handler opens a page that is cached | Yes (`git apply --check`), alone or after the experiments patch |
| `patches/02-mark-before-protect.patch` | Mark pages before protecting them (made on top of 01; also applies alone) | Yes |
| `patches/03-hvf-final.patch` | The whole change against the pristine files: experiments + 01 + 02 + `ProtectForCaching` / `ReprotectIfCached`, loop 256 and dirty-only on by default, opt-in `EDEN_NX2_HVF_INTERPRET_READS` | Yes (498 lines, the same length as the one that built `app-hvf-final`) |
| `patches/experiments/hvf-experiments-2026-11-17.patch` (tracked, outside this folder) | Loop runner, burst, dirty-only, stats switches (only `arm_hvf.cpp`) | Yes. 03 contains all of it; do not apply both |
| `scripts/make-final.py OUTDIR` | Generates 03 from the pristine files of `build/src/lichii` + the experiments patch + 01 + 02 | Reproduces `patches/03-hvf-final.patch` byte for byte (checked 2026-11-19, with the files' times set to the ones in 03's headers) |
| `scripts/build-final.sh [BUILD [NAME]]` | Builds `build/hvf/app-NAME/lichii.app` from 03 by recompiling two `.cpp` files into a copy of a build tree's `libcore.a` and relinking; never touches the source or the build tree | Needs `build/src/lichii/BUILD/compile_commands.json` (default `build/release`, made by `./build.sh`) and the pinned app |
| `scripts/build-apps.sh` | Builds the race test apps (`build/hvf/app-hvfrace-base/-diag/-fix/-fast`) the same way | Same, `build/release` only |
| `tools/harness/picture_score.py` | Per-pixel persistence of white over a burst; `picture_metrics(png)`: `clipped_pct`, `vivid_pct`, `corrupt` (clipped > 15 % or vivid > 0.15 %) | Used by the harness on every run |
| `scripts/hvf-interp-test/` | Interpreter-vs-CPU differential test (`run.sh N SEED`; needs `LICHII=` a built tree) | Its copy of the `DC ZVA`/`ST1` code must track `arm_hvf.cpp` |
| `specs/*.json` | Harness specs: `hvfrace`, `hvffast`, `final-tune` (section 3 batch), `shards-rate`, `read-path`, `walk5`, `wall`, `kokiri-debug`, `resave` | Apps are `${REPO}/build/hvf/app-NAME/lichii.app` or, for the JIT reference that was `app-mvkp2901`, the pinned app `${REPO}/build/app/lichii.app` |

**Paths in the scripts and specs.** The scripts find the repository with `git rev-parse --show-toplevel` and use
this layout: the pinned Lichii source `build/src/lichii` (branch `gold`; `LICHII_SRC` for another tree) and its build
tree `build/src/lichii/build/release`, both made by `./build.sh`; the experiments patch
`patches/experiments/hvf-experiments-2026-11-17.patch`; patches 01-03 in `patches/` here. Test apps go to
`build/hvf/app-NAME/lichii.app`, work files to `build/hvf/work/` (ignored by git). Each test app is a copy of the
pinned app `build/app/lichii.app` with its own `lichii` binary, so it carries the pinned `libMoltenVK.dylib` (the
shader caches stay valid; a different library makes the next boot compile every shader again), the pinned
`nx2_switches.txt` (which turns on the shared JIT cache; the Hypervisor backend does not use the JIT for game code)
and the pinned Info.plist. Specs name apps as `${REPO}/…`, which the harness expands.

**With the pinned build on `4a95ffd493`** these defaults no longer fit: `./build.sh` makes `build/src/lichii` from
the new series, which has no PR #1970 backend, so `LICHII_SRC` must name a tree of the series on `d2ca32974d`; and
the pinned app carries a MoltenVK with another pipeline cache id (`41c2648c`) and keeps `nx2_switches.txt` in
`Contents/Resources/`, where the builds on `d2ca32974d` had it in `Contents/MacOS/`. The base app for test apps
would be the kept `build/keep/gold-d2ca32974d-lichii.app`; the scripts take `build/app/lichii.app` and have not been
changed for that.

**Running the scripts.** From the repository root, after `./build.sh`:

```bash
python3 wip/hypervisor/scripts/make-final.py /tmp/hvf-final   # optional check: diff /tmp/hvf-final/hvf-final.patch with patches/03
wip/hypervisor/scripts/build-final.sh                          # -> build/hvf/app-hvf-final/lichii.app
wip/hypervisor/scripts/build-apps.sh                           # -> build/hvf/app-hvfrace-{base,diag,fix,fast}/lichii.app
wip/hypervisor/scripts/hvf-interp-test/run.sh 100000 1         # interpreter vs CPU; no emulator needed
```

`build-final.sh` runs `make-final.py` into `build/hvf/work/final` when that folder has no patched files yet; delete
it after changing `make-final.py` or its inputs. Then the specs, each under the emulator lock. Boot a new app once
first and look at its pictures (both corruptions had clean logs):

```bash
cd tools/harness
./harness.py run ../../wip/hypervisor/specs/read-path.json      # cost of EDEN_NX2_HVF_INTERPRET_READS (app-hvf-final)
./harness.py run ../../wip/hypervisor/specs/shards-rate.json    # corruption rate, 3 x 10 boots (app-hvf-final, the pinned app)
./harness.py run ../../wip/hypervisor/specs/final-tune.json     # the section 3 tuning batch (app-hvfrace-base, app-hvf-final)
./harness.py run ../../wip/hypervisor/specs/hvfrace.json        # the race, logged and fixed (build-apps.sh's apps)
./harness.py run ../../wip/hypervisor/specs/hvffast.json        # the speed switches (build-apps.sh's apps)
./harness.py run ../../wip/hypervisor/specs/wall.json           # bursts at the cave wall (build-apps.sh's apps, app-hvfrace-ltojit)
./harness.py run ../../wip/hypervisor/specs/kokiri-debug.json   # cave-wall bursts under several switches, on the pinned app
./harness.py run ../../wip/hypervisor/specs/walk5.json          # 5-minute walks (app-hvf-final-lto, app-hvfrace-ltojit)
./harness.py run ../../wip/hypervisor/specs/resave.json         # load the forest save and hold; ./harness.py release to go on
```

`app-hvf-final-lto` needs a ThinLTO build tree (`scripts/build-final.sh build/release-lto hvf-final-lto`), and
`app-hvfrace-ltojit` is that tree's own JIT app copied to `build/hvf/app-hvfrace-ltojit/` with the pinned
`libMoltenVK.dylib`. `./build.sh` makes neither, so `wall.json`'s last run and `walk5.json` need such a tree
configured by hand first. `walk5.json` also needs a Gerudo Valley save (`GerudoValley_Child`).

**Harness options** this work uses, in `tools/harness/` (`runplan.py`, `engine.py`, `measure.py`) and documented in
its README: `build_wait: false` (do not wait for builds), `resave: true` (Plus, R, A, Up, A, B
right after the load), `"hold": true` / `hold_max_s` (hold the game for manual debug-server calls), `walk_shots`
(screenshot per walk chunk; changes the walk, do not combine with an end burst), `stand_frames`, `at_end` (steps
from `tools/speckcheck/speckhunt.py`), `leash_m` (turn round when that far from the start, for long walks; never
run), and for every run a `picture` score in `result.json` plus `on_corrupt` steps that run only on a corrupted
boot (`on_corrupt` has never triggered; the score rated the two smoke runs of 2026-11-19 clean). Each option is off
unless a spec sets it. `measure.py` imports `picture_score` from its own folder and `speckhunt` / `whitecount` from
`tools/speckcheck/`.

## 7. Built apps and run data on disk

| Item | State |
| --- | --- |
| Apps | None on disk: `build/hvf/` does not exist. `scripts/build-final.sh` and `scripts/build-apps.sh` rebuild them. The `app-hvf-final` of run `ab-20261119-144645` was the one `build-final.sh` makes (`build/hvf/app-hvf-final`) |
| Source trees | No tree under `build/` carries any of these changes |
| Run folders in `tools/harness/runs/` | `ab-20261117-160732` (`hvf-r1`, `hvf-r2`, `hvf-stats`), `-203916` (`hvfrace-diag`, `hvfrace-fix`), `-204540` (`hvffast-*`, 6 runs), `ab-20261118-000511` (`fin-smoke`), `-000958` (17 `fin-*` runs), `-002819` (`shards-hvf-r1`…`r10`, `shards-jit-r1`, an incomplete `shards-jit-r2`), `ab-20261119-144645` (`hv-default-1/2`, `hv-readfix-1/2`, `hv-jit-control`). Local run data, not tracked |

## 8. Not kept

- `patches/03-hvf-final.patch` is regenerated by `scripts/make-final.py` from unchanged inputs; it has the same
  length (498 lines) as the patch that built the 2026-11-18 app, but was never byte-compared with it.
- The diagnostic for step 1 of section 5 was never written.
- The offline shader bundles and GPU tests of the white specks (game code; the specks are solved).
- The `wall-*`, `long-*`, `kdbg-*`, `walk5-*` and `rd-*` runs. The wall runs (window bursts of 30 at the Kokiri
  cave wall) found the white specks on every setup: unpatched JIT 23 of 30, JIT with mark-before-protect 27,
  Hypervisor with the render fix 30, ThinLTO JIT 29, so not a fault of the CPU backend or memory tracking. The
  specks were a MoltenVK cull-mode fault, fixed in the pinned build (`research/mesh-white-specks/`).

## 9. Upstream's own backend

Upstream merged its own Hypervisor backend on 2026-11-19 (Lichii #2254: `src/core/arm/hypervisor/`, `HAS_HYPERVISOR`,
`CpuBackend::Hypervisor`, also `cpu_backend=2`). It is in the pinned base `4a95ffd493`. In this game it hangs every
boot about 13.8 s into the map load, with a data abort from the `sdk` module (run ab-20261123-184351, local run data,
not tracked). The owner decided against reporting it upstream and against porting PR #1970's interpreter to it
(2026-11-23).

How the two differ, read at `nx2` `148dd9c3c4` and PR #1970's head `288a8c7d86` (2026-11-23). They are independent
implementations (`arm_hypervisor.cpp`, 531 lines, against `arm_hvf.cpp`, 808 lines).

| | Upstream #2254 | PR #1970 |
| --- | --- | --- |
| VM | One per application process, released at process end | Static singleton, never destroyed |
| vCPUs | One per guest core; multicore required; falls back to Dynarmic if setup fails | One per host thread; runs single-core too |
| Fastmem | Off while the VM exists | Required; the guest tables mirror the fastmem arena |
| Execute permission | Kept (UXN on non-executable pages) | Ignored: every mapped page executable |
| Page-table changes | Every map, unmap or protect pauses all vCPUs and broadcasts `TLBI VMALLE1IS` | Entries written live; vCPUs kicked only when access is removed; local `TLBI VMALLE1` |
| GPU-cache tracking | Its own page state, changed under a mutex the fault handler also takes | The fastmem state, mirrored; no lock shared with the handler (the race of section 2) |
| Store to a GPU-cached page | Invalidates the GPU caches for that 4 KiB page, makes it writable, retries; if it stays protected, a data abort and the guest thread is suspended | Interpreted; the page stays cached |
| Load from a GPU-cached page | Downloads the whole page and marks it read-ready; re-armed by every buffer-cache arm | One read, then the whole page opened; under reactive flushing never re-armed while cached (the suspect of section 4) |
| SVC vectors | Parks x0 before `hvc`, because Hypervisor.framework services an `hvc` whose x0 looks like an SMCCC id | `hvc` with the guest's x0 live |
| Preemption | `hv_vcpus_exit` and a 1 ms virtual-timer heartbeat | `hv_vcpus_exit` only |
| An access it cannot resolve | Fails closed: the thread is suspended | Follows `cpuopt_ignore_memory_aborts` (on in the owner's config): the instruction is skipped |
| Statistics | None | `EDEN_NX2_HVF_STATS` |

What follows from the code, not tested: the race of section 2 cannot happen upstream (one lock over both steps); the
read path of section 4 is mostly addressed upstream (whole-page download, re-armed), except that texture-cache GPU
writes never re-arm a page. PR #1970 started from the invalidate-and-retry model and switched to interpreting for
pages that must stay protected (its commit `f57a3a9266`); upstream turns that case into a data abort and a suspended
thread. In PR #1970's backend, an SVC whose first argument is a pointer in the SMCCC range
(0x84xxxxxx) could be serviced by Hypervisor.framework and skipped silently; never run.
