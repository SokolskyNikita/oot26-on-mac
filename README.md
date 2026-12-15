# oot26-on-mac

The 2026 Switch 2 remake of *Ocarina of Time* running in the [Lichii](https://github.com/zortos293/Lichii) emulator
on an Apple silicon Mac: one pinned build that can be rebuilt from public source, the patches it is made of, the
research behind each of them, and [the harness](#the-harness-the-game-as-a-test-bench) that measured all of it.

No game files are here. You need your own dump of the game (title `0400486024DEC000`, v1.1.1).

![The pinned build in Kokiri Forest](media/pinned-build.png)

## Start here

| If you want to… | Read |
| --- | --- |
| Play the game on your Mac with this build | [Building it](#building-it), then the settings in [config/README.md](config/README.md). There is no download: you build the app on your own Mac |
| See how it went from 25 fps towards 60, and why | [research/mac-performance](research/mac-performance/README.md), the overview; every topic is listed in [research/](research/README.md) |
| Know the remake's glitches | [OOT-GLITCHES.md](OOT-GLITCHES.md), and [the infinite jumpslash played by a script](research/infinite-jumpslash/README.md) ([video](https://www.youtube.com/watch?v=TQp3hR4JfWk)) |
| Test a sloperinaGZ build in the game, or run experiments on it from a script | [The harness](#the-harness-the-game-as-a-test-bench), then [tools/harness/](tools/harness/README.md) |
| Reuse the patches | [TRACKER.md](TRACKER.md) (every change and its effect) and [patches/](patches/) |
| Know what is still wrong | [KNOWN-ISSUES.md](KNOWN-ISSUES.md) and the unfinished threads in [wip/](wip/README.md) |
| Ask a question, report a problem or send a measurement from your Mac | [CONTRIBUTING.md](CONTRIBUTING.md) |

Words used without explanation (pinned, gold, p50, KI-3, stand2…) are in [GLOSSARY.md](GLOSSARY.md).

## Where it stands

Measured on an Apple M4 Pro (Mac16,8, 14 cores, 48 GB), macOS 27.0.1, in Kokiri Forest at 1x resolution, handheld
mode, post-processing off, GPU accuracy Low. "Stock" is Lichii build 228 as released. Rows whose "before" is not
stock compare the pinned build with the same build minus one change, which is how those changes were measured.

| Measure | Before | Pinned build | Before is | Source |
| --- | --- | --- | --- | --- |
| Frame time standing at the spawn | 39.4–39.6 ms (25 fps) | 16.5–18.9 ms (53–60 fps), by run and harness | stock | [mac-performance](research/mac-performance/README.md), [emulator-options](research/emulator-options/README.md) |
| Frame time on the test walk | 29.2–30.0 ms | 17.8–23 ms (43–56 fps), by run and route | stock plus the open upstream pull requests | [path-to-60fps](research/path-to-60fps/README.md) |
| Worst frame on the walk | 312–645 ms, in 3 of 3 runs | 51–60 ms, no hitch in 3 of 3 runs | without the shared JIT cache | [shared-jit-cache](research/shared-jit-cache/README.md) |
| Map load | 26.1–26.6 s | 21.8–23.6 s | without the shared JIT cache | same |
| Memory | 23.0 GiB | 20.0 GiB | without the shared JIT cache | same |
| Cold boot (empty Metal shader cache) | 455–483 s | 70.0–71.7 s | without MoltenVK #2901 and the slim texture classes | [emulator-options](research/emulator-options/README.md), [TRACKER.md](TRACKER.md) row 22 |
| White specks on the Kokiri cave wall | 27 of 30 frames | 0 of 30 | without the cull-mode fix | [mesh-white-specks](research/mesh-white-specks/README.md) |

The pinned build against the build pinned before it (2026-12-15, Kokiri Forest, fixed route, mean of three
alternating rounds): walking 17.82 ms p50 and 22.88 ms p95 against 18.34 and 23.76 ms, standing 16.65 against
17.24 ms, load including boot 39.0 against 37.2 s, footprint 18.8 against 20.5 GB
([port-to-current-lichii](research/port-to-current-lichii/README.md)).

![Standing frame time from stock Lichii build 228 to the pinned build](media/frame-time-steps.png)

![Frame times on the test walk without and with the shared JIT code cache](media/walk-frame-times.png)

More pictures, with the source of every number: [media/README.md](media/README.md).

What this is not, yet:

- **Not a steady 60 fps.** Standing still it sits at the game's 60 fps step in the latest runs (median
  16.65 ms); walking it does not (17.8 ms median, with one frame in twenty over 22.9 ms, on 2026-12-15).
- **Not native code execution.** The CPU side is the dynarmic recompiler with one code cache shared by the guest
  cores. The Hypervisor backend of Lichii PR #1970 loaded twice as fast and walked faster, but 2 of 26 boots had a
  corrupted picture, and upstream's own backend hangs in this game; that work is stopped
  ([wip/hypervisor](wip/hypervisor/README.md)).
- **Measured mostly in one area.** Kokiri Forest, plus two walks in Gerudo Valley and, on 2026-12-15, short walks
  in Hyrule Field, Gerudo Valley and Castle Town.
- **Compared with an old baseline.** Lichii has shipped newer builds since 228; they are not measured here.

## The harness: the game as a test bench

The second result here is the tool that made the first one possible. [tools/harness/](tools/harness/README.md)
boots the game in the emulator, loads a save by name, drives it from a script and reads the result back from memory,
unattended, on an Apple silicon Mac. Every in-game measurement here since 2026-11-17 came out of it, and so did the
[remote-control](https://github.com/PracticeROM/sloperina) features this repository's author added to sloperinaGZ.

### For sloperinaGZ developers

Test a build of the practice tool in the real game, without touching a controller:

```bash
cd tools/harness
./harness.py check --plugin BUILD_DIR              # boot with your build, run the in-game checks, exit 0 on pass
./harness.py hold --plugin BUILD_DIR &             # or keep the game up with your build...
./harness.py menu goto warps places -- press L       # ...work its menu with real presses, the cursor read back
./harness.py do "set cheats/magic = on" status "wait 30"   # ...run remote-control scripts, a result per line
./harness.py shot --spot kokiri-house OUT.png       # ...and take a picture of Link at a named spot for the PR
```

- **`check`** installs the build (`subsdk9`, its `.ips` files, `remote.py`) on a private copy of the emulator's
  folders, boots, and runs ten checks in the game: scripts are taken and answered, `wait N` and `step N` move the
  frame counter by exactly N, `status` agrees with Link's position read from memory to within 1 cm, menu items set
  and read back by name, a script's buttons reach the game, save and load position put Link back, stepped and
  free-running input move him the same distance, and a warp by menu path loads the map. It ends with a scored
  picture. Name checks to run only some, or a setup for a command under test (a pending warp, a running cutscene).
- **`menu goto`** opens the menu and moves the cursor one press at a time, checking where it is after each from the
  plugin's own `menu` line: every submenu remembers its cursor, so a fixed list of presses lands somewhere else.
- **`each --boots N -- CMD`** repeats a script on fresh boots, for a bug that shows once in a few.
- **Two channels at once.** sloperinaGZ's remote control knows the game (maps, Link, menus, game frames); Lichii's
  debug server knows the machine (any memory address, presented frames, pictures, the log) and still answers when the
  game has hung or the plugin did not load. `session.attach()` gives both in Python.

It needs the pinned build of this repository and your own dump of game 1.1.1: setup is in
[tools/harness/README.md](tools/harness/README.md), "Setting up on a new machine".

### For measuring the emulator

- **It catches the failures that stay silent.** Emulator runs hang, crash, start with a cold shader cache or draw a
  corrupt picture without a word in the logs. Every run checks for a hung boot, a guest crash (retried once), a walk
  that got stuck against an NPC, a cold Metal cache and its cause (an empty cache, a macOS update, a boot that
  skipped its pipelines), and scores its end picture for corruption.
- **Its frame times compare.** A hook in the Metal layer stamps every presented frame (within 0.1 ms of Lichii's own
  counter), and each run gives p50 to p99 for standing, a scripted walk, and standing again.
  `./harness.py accept RUNS_DIR route-off- route-on-` accepts a change only when a confidence bound over alternating
  paired runs says it clearly shrinks the shortfall from 60 fps, and no picture is corrupt.
- **It is safe to share a machine with.** One emulator at a time under a lock with a lease, so people and agents
  queue instead of spoiling each other's runs; test builds run in their own data folders under their own bundle ids,
  so they never touch the pinned build's shader caches; the emulator's settings are put back after every run.

Beside it, [tools/statecheck](tools/statecheck/README.md) replays a recorded GPU trace and checks, draw by draw, that
Metal holds the raster state Vulkan asked for: built after the white specks, which were that kind of fault. The
rest of the tools are listed in [tools/](tools/README.md).

## What the pinned build is made of

Lichii `nx2` at `4a95ffd493` (2026-12-14) and MoltenVK `main` at `5189f8de86ec`, each with a patch series from
`patches/`. The pins are in [versions.lock](versions.lock); what each patch became on this base is in
[research/port-to-current-lichii](research/port-to-current-lichii/README.md).

| Part | Other people's work, merged in | Changes made here |
| --- | --- | --- |
| Lichii | the mesh and wall clock parts of [#1970](https://github.com/zortos293/Lichii/pull/1970) (HyperCed, open): emulation of mesh shaders over the threadgroup limit, the 64-bit shared exchange, the Apple arm64 wall clock. In the base: the upscaler's staged tensor multiply, list-indirect draws on MoltenVK, skipping unchanged uniform bank uploads | size-based rule for which mesh shaders fall back to emulation; NaN guard; CPU widening of 8-bit indices; shared JIT code cache on arm64, a port of [#2101](https://github.com/zortos293/Lichii/pull/2101); a switch that lets the GPU render thread run on MoltenVK (off); ten fetched libraries at their newest versions |
| MoltenVK | [#2842](https://github.com/KhronosGroup/MoltenVK/pull/2842) and [#2843](https://github.com/KhronosGroup/MoltenVK/pull/2843) mesh shaders (dttdrv; the subgroup stages for mesh and task shaders as #2842's head `b93bdef3` has them), [#2897](https://github.com/KhronosGroup/MoltenVK/pull/2897) (paulpan05), [#2901](https://github.com/KhronosGroup/MoltenVK/pull/2901) compile shaders on first use (frankea) | `maxPushDescriptors` 16; the depth fixup for mesh positions; keeping the Metal render encoder across barriers; cull mode applied to mesh draws; a frame profiler; an explicit pipeline cache id; slimmed texture classes in the Metal source of each shader library; SPIRV-Headers, SPIRV-Tools and cereal at their heads of 2026-12-15 |
| SPIRV-Cross | pinned at `41c2648c` (2026-12-04), which has [#2721](https://github.com/KhronosGroup/SPIRV-Cross/pull/2721) (tksuoran), [#2686](https://github.com/KhronosGroup/SPIRV-Cross/pull/2686) (dttdrv) and the mesh position Y flip of [#2757](https://github.com/KhronosGroup/SPIRV-Cross/pull/2757) | |

Every change, with its measured effect and evidence, is a row in [TRACKER.md](TRACKER.md), next to what was tried
and not adopted and what is worth doing next. What is wrong, or may be wrong, with the build as pinned is in
[KNOWN-ISSUES.md](KNOWN-ISSUES.md), and only there.

## Building it

Needs an Apple silicon Mac with the Command Line Tools and these Homebrew packages (Lichii's own list, plus
`ccache`):

```bash
brew install autoconf automake boost ffmpeg fmt glslang hidapi libtool libusb lz4 ninja nlohmann-json openssl pkg-config qt@6 sdl3 speexdsp zlib zstd cmake catch2 molten-vk vulkan-loader spirv-tools vulkan-utility-libraries ccache
```

Then:

```bash
./build.sh
```

That clones Lichii and MoltenVK at the pinned commits, applies the patches, checks that the source is exactly the
pinned source, builds both, and assembles `build/app/lichii.app`. It installs nothing.

```bash
./build.sh install
```

copies the app to `/Applications/lichii.app`, keeps the app that was there as `lichii.app.before-<time>`, and boots
the new one once so that its shader caches are built (`OOT26_NO_WARM=1` skips the boot).
`./build.sh versions` compares the tools on your machine with the ones the pinned build was made with. The app links
Homebrew's libraries, so it runs on the machine that built it and is not a redistributable bundle.

To run the game you also need your dump added as a game folder in Lichii and the settings in
[config/README.md](config/README.md).

## Folders

| Folder | Holds |
| --- | --- |
| `patches/lichii/`, `patches/moltenvk/` | the two patch series, one patch per change, in order |
| `patches/snapshot/` | each series as a single patch against its upstream commit; a check, not an input |
| `patches/experiments/` | patches that were tested and are not in the pinned build |
| `config/` | the switches the build adds, the launch environment, the emulator settings that matter |
| `research/` | finished write-ups, one folder per topic; start with [research/mac-performance](research/mac-performance/README.md) |
| `wip/` | unfinished threads |
| `tools/` | the measurement harness, the Vulkan-to-Metal state check, and the other measurement scripts |
| [OOT-GLITCHES.md](OOT-GLITCHES.md) | the glitches known in the remake: what each does, who found it, which versions it works on |
| `media/` | charts and before/after pictures, with the scripts and data that make them |
| `build/`, `tools/harness/runs/` | source clones, build output and run data; not tracked |

## Running it under test

Measurements and scripted runs go through the harness in [tools/harness/](tools/harness/README.md): one emulator
at a time under a lock, input through Lichii's debug server, game state read from memory, the picture scored and
looked at. Setting it up on your own Mac: its README, "Setting up on a new machine". [CLAUDE.md](CLAUDE.md) holds
the rules for AI agents working here.

## Changing the pinned build

A change goes in as a commit on the `gold` branch of `build/src/lichii` or `build/src/moltenvk`, a re-export of the
patch series, new commit and tree ids in `versions.lock`, and a row in `TRACKER.md`. A MoltenVK change that touches
shader translation also needs a new pipeline cache id there, which costs one boot that translates every shader
again (about 330 s); other changes keep the caches. Before that it is compared with the
installed build in the harness: same MoltenVK library in both unless MoltenVK is what changed, several runs each,
and the recorded pictures looked at, because picture corruption does not show in the logs.

## Licence

The scripts and write-ups are under the [MIT licence](LICENSE). The patches are changes to Lichii
(GPL-3.0-or-later) and MoltenVK (Apache-2.0) and stay under the licence of the project they change.

The Legend of Zelda and Ocarina of Time are Nintendo's. This project is not affiliated with Nintendo.
