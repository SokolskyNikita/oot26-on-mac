# Glossary

The words the rest of this repository uses without explaining them.

## The build

| Word | Meaning |
| --- | --- |
| **Pinned build** | The one emulator build this repository makes: Lichii and MoltenVK at the commits in [versions.lock](versions.lock), with the patch series in `patches/` applied. `./build.sh` rebuilds it. |
| **Gold**, **`gold` branch** | The pinned build. `gold` is the branch in the local source clones (`build/src/lichii`, `build/src/moltenvk`) that holds the series as commits; the patches in `patches/` are exported from it. |
| **Stock** | Lichii release build 228 (2026-11-15) as downloaded: the baseline every "before" number starts from. |
| **All-in-one** | The first combined build, of 2026-11-16: the open upstream pull requests merged together, before any change of this repository's own. |
| **Series**, **patch series** | The ordered patches in `patches/lichii/` and `patches/moltenvk/`, one patch per change. |
| **Base** | The upstream commit a series applies to. A **new base** is a move to another upstream revision. |
| **Lichii** | The Switch and Switch 2 emulator this build is made from ([zortos293/Lichii](https://github.com/zortos293/Lichii)), branch `nx2`. Its log file and many switches carry the name Eden (`eden_log.txt`, `EDEN_*`). |
| **MoltenVK** | The library that runs Vulkan on Apple's Metal. Lichii draws with Vulkan, so every frame goes through it. |
| **Mesh shaders** | A newer kind of GPU shader the remake uses for foliage and other geometry. Metal runs them natively, MoltenVK needed patches to pass them through, and some fall back to an emulated path. |
| **JIT**, **dynarmic** | The recompiler that runs the game's arm64 code on the Mac's arm64 CPU. The **shared JIT cache** is one code cache for all six guest cores instead of one each. |
| **Hypervisor backend** | Running the game's code natively through macOS's Hypervisor framework instead of the JIT. Tried and stopped ([wip/hypervisor](wip/hypervisor/README.md)). |
| **path-60** | The frame-time work aimed at 60 fps; it names patches and the `P60_*` / `MVK_P60_*` environment switches. |
| **Switch** | An environment variable that turns one change of the build on or off, so it can be measured alone ([config/](config/README.md)). |
| **Metal shader cache** | macOS's cache of compiled GPU code, one per app bundle id. A **cold boot** starts with it empty and compiles everything (about 70 s for the pinned build). |
| **Pipeline cache id** | The id MoltenVK stamps on Lichii's stored shader file. A library with another id makes the next boot translate every shader again (about 330 s). It is fixed in `versions.lock` (`MOLTENVK_CACHE_ID`). |
| **Upscaling network** | The small neural network the remake uses to upscale its picture. Its tensor multiplies cost 7.9 ms a frame on the GPU until patch 0005. |

## Measuring

| Word | Meaning |
| --- | --- |
| **Frame time** | How long one frame took, in ms. 16.7 ms is 60 fps, 33.3 ms is 30 fps. Numbers are medians unless they say otherwise. |
| **p50, p90, p95, p99** | Percentiles of the frame times in a phase: p50 is the median; p99 is the frame time that only one frame in a hundred exceeds. |
| **Stand / walk / stand2** | The three phases of a harness run: standing at the Kokiri Forest spawn, a scripted walk with turns, and standing again after the walk. A result written "18.1 / 21.3 / 17.7" gives the three medians. |
| **Hitch** | One very slow frame, hundreds of ms, as when the JIT flushed its code cache mid-walk. |
| **The harness** | [tools/harness/](tools/harness/README.md): the one command that boots the game, loads a save, drives Link, measures and checks the picture. **H** in older write-ups; **V** is the single-run checker used before it, whose numbers sit 1–2 ms apart from the harness's. |
| **Spec** | A JSON file that tells the harness what to run: which app, which save, which switches, which phases (`tools/harness/specs/`). |
| **Run ab-…** | One harness run, named by its date and time (`ab-20261119-054806`). Its folder is local data on the machine that ran it and is not in this repository; the write-ups cite it so the owner can find it. |
| **Picture score** | The corruption check every run's end picture gets: how much of it is clipped white. Corruption does not show in the logs. |
| **Speckled frames** | Of a 30-frame burst at the Kokiri Forest cave wall, how many show white specks (the fault fixed by the mesh cull-mode patch). |
| **Map load** | From the loading screen to Link in game. The harness's own "load" figure also includes the boot. |
| **The lock** | Only one emulator runs at a time on a machine; every harness command takes a lock first. |
| **Real folders** | Lichii's own data folders (`~/.config/lichii`, `~/.local/share/lichii`, `~/.cache/lichii`). Only the pinned app runs on them. |
| **Private data root** | A separate copy of those folders for a test build, so it cannot disturb the pinned build's caches. |
| **Play root** | The private data root the harness's `play`, `hold`, `check` and `each` commands boot by default (`~/.local/share/oot26-play/home`). |
| **Test app** | A copy of the pinned app under its own bundle id (`build/test-apps/NAME/`), so it gets its own Metal cache. |
| **Held game** | A game the harness keeps running for scripts or a person, instead of measuring and stopping. |
| **Debug server** | Lichii's built-in server that reads memory and takes controller input; the harness drives the game through it. |
| **sloperinaGZ** | The practice tool for the remake ([PracticeROM/sloperina](https://github.com/PracticeROM/sloperina)). Its **remote control** runs scripts in the game, timed on the game's own frames. |
| **Save library** | The harness's named saves (`kokiri-forest` by default), copied into the game's save folder before each boot. |

## The documents

| Word | Meaning |
| --- | --- |
| **TRACKER row N** | Row N of the table "In the pinned build" in [TRACKER.md](TRACKER.md): one change, its effect and its evidence. |
| **KI-N** | Known issue N in [KNOWN-ISSUES.md](KNOWN-ISSUES.md). |
| **research/** | Finished write-ups, one folder per topic ([index](research/README.md)). |
| **wip/** | Threads that stopped before their question was answered ([index](wip/README.md)). |
| ***code*, *measured*, *read*** | How a claim in a write-up is known: read from the source or the game's code, or measured in a run. |
| **CLAUDE.md** | The rules for AI agents working in this repository. People can skip it. |
