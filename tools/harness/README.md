# harness: driving and measuring Lichii through its debug server

Tools for running the game unattended in Lichii and A/B-testing settings, builds and patches. One command boots the
game, loads a save by name, walks Link on a fixed route, times every presented frame and scores the end picture for
corruption. Each run also reports what would silently spoil its numbers (a hung boot, a guest crash, a stuck walk, a
cold shader cache and its cause), and `accept` judges a change over paired runs. A held game takes scripts through
Lichii's debug server or sloperinaGZ's remote control, and a lock with a lease lets several people or agents share
one Mac. In short, with examples: [../../README.md](../../README.md), "The harness: the game as a test bench". What
it found about Lichii's settings: [../../research/emulator-options/README.md](../../research/emulator-options/README.md).

| File | What |
| --- | --- |
| `harness.py` | The one command: `run` (spec files back to back, each under the emulator lock; "Running"), `plan`, `warm`, `saves`, `home` (the master config and private data roots), `paths`, `apps`, `accept`, `lock`, and the held game's `play`, `hold`, `check`, `each`, `wait`, `status`, `release`, `do`, `menu`, `shot`. `./harness.py --help` lists them. It only reads the command line; the work is in the modules below |
| `engine.py` | One run per spec entry: waits for this project's builds, boots, loads the save, holds or measures, stops; results in `runs/`. And a batch of runs |
| `games.py` | The game versions the harness can drive (1.1.1 and 1.0.0): each build's id and the places the harness reads in it, which build a log says booted, and the config's update switch ("The game version") |
| `measure.py` | What a run does once the save is loaded: settles 3 s, walks with turns at walls, stands, takes and scores the pictures |
| `drive_sloperina.py`, `drive_debug_server.py` | The two drivers, one interface (`seq(steps)`): sloperinaGZ remote-control scripts, and the debug server's `input_sequence` ("Input") |
| `roots.py`, `saves.py`, `link_actor.py`, `frameclock.py` | Data roots and the play root; the save library; Link's object, position and route walking; the frame hook's client |
| `frame_hook.m` | The frame hook loaded into Lichii: the frame clock, window captures, the window title ("The frame hook") |
| `lock.py` | The emulator lock and its lease (`./harness.py lock status`, `lock run -- COMMAND`, `lock renew`, `lock break --reason WHY`): see "The lock" below |
| `config.json` | Defaults: which save to load (`save`: a name in the save library, `save_library`), where the game's saves are (`save_dir`), the session name in the window title |
| `picture_score.py` | `picture_metrics(png)`, the corruption score every run's end picture gets (`picture` in `result.json`); `python picture_score.py BURST_DIR…`: in how many frames of a burst each pixel is white |
| `apps.py` | Test apps (`./harness.py apps …`), for anything that is not the pinned build: `make NAME [--lichii BINARY] [--moltenvk DYLIB] [--home] [--force]` copies the pinned app to `build/test-apps/NAME/` with bundle id `io.github.zortos293.lichii.NAME` (so its own Metal cache) and, with `--home`, its private data root; `ensure NAME` makes a plain copy of the pinned app, and makes it again when the pinned app has changed (the app hand play runs on); `list` shows every Lichii bundle id with a Metal cache (size, last written, stale); `clean NAME` removes an app and its cache |
| `accept.py` | The pinned build's frame-time rule on paired runs (`./harness.py accept …`; "Judging a change by frame times") |
| `runplan.py` | What a run will do, worked out from its spec: the profiles, each step and where it comes from, and the spec keys the harness knows. `python3 runplan.py` lists the profiles and keys. Launches nothing |
| `metalcache.py` | The Metal shader cache of a Lichii app (macOS keeps one per bundle id) and whether a boot from it is cold; `python3 metalcache.py [APP …]` prints each app's cache size, stamps and what to expect. Takes paths, launches nothing |
| `tests/` | Offline tests of the parts that only read files (the Metal cache, run plans and spec keys, test apps), on made-up folders, on every spec file in the repository and on this machine's recorded runs: `python3 -m unittest discover -s tools/harness/tests` (no emulator, under a second) |
| `debug_server.py` | Minimal client for Lichii's debug server (`python3 debug_server.py status`, or `from debug_server import call`) |
| `ports.py` | The debug server's and the frame hook's ports, chosen at every boot ("The ports"); `python3 ports.py` prints the current boot's ports and who holds the usual ones |
| [`../diag/`](../diag/README.md) | Readers of a run folder's diagnostic output: `frames.py` (p50 / p90 / p95 / p99 / max per phase from `frames.bin`, bands, segments), `stutter.py` (the stutter trace by phase), `gpu.py` (frame profiler and sync trace), `stats.py` (periodic statistics), `jit.py` (JIT recordings); the catalogue of diagnostic switches and capture specs |
| `../speckcheck/` | Speck tools (screenshot bursts scored for white specks, GPU trace replay). `measure.py` imports `speckhunt` and `whitecount` from there for `at_end`, `walk_shots` and `on_corrupt` |
| `session.py` | The held game's file and `attach()` for clients ("The held game") |
| `plugin_checks.py`, `menu.py`, `shot.py` | Clients of the held game: sloperinaGZ remote-control checks, its menu worked with real presses, pictures of Link at a named spot |
| `pads/` | Controller bindings for `play --pad NAME` (`pro2.json`: a Switch 2 Pro Controller over USB) |
| `specs/` | Run specs, all against the pinned build unless they say otherwise: `smoke`, `pinned-validate` (three measured runs), `save-library` (two library saves loaded, short phases), the settings and switch batches `batch1`, `batch2b`, `batch3`, `batch4` and `tooling`, `fullscreen`, `async-skip-cold` (Bounded against Wait from an empty Metal cache), `cold-boot`. Specs of past batches that compared test apps are not kept: each run's `result.json` holds the spec it ran (`spec` key), and the write-ups give the labels |
| `build-variants/` | `prebuild-variants.sh` (LTO, PGO, upstream-LLVM builds) and `build-mvk-par.sh` (the parallel-shader-compile MoltenVK variants). They expect the local build trees they were written for, which are not part of this repository |
| [`../../patches/experiments/`](../../patches/) | The changes these runs tested and did not adopt: the Hypervisor experiments, the per-compile JIT log, the MoltenVK pipeline-cache progress log and the parallel-compile variants (`moltenvk-<variant>-vs-path60-*.patch`, against the MoltenVK tree of the path-to-60fps work) |

## Setting up on a new machine

Prerequisites: an Apple silicon Mac with the Command Line Tools (`clang`, `lldb` only for debugger runs), the
Homebrew packages of [../../README.md](../../README.md) "Building it", [`uv`](https://docs.astral.sh/uv/) (the
harness runs under `uv run` with numpy and Pillow), and your own dump of the game (title `0400486024DEC000`,
v1.1.1) as a `.nup` file: set `OOT26_DUMP` to it, or put it in `dump/` in this repository or beside it.

One-time steps, from the repository root:

1. **Build the app**: `./build.sh` (makes `build/app/lichii.app`, the pinned build; specs name it
   `${REPO}/build/app/lichii.app`, and it is also the default `app`).
2. **The frame hook** needs no step: `harness.py` builds `build/libverifyhook.dylib` from `frame_hook.m` when it is
   missing or older (it needs `clang`, from the Xcode command line tools).
3. **Run the game once in Lichii**, by hand: open the app, add the folder with your dump, boot the game, and quit
   Lichii. This writes `~/.config/lichii/qt-config.ini`. In Lichii's settings, set the values in
   [`config/settings.txt`](../../config/settings.txt) (or, with Lichii closed, `python3 config/apply-settings.py`),
   and switch off the game's built-in "Max Resolution", "FPS Unlock" and "Dynamic FPS" add-ons
   ([`config/README.md`](../../config/README.md)). Player 1 must be connected (`player_0_connected=true`, Lichii's
   default): the debug server's input goes to player 1, or to the handheld controller when player 1 is off. No
   controller binding is needed for the harness (see "Input" below).
4. **Have the save**: in the game, make a save in Kokiri Forest as child Link at the spawn point by his house, and
   add it to the save library as `kokiri-forest` with `harness.py saves add kokiri-forest SLOT_DIR --spawn
   X,Y,Z` (see "The save"). `save_dir` in `config.json` names the game's save folder, and the long hex folder in
   it is the id of Lichii's user profile, which differs per installation: set `save_dir` to what
   `ls -d ~/.local/share/lichii/nand/user/save/0000000000000000/*/0400486024DEC000` prints (with `~` for the home
   folder).
5. **Make the master config**, with Lichii closed: `cd tools/harness && ./harness.py home master`. It checks
   `qt-config.ini` against `config/settings.txt` (through `config/apply-settings.py --check`), refuses if any
   setting differs, and copies it to `~/.config/lichii/qt-config.ini.harness-master`. The harness puts this copy
   back before and after every run. To change the settings later, edit them with Lichii closed and run
   `harness.py home master --force`.

Then the smoke test (about 2 minutes on a warm shader cache; the first boot after a new MoltenVK library compiles
every shader, about 100 s more):

```bash
cd tools/harness
./harness.py run specs/smoke.json
```

It boots the pinned app twice (`smoke-warmup`, then `smoke`) and prints one line per run with the boot and load
times and the walk and stand frame times (p50 / p90 / p95 / p99 / max, ms). Look at the screenshot
`runs/ab-*/smoke/run-stand2.png`: a dark forest with Link in it. The first boot on a cold shader cache fails the
hang check only if nothing at all moves for 3 minutes; a slow boot is not a hang (`config/README.md`, "The shader
cache and MoltenVK").

`harness.py paths [--home DIR] [SPEC.json]` prints every file a run would read and write, without launching
anything.

## The debug server and sloperinaGZ

Two separate channels reach a running game. They overlap in a few things (both can press buttons, both can say
where Link is) and differ in what they know and what clock they run on.

| | Lichii's debug server | sloperinaGZ's remote control |
| --- | --- | --- |
| What it is | Part of the emulator: a JSON-lines server on `127.0.0.1`, port 6545 unless that is held ("The ports"), on for every harness run (`EDEN_NX2_DEBUG_SERVER`) | Part of the practice tool, a module loaded into the game: a script is a file on the emulated SD card (`sloperinaGZ/remote/cmd.txt`), run on the game's own thread, answered line by line in `out.txt` |
| What it knows | The machine: guest memory, presented frames, the emulator's log, the GPU. Link and the menus are addresses to it | The game: the map, Link, menu items, events, dialogs and saved flags, by name |
| Its clock | Presented frames (what reaches the window) and wall time | The game's frame counter: a step lasts exactly its frames of game time however slowly they are presented |
| When it works | Any data root and any Lichii build, from the first second of a boot, and still when the game has hung | Only where the plugin is installed and `remote_control=1`, on the game versions it supports, and only while the game's thread runs (from the game's first frames, the title screen included) |
| Buttons | `input`, `input_sequence`: added to player 1's pad, so the game and the practice tool's own button binds both see them | `input` lines: given to the game on top of the pad; the tool's binds do not see them (`fire <command>` runs one by name instead) |
| Reads | `read_memory`, `search_memory`, `screenshot`, `capture_frame`, `capture_bundle`, `trace_record`, `log_tail`, `status` | `status` (map, Link's position, facing and speeds, what he holds, dialog, event, frame), `trace N` (the same per frame), `get` / `list` (menu values), `flag`, `str` (saved fields) |
| Changes | `speed_limit`; nothing in the game itself | `do` / `set` (any menu item: cheats, warps, time of day), `fire savepos` / `loadpos`, `place`, `event`, `talk`, `choose`, and `pause` / `step N` / `run` on game frames |

The debug server's calls are described in Lichii's `docs/nx2/debug-mcp.md`; the script lines in sloperina's
`src/ootgz/remote.h` and its manual.

**How to reach each.** From the shell, against a held game (`./harness.py hold`, `play`):

```bash
./harness.py do status "fire savepos" "wait 30"      # sloperinaGZ: one script, a result per line
./harness.py menu goto warps places                    # sloperinaGZ's menu, pressed for real (below)
python3 debug_server.py status                                  # the debug server
python3 debug_server.py read_memory '{"address": "0x2149737f60", "size": 16}'
```

In Python, `s = session.attach()` gives both: `s.do("status", "wait 30")` is a script, `s.call("read_memory",
address=…, size=…)` a debug-server call (main's address for this boot is already set, so `dbg.kab(addr)` converts
a Kabosune address), and `s.pos()` is Link's position from memory.

**Which to use.**

| To do this | Use | Why |
| --- | --- | --- |
| Measure frame times of a build or a setting | `./harness.py run` (it drives through the debug server) | Every number here was measured that way; see "Input" for what scripts cost |
| Run a build or data root that has no plugin | The debug server (the harness picks it by itself) | Nothing else is there |
| Play an input sequence with frame-exact timing (a glitch setup) | sloperinaGZ: `input … for N`, `wait N`, or `pause` and `step N` | It counts game frames; the debug server counts presented frames, which drift from game frames when the emulator runs slow |
| Put the game in a known state: a map, a position, an item, a flag, a cheat | sloperinaGZ: `do warps/…`, `place`, `set`, `fire loadpos` | The debug server cannot change the game |
| Follow Link frame by frame | sloperinaGZ: `trace N` | One line per game frame, none missed |
| Read a value once (position, map) | Either: `status`, or `s.pos()` | `plugin_checks.py status_matches_memory` holds them to within 1 cm of each other |
| Read memory the plugin has no name for, find an address, check what the plugin reports | The debug server: `read_memory`, `search_memory` | It reads anything, and does not depend on the plugin being right |
| Take a picture, a frame capture, a GPU trace; read the log | The debug server (and the frame hook) | The plugin sees none of that |
| Work the practice tool's own menu or hotkeys | The debug server's input (`./harness.py menu` does it, reading the cursor back through a script) | The tool takes its menu presses from the pad |
| Look at a game that hangs, crashes or has not loaded the plugin | The debug server: `status`, `log_tail` | Scripts need the game's thread |
| Set breakpoints | Neither: lldb through the GDB stub ("Debugger runs") | |

While a person plays (`./harness.py play`) both stay available: scripts and debug-server calls go on top of the
controller.

## Input

Two drivers press the buttons, with the same steps (`[{"buttons": ["A"], "frames": 4}, {"left_stick": [0, 1],
"frames": 30}, …]`):

- **`drive_sloperina.py`**: sloperinaGZ's remote control. The steps go as one script (`input A for 4`, `wait 4`,
  …), which the plugin applies on the game's own frame counter, from the game's first frames (the title screen
  and the Load list included). A script takes a few frames to arrive, so a walk made of several scripts keeps the
  stick held between them and is counted in presented frames.
- **`drive_debug_server.py`**: Lichii's debug server (`EDEN_NX2_DEBUG_SERVER`, set by the harness). `input_sequence` adds
  the buttons and sticks to player 1's (or the handheld controller's) state by presented frame
  (`src/core/debugger/nx2_debug_tools.cpp`, `RunInput`, and `EmulatedController::GetNpadButtons`). Presses meant
  for the practice tool's own binds (`variants`, `flicker`) always go this way: script input does not work them.

A spec's `"driver"` names one. Without it, a run that is not measured (`play`, `hold`, `check`, `each`, profile
`load`) uses sloperina when the data root has the plugin and its `remote.py` can be found, else the debug server;
a measured run (profile `measure`) uses the debug server. Four alternating pairs on the pinned build (2026-11-29,
600-frame phases, run ab-20261129-145952, local run data, not tracked) put the walk's p50 at 18.12 ms through the
debug server and 18.40 ms under scripts (+0.28 ms, three pairs of four, 90 % interval -0.03 to +0.60 ms); p95, p99
and the stand did not differ. Every measurement in this repository was driven through the debug server.

Game state is read from memory through the debug server with either driver. No controller server, binding or
window focus is needed, and none is started. Runs with `"server": false` are refused.

## The save

A run loads one save by name from the **save library**, `save_library` in `config.json`
(`~/.local/share/oot26-saves`, outside this repository because saves are game data). Each save is a folder:

```
~/.local/share/oot26-saves/<name>/caption.sav    what the game's Load list shows (map, picture, date)
                                  progress.sav   the save itself
                                  save.json      maps, expect_spawn, source, note
```

Before the boot, the harness deletes every `slot_NN/` of the game's save folder (`save_dir`, in Lichii's NAND:
`~/.local/share/lichii/nand/user/save/…/0400486024DEC000`) and copies that save into `slot_01`; the root's own
`account.sav` and `option.sav` stay. `slot_00` stays empty: leaving an area autosaves there. The Load list then has
one entry, so where the game sorts an imported save does not matter. The menus are read from the game's memory: the
harness presses A on the title screen, opens the Load list, takes its only entry and loads it, and checks that Link
stands within 0.5 m of the save's `expect_spawn` in x and in z (none when it is `null`). The save folder is left as the run left
it, and the next run replaces it: **a save that matters belongs in the library**, never only in the game's folder
(`harness.py saves add` below copies one in from a slot).

The default is `kokiri-forest`: the Kokiri Forest spawn point by Link's house (x −17.297, y 109.946, z −1.843),
where every number in this repository was measured. `config.json`'s picture checks (`end_white_max`,
`cube_check`) apply to runs of this save only. Set `"save": "<name>"` in a spec entry for another,
and `expect_spawn` there to override the library's.

| Command | What it does |
|---|---|
| `harness.py saves list` | The library's saves, with their maps and spawns |
| `harness.py saves add NAME SLOT_DIR [--spawn X,Y,Z] [--note TEXT] [--force]` | Copies the two files of `SLOT_DIR` (a `slot_NN/` of the game's save folder, or a downloaded save) into the library as `NAME`; the maps are read from its caption. Take the spawn from the first run's `spawn_pos` in `result.json` |

A save from another game version may not load: `option.sav` differs between 1.0 and 1.1.1, and the library's saves
were made on 1.1.1 ("The game version" below). Saves shared by players are collected in
[tustin2121/OoTR-saveTree](https://github.com/tustin2121/OoTR-saveTree) (1.1.1).

**A save that is not in the library.** A `save` name that has no library folder is taken as a map name as the
captions spell it, `Area/Map` or `Map` (for example `GerudoValley_Child`), and the newest save of the game's own
folder with that map is loaded, with `config.json`'s `expect_spawn` unless the spec gives one; `save_index` picks
a Load-list position (0 = newest) instead. Those saves are used as they are. "Newest" is taken from the slots' file
times, while the game sorts the list by the save's date (so the save tree's README says; not checked here), so a
save copied in by hand can be in another place than the harness expects; that is what the library avoids. After a
library run the folder holds only that run's save. `"resave": true` (Plus, R, A, Up, A, B right after the load:
save over the slot that was loaded) only works on these saves, and a library run refuses it.

## The game version

A `.nup` dump that holds the base game and its update boots as 1.1.1 (main build id `E0F3CCFA…`), and that is what
a run is unless it says otherwise. `"game": "1.0.0"` in a spec entry, or `--game 1.0.0` on `play`, `hold`, `check`
and `each`, boots the same dump as the base game (main build id `33FA6C2C…`): for that run the harness adds
`Update` to the title's switched-off add-ons (`[DisabledAddOns]`) in the config it writes, and the pinned Lichii
then boots the base (its log says "NUP update … is switched off in Add-Ons; booting the base"). `"game": "1.1.1"`
takes the entry out again; without the key the data root's own config decides. The master is not changed, so the
next run is back on the root's setting. Any data root will do, the real folders included.

After every boot the harness reads from Lichii's log which build booted and reads the game's state at that
build's addresses ([`games.py`](games.py)): the UI manager, the scene manager, Link's vtable and the slot of the
loading screen differ between the two, everything else it reads is the same. `result.json` has the version as
`game`, a held game's session file too, and `harness.py status` prints it. A run whose spec names one version and
boots the other fails ("game 1.1.1 booted, the spec asks for 1.0.0"): the dump has no base the loader can boot
alone, or the Lichii build lacks the update switch (Lichii PR #2672, `patches/lichii/0009`).

Both drivers work on both versions, and so do the three profiles and held games (run ab-20261215-074008, local
run data, not tracked: on 1.0.0 a save load through the debug server and one through sloperinaGZ's remote
control, a measured run, then the same data root back on 1.1.1; run ab-20261215-075822: a 1.0.0 game held, read
with `status`, sent a script with `do`, and released). sloperinaGZ supports both versions when both of
its IPS files are installed. The library's saves were made on 1.1.1; `kokiri-forest` loads on 1.0.0 with Link at
the same spawn, the others have not been tried there.

## Running

```bash
cd tools/harness
./harness.py run specs/batch3.json             # or several files in one call
./harness.py run specs/smoke.json --only smoke
```

`run` takes the emulator lock itself, once per spec file, so another session can have the emulator between two
files ("The lock"). Each batch writes its runs to `runs/ab-<date>-<time>/`, one folder per run label.

Every run edits Lichii's `qt-config.ini` from the master copy (`qt-config.ini.harness-master`) plus the spec's `cfg`
and puts the master back afterwards. A missing master stops the batch with the command that makes it
(`harness.py home master`).

Each run has a profile (`"profile"` in its spec entry), which decides its steps:

| Profile | Steps | For |
| --- | --- | --- |
| `measure` (the default) | boot, load the save, settle, walk, stand, score the end picture | frame times, A/B comparisons |
| `load` | boot, load the save, settle, score one picture (`run-end.png`), stop | checking a build, a save or the harness itself: no frame times |
| `boot` | boot to the title screen, stop; the save folder is left as it is | warming the shader caches (`harness.py warm`), boot times |

`harness.py plan SPEC.json` prints each run's steps in order without launching anything, and every batch
prints the same line per run before its first boot. A step that `config.json` adds says so: for runs of its save it
adds the clipped-white limit, and the cube check when that is turned on there (see `cube_check` below). A spec with
a key the harness does not know, or a key its profile has no step for, is refused before anything boots
(`python3 runplan.py` lists the keys by profile).

### Spec keys

A spec is a JSON list of runs, one object per run. `${REPO}` stands for this repository's folder in any value, and
`{rd}` for the run folder in `env`. Keys starting with `_` are notes and are ignored.

Every profile:

| Key | Default | What it does |
| --- | --- | --- |
| `label` | (required) | The run's name and its folder in the batch; with `repeat` above 1 each run gets `-r1`, `-r2`, … |
| `desc` | "Check frame time at the spawn with LABEL" | What the run tests, shown in the window title (first 120 characters) |
| `profile` | `measure` | `measure`, `load` or `boot` (above) |
| `app` | `${REPO}/build/app/lichii.app` | The Lichii app to boot |
| `args` | none | Command-line arguments for Lichii, before the game's path (`["-f"]`: fullscreen) |
| `cfg` | none | `qt-config.ini` keys set over the master for this run; a key the master does not have is refused |
| `env` | none | Environment variables for Lichii, on top of the ones the harness sets |
| `home` | the real folders (`$OOT26_LICHII_HOME` if set) | A private data root ("A private data root") |
| `server` | `true` | Lichii's debug server; `false` is refused, because the menus cannot be driven without it |
| `repeat` | 1 | How many times the run is made |
| `build_wait` | `true` | Wait while one of this project's Lichii builds is compiling (`build.sh`'s `ninja lichii` or `ninja eden-cli`, `build-variants/prebuild-variants.sh`'s `ninja -j 6 lichii`; MoltenVK builds are not seen); `false` starts anyway (for runs judged by picture or log; frame times are then skewed) |
| `lock_minutes` | 30 (`$OOT26_LOCK_MINUTES`) | The lock's lease for this run, 5 to 90: minutes without a reported step after which another taker may evict it ("The lock") |
| `cold_metal_cache` | `false` | Boot from an empty Metal cache: the app's own cache is held aside and put back afterwards ("Cold boots") |
| `tool` | none | Lines for sloperinaGZ's `settings.ini` for this run only, such as `{"remote_control": 1}`; the owner's file comes back afterwards ("The practice tool") |
| `driver` | debug server for `measure`, else sloperinaGZ when it is there | `"sloperina"` or `"dbg"` ("Input") |
| `game` | the data root's setting (1.1.1 unless its `Update` add-on is off) | `"1.1.1"` or `"1.0.0"`: which version of the game the dump boots as, for this run ("The game version") |
| `front` | off | `true` lets Lichii come to the front and take the keyboard when it starts. Off, it comes up behind the app in front ("The frame hook"). `harness.py play` sets it; the other held-game commands take `--front` |

Profiles `load` and `measure`:

| Key | Default | What it does |
| --- | --- | --- |
| `save` | `config.json`'s (`kokiri-forest`) | A save of the library, or a map name ("The save") |
| `boot_script` | none | sloperinaGZ remote-control lines sent once the title screen is up, before the load menus, so they count game frames from before the save loads: `["wait until map KokiriForest_Child", "wait until control", "pause"]` stops the game on the first frame Link can move after the load. Needs `"driver": "dbg"`, remote control on and profile `load`; the run fails if the script has not ended when the load has. Its answers are in `result.json` under `boot_script` |
| `load_max_s` | 150 | Seconds the menus and the load may take, from the title screen to Link in the game, before the run is called stuck; `--load-max-s` on `play`, `hold`, `check` and `each`. Single core (`"cfg": {"use_multi_core": false}`) needs more and is not dependable: with 600 s, 2 of 2 boots driven through the debug server never left the loading screen, and 2 of 6 driven through sloperinaGZ failed in the menus |
| `expect_spawn` | the library save's, else `config.json`'s | Where Link must stand after the load, `[x, y, z]`; `null` skips the check |
| `save_index` | `null` | A Load-list position (0 = newest) instead of a map name, for saves not in the library |
| `resave` | `false` | Save again right after the load, for a save that is not in the library ("The save") |
| `settle_s` | 3 | Seconds with no pipeline build in the log before anything is measured (at most 90 s of waiting) |
| `jsdbg` | none | `"attach"` or `"arm"`: the lldb logger ("Debugger runs") |
| `server_calls` | none | Debug-server calls after the settle, each `{"method", "params", "timeout"}` (timeout 400 s); results in `result.json` under `server_calls`, then a second settle |
| `capture` | `false` | One frame capture at the spawn (`capture_frame` with sampled textures and buffers) |
| `flicker` | none | N screenshots in a row at the spawn, kept in `flicker/`, counted for one-frame flashes in the grass left of Link (`flicker` in `result.json`); sloperinaGZ's watch panel is hidden meanwhile |
| `hold` | `false` | Right after the load, keep the game up for clients until `./harness.py release` ("The held game") |
| `hold_max_s` | 900 | The longest hold, in seconds |
| `stall_s` | 30 | A held game that presents no frame for this many seconds, and is not paused, is hung: its threads' stacks go to `hung-stacks.txt` in the run folder, Lichii is killed, and the run ends as a death while held (so the batch boots again). 0 turns it off; `harness.py play` and the lldb hold run with 0 |
| `after_hold` | none | `"stop"` ends the run when the hold does (outcome `completed (held, then stopped)`): no settle, walk, stand or picture scoring, which would use a Link that a warp may have replaced |
| `plugin` | none | The folder of the sloperinaGZ build the held game runs (its `remote.py` is the client scripts use) |
| `end_white_max` | `config.json`'s 1.0 for its save, else none | The clipped-white limit on the end picture, in percent (below) |
| `cube_check` | `config.json`'s 0 (off) | N frame captures read for the lighting cube (below) |
| `keep_cube_captures` | `false` | Keep the cube check's captures of a clean run |
| `on_corrupt` | none | Evidence collected when the end picture scores as corrupted (below) |

Profile `measure`:

| Key | Default | What it does |
| --- | --- | --- |
| `phase_frames` | 300 | Length of the walk and of each stand, in presented frames |
| `stand_frames` | `phase_frames` | Length of the stand after the walk |
| `stand_first` | `false` | Add a standing phase (`stand1`) before the walk |
| `walk` | `bounce` | `bounce`: Link runs forward in chunks and turns round when a chunk barely moves him; `route`: a fixed stick route scaled to `phase_frames`; `waypoints`: steered through `waypoints` (below) |
| `bounce_chunk` | 30 | Frames per chunk of a bounce walk |
| `bounce_min_m` | 0.3 | A chunk that moves Link less than this turns him round; three in a row mark the walk stalled |
| `turn_frames` | 15 | Frames of left stick right in each quarter turn (a turn round is two quarter turns, each followed by a right-stick click that puts the camera behind Link) |
| `leash_m` | none | In a bounce walk, also turn round when Link is that far from where the walk began and still moving away, so a long walk stays in the area instead of leaving the map (which loads another one and autosaves) |
| `walk_shots` | `false` | A window capture after each walk chunk (below) |
| `waypoints` | none | With `walk: "waypoints"`: a list of `[x, z]` points (below) |
| `waypoint_start` | none | A point Link is brought to before the measured walk (below) |
| `waypoint_radius_m` | 1.5 | A point counts as reached within this distance |
| `waypoint_frames` | 900 | A leg is given up after this many frames |
| `poll_hz` | 0 | Above 0: during the stand after the walk, read Link's position from memory at this rate for `phase_frames` frames (`poll_rate` in `result.json`), to measure what reading costs |
| `variants` | none | A list of `{"label", "ctl"}`, each measured in turn from the same spot: `ctl` is written to the run folder's `hvf_ctl.txt`, which Lichii gets as `EDEN_NX2_HVF_CTL` (read only by the Hypervisor experiment patches), and Link is put back with sloperinaGZ's position save and restore (R + D-pad up / down) before each |
| `at_end` | none | Steps run once Link has stopped where the walk ended (below) |

More on some of them:

- `walk: "waypoints"`: Link is steered to each point in turn and the walk phase is that route, however many frames
  it takes. The left stick is relative to the camera, which is not read, so the stick angle is corrected by
  feedback: after every 10 frames the direction he actually moved is compared with the bearing of the next point
  and the stick is turned by the difference; which way a stick turn moves him is measured at the start. A leg is
  also given up after six blocked attempts, and the run's line says which points were missed. `waypoint_start`
  stands in for a teleport (the debug server cannot write memory); `run-walkstart.png` is taken there.
  `result.json` gets the path and each leg's frames under `walk_call`. Positions come from the game's placement
  data. A route used for the Kokiri Forest save: start `[10.0, -1.0]` (in the stream beside the spawn), then
  `[[-29.5, 5.9], [10.0, -1.0]]` (Saria's placement and back): about 1,550 frames, crossing the stream bed twice.
- `at_end`: steps from `../speckcheck/speckhunt.py`: window-capture bursts scored by `whitecount.py` with a sheet
  and a GIF, debug-server calls, shader-reject groups. `flicker` and `capture` run at the spawn instead.
  `../speckcheck/speck_report.py RUNS_DIR` prints one verdict line per run.
- `walk_shots`: with a sheet, a GIF and the white share per frame (`walk_white_pct`). It changes the walk (on
  2026-11-17 Link ended 9 m short of the cave wall with it), so never combine it with `at_end`.
- `end_white_max`: below `picture_metrics`' own 15 %: the picture counts as corrupted above it. `config.json` sets
  1.0 for runs of the default save (a clean Kokiri Forest scene scores 0.0; the canopy shards of KNOWN-ISSUES KI-29
  score 2.6-2.8); a run of another save has no such limit unless its spec gives one. The end picture shows one
  view: corruption that needs a particular object on screen is missed when Link ends facing away from it (one of
  the KI-29 boots ended facing a rock wall and scored 0.0). To catch that, run `tools/speckcheck/shotwatch.py`
  beside the batch; its captures cost about 50 ms each inside Lichii (two a second raised walk p95 by about 3 ms
  and p99 by 5-13 ms), so not beside a timing run.
- `cube_check`: N frame captures in a row after the end picture, read for the 128x128 lighting cube the game
  redraws one face a frame; a value over 50 in it marks the run corrupt (`cube_max` in `picture`). It catches the
  corrupted-lighting boots of [KNOWN-ISSUES](../../KNOWN-ISSUES.md) KI-29 whichever way Link faces: the end
  picture alone flags such a boot only when it shows the big tree at the spawn (two of the four bad boots seen
  scored 0.0 % white). **Off by default** (`"cube_check": 0` in `config.json`): it adds about a minute and 1 GB of
  captures to every run, and the fault was seen in 4 of about 120 boots, all on 2026-11-19. Turn it on again:
  - for every run of the default save, with `"cube_check": 8` in `config.json`, when a corrupted-lighting boot is
    seen again (white or multicoloured shards in the canopy, grass lit bright yellow, or an end picture over the
    clipped-white limit), and for as long as that fault is being chased;
  - for one batch, with `"cube_check": 8` in its spec entries, when a comparison must not include a corrupt boot
    (validating a change to the pinned build) or when lighting or texture corruption is what is being debugged.
  When the run scores clean, its cube-check captures (about 1 GB a run) are deleted after scoring; `result.json`
  keeps the verdict, the largest value (`cube_check.max`) and `captures_deleted_mib`.
- `on_corrupt`: collected while the game is still up. `true` runs `config.json`'s steps (a GPU trace, four frame
  captures with sampled textures and a bug bundle: about 2.5 minutes a run and about 1 GB a capture; twelve took
  21 GB), a list runs those steps (the same kinds as `at_end`'s). Every run's `result.json` gets `picture`
  (`clipped_pct`, `vivid_pct`, `corrupt`: clipped over 15 % or vivid over 0.15 %, from `picture_score.picture_metrics` on
  `run-stand2.png`); a corrupt one is also printed as `CORRUPT PICTURE`.
- `hold`: while it is held the session file exists ("The held game" below): main's address, Link's object, the run
  folder, the SD card folder, the Lichii (`lichii_pid`) and the attempt (`"1/1 retry"` after a crash; a client that
  sees either change is driving a new game). If Lichii dies while held, a file of the same name ending in `.died`
  appears at once, with the pid, how long it was held and the newest Lichii crash report; `"hung": true` and
  `stacks` instead when the harness killed it for presenting no frames (`stall_s`).

### What a run reports

A bounce walk that stands still for three chunks in a row (Link in an NPC dialog, or stuck where a turn does not
free him) is marked: `walk_stalled` in `result.json` and in the run's line, and `WALK STALLED` printed, because its
frame times from there are not a walk. A walk that moves Link less than 0.5 m in all fails the run. A run whose
Lichii dies without being told to (`killed externally`), that hangs at boot (`error: hung`), or that ends early with
the guest's own crash in the log ("Unhandled guest exception" from the Hypervisor backend, "Cannot execute
instruction at unmapped address" from the JIT: outcome `error: guest crashed`) is retried once.

Each run folder holds `result.json` (frame statistics per phase, boot and load times, build counts, positions, the
picture score), the per-present clock `frames.bin`, `eden_log.txt`, screenshots, and on failure a stack sample or
screenshot.

### Cold boots

A boot is cold when Metal has to compile the shaders again instead of reading them from its cache: minutes instead
of seconds, and stutter while the rest compile. Its boot, load and frame-time numbers are not a warm run's, so each
run says which it was. `result.json` gets `cold` (true or false), `cold_reasons`, and `metal_cache`: the macOS
build, the cache of the app that booted before and after the run (bundle id, folder, size, stamps), and how many
builds Metal's compiler did for this Lichii during boot and load (`compile_requests_boot_load`) and over the whole
run (`compile_requests_run`), counted from the system log. The run's line prints `COLD` with the reasons, and when
the cold boot is known before it starts the window title says so from the first second. The reasons:

- `empty Metal cache`: the app never ran, or the spec set `cold_metal_cache`. A new test app's first boot is always
  this: its bundle id has no cache yet, and a copy of the pinned app's cache does not help (Metal compiled 2,719
  shaders with the copy against 2,724 without, run ab-20261127-194647, local run data, not tracked). Its second
  boot is warm.
- `Metal cache reset (macOS update)`: a macOS update changes the stamp in the cache's `.list` files and Metal drops
  every entry written under the old one. The harness sees it beforehand when another Lichii app's cache, written
  later, carries a different stamp, and afterwards when the stamp changed during the run.
- `N shaders compiled during boot and load`: more than 500 compiler builds, whatever the cause.

`python3 metalcache.py [APP …]` prints the same check for an app without booting it.

A boot that follows an interrupted one is the opposite trap: Lichii then builds none of the pipeline file's
pipelines (its guard against a pipeline that crashes the boot; the log says "building none at boot this time"). It
reaches the title in seconds and compiles nothing, so it looks warm, and the boot after it builds everything.
`result.json` records it as `pipeline_boot` (`in_file`, `built`, `skipped`) and the run's line prints
`PIPELINES NOT BUILT`.

After a macOS update, or with a new build, have the cold boot outside any measurement:
`harness.py warm [--app APP] [HOME …]` boots each data root once (none named: the real folders) with profile
`boot`, under the emulator lock, which it takes itself, and boots a root a second time when its first boot built
no pipelines. `./build.sh install` runs it after installing.

### Judging a change by frame times

`./harness.py accept RUNS_DIR CONTROL_PREFIX CHANGE_PREFIX [--phase walk]` (`accept.py`) applies the pinned build's
frame-time rule to paired runs (`route-off-1` with `route-on-1`, and so on; run the pairs alternating, on a fixed
route). For p50, p95 and p99 of the phase, a pair's ratio is (60 − fps of the control) ÷ (60 − fps of the change):
how much of the shortfall from 60 fps the change closes. The change is accepted when the one-sided 90 % lower
confidence bound of that ratio (Student t on the pairs' log ratios) is above 1.1 for at least one of the three, the
mean ratio of none of the three is below 1.0, and no picture scored as corrupt. A percentile whose control is within
2 fps of 60 is at the target and is not scored, which is why the stand in Kokiri Forest cannot be used. Three pairs
settle a large effect; add pairs only when a mean is above 1.1 and its bound is not.

### A private data root

A run can use its own copy of Lichii's folders, so a test build never touches the real config, saves, logs or
shader caches: `"home": "DIR"` in a spec entry, or `OOT26_LICHII_HOME=DIR` for every run without one. Lichii is
then started with `XDG_CONFIG_HOME=DIR/config`, `XDG_DATA_HOME=DIR/share` and `XDG_CACHE_HOME=DIR/cache`; it appends
`lichii` to each (`src/common/fs/path_util.cpp`), so its folders are `DIR/config/lichii`, `DIR/share/lichii` and
`DIR/cache/lichii`. Everything the harness reads or writes moves with it: the config it rewrites and restores, the
master (`DIR/config/lichii/qt-config.ini.harness-master`), the log, and `save_dir` (resolved under
`DIR/share/lichii`). A run refuses to start when the private config or master still names a path in the real
folders, or when its working directory holds a `user/` folder (Lichii's portable mode, which would win).

Make one from the real folders, with Lichii closed:

```bash
harness.py home make DIR                      # shader caches left empty: the first boot takes about 5 minutes
harness.py home make DIR --with-shader-cache  # also the game's shader cache folder, as APFS clones (cp -c)
```

It copies `qt-config.ini` and `custom/`, the NAND (`nand/`: saves and system files), the practice tool and its data
(`load/0400486024DEC000/`, `sdmc/`), and `keys/`; the master is the real harness master when there is one (else it is
made from the copied config, after the settings check). Every setting pointing into the real folders
(`[Data%20Storage]` `nand_directory`, `sdmc_directory`, `load_directory`, `dump_directory`, `tas_directory`, the
screenshot folder) is rewritten to the same place in `DIR` and printed. The real folders are only read.

Not moved by a private root: the emulator lock (`~/.local/share/lichii/verify.lock`, shared on purpose: one emulator
at a time), and macOS's Metal shader cache (`$(getconf DARWIN_USER_CACHE_DIR)/io.github.zortos293.lichii/`, which
belongs to the app's bundle identifier, not to Lichii's folders).

### Debugger runs (`jsdbg`)

`"jsdbg": "attach"` or `"arm"` starts the lldb logger `bp_logger.py` once Lichii waits for a debugger (with
`use_gdbstub=true` in `cfg`); `"arm"` also sets its per-frame breakpoints once the game has settled, through the
logger's interrupt file `jsdbg.int` (its one interrupt of the boot). The logger,
a spec that holds a game for breakpoint work, and the rules for using lldb on this stub are in
[`../lldb/`](../lldb/README.md). No measurement needs it.

## The held game

Most work with the game is not a measurement: a person plays, or a script drives one booted game. These commands
boot, load a save and hold the game, each under the emulator lock, and stop Lichii when the hold ends:

| Command | For |
| --- | --- |
| `./harness.py play [--save NAME] [--pad NAME\|FILE]` | A person. Player 1 is bound to a controller (`pads/NAME.json` or a JSON file, default `pro2`: a Switch 2 Pro Controller over USB); the hold lasts up to 90 minutes |
| `./harness.py hold [--save NAME] [--title TEXT]` | Scripts. Run it in the background, then `./harness.py wait`, also in the background, says once when the game is held |
| `./harness.py check [--plugin DIR] [CHECK …]` | A sloperinaGZ build: boots, runs `plugin_checks.py`'s checks (all the standard ones, or those named), scores an end picture, stops. Exit 0 on pass |
| `./harness.py each --boots N -- CMD …` | An experiment repeated on fresh boots: `CMD` runs once per boot with the game held (`OOT26_BOOT` is the boot's number, `OOT26_LABEL` the run's label) and the game is rebooted after it exits; a `CMD` still running 10 s after its game's hold ended (`--max-s`, or Lichii gone) is killed, with its process group, and the harness says so. `--spec SPEC.json` in place of `--boots`: one boot per entry of a spec file, each with its own `cfg`, `env`, `save`, `app` and `home`. An entry with its own `home` is booted as `--root` that folder would be: the pinned app unless the entry names one, and `--plugin` installed in that folder too |

All four take `--root gold` (the real folders and the pinned app), `--root play` (the default) or a data root's
path; `--app APP` for another Lichii build on its own root; `--plugin DIR` to install a sloperinaGZ build first
(`subsdk9`, its `.ips` files, `remote.py`; never on gold; the folder is copied when the command starts, so a build
that finishes while it waits for the lock does not change what is tested); `--save`, `--title`; `--max-s`, the
longest hold (`play` 5,400 s, the others 1,500 s); `--lock-wait S`, how long to wait for the lock (default 7,200 s).

The play root is `~/.local/share/oot26-play/home` (`$OOT26_PLAY_HOME` names another): a private data root made
from the real folders the first time, booted with the test app `play` (the pinned app under its own bundle id, so
the root's shaders fill their own Metal cache). Every held game on it starts from the real save folder's
`account.sav` and `option.sav`, with the sloperinaGZ build of the real folders unless the command names one with
`--plugin` (a test build does not stay for the next command), and has remote control on for the run.

Clients of the held game, from any folder (no `cd`: `tools/harness/harness.py do …` from the repository works) and
without the lock:

| Command | Does |
| --- | --- |
| `./harness.py status` | The session file, the UI state (which of the game's UI screens are open, and the scene) and the lock; exit 1 when no game is held |
| `./harness.py wait [--timeout S]` | Returns when a game is held, waiting up to 900 s: run it in the background, and it says once, when the game is held |
| `./harness.py do [--quiet] LINE …` | Sends a sloperinaGZ remote-control script and prints each line's result as it comes (`--quiet`: only the last, and any refused line) |
| `./harness.py menu …`, `./harness.py shot …` | `menu.py`, the practice tool's menu with real presses: `state`, `goto PATH…` (the cursor on an item, opening the menu if needed), `press BUTTON…`, `close`, `shot OUT.png`, `do LINE…`, several joined by `--`; and `shot.py` (Link at a named spot, photographed; it warps him there and leaves him there) |
| `./harness.py release` | Ends the hold; the harness then stops Lichii |

**`do`, `menu`, `shot`, `status` and `release` each end within 50 s by themselves**, so they need no `timeout`,
no `cd` and no `2>&1 | tail`. A quick step (a press, a picture, a `status`) runs in the foreground, where its
answer comes back at once. `--within S` (or `$OOT26_CLIENT_S`) gives one command another limit, the whole of it: a
`do` script, a `menu` with all its `--` groups, a `shot` with its warp. A script that needs longer than a minute (a
long `wait until`, a `talk max 4000`, a `shot` that warps) takes `--within S` and runs in the background, where it
says once, when it ends. Every failure is one line on stderr, and the exit code says which kind it was:

| Exit | Means |
| --- | --- |
| 0 | Done |
| 1 | The game refused: a line answered `err`, a menu item that isn't there, no held game |
| 2 | No answer: the script wasn't taken or didn't end, the debug server didn't answer or couldn't be reached |
| 124 | Out of time: the line says where it stopped (which `menu` group, which were done, where the menu is) |

A script the game never took is removed when its command gives up, so it does not run later. One the game did take
goes on running there (the plugin has no cancel; "The practice tool" below), and the next script waits until it
ends. `menu goto` starts from wherever the menu is, and `shot` skips its warp once Link is in the spot's map, so
after a 124 the same command (or the `menu` groups not done) can simply be run again. To chain `do` lines and menu
steps with one limit, stopping at the first failure, put them in one `menu`:
`./harness.py menu do "addrow cheats/magic" -- goto settings "add menu rows" -- shot out.png`.

The limit belongs to the command line only: `session.attach()` in Python, and `each` and `check`, have none.
`wait` has its own, `--timeout S` (900 s).

In Python, `session.attach()` gives the same game: `.pos()` (Link's position from memory), `.call(method, …)` (the
debug server, with main's address already set), `.do(line, …)` (a remote-control script), `.release()`. The session
file is `~/.local/state/oot26/session.json`; there is at most one, because one emulator runs at a time.
sloperinaGZ's `remote.py` is not in this repository: it comes from the `--plugin` folder, else from the `tools/`
folder of a sloperina clone: set `$SLOPERINA_REPO` to it (default `~/projects2/sloperina`). A session file whose
Lichii is no longer running, left by a harness that was killed, counts as no held game and is removed when read.

## The lock

Only one emulator may run at a time: two spoil every measurement, and there is one config and one shader cache. The
code is `lock.py`; every harness command that boots takes the lock itself.

- The lock is the directory `~/.local/share/lichii/verify.lock`. `mkdir` either creates it (you own it) or fails
  (someone else does), so taking it is atomic. `owner.json` inside holds the owner's pid, label, start time, the pid
  of the Lichii it started, and the lease.
- **The lease.** A lock is valid for 30 minutes from its owner's last sign of progress. The harness renews it at
  every step it reports (boot progress, menus, each phase), so a batch of any length keeps the lock while it works,
  and a run that hangs gives the emulator up after 30 minutes. Change the length, between 5 and 90 minutes, with
  `--minutes M` on `lock run`, `"lock_minutes": M` in a spec entry, or `OOT26_LOCK_MINUTES`. A held game has 45
  minutes (`play`: 90), renewed while its Lichii runs, so `--max-s` is what bounds a hold. A command that runs under `lock run` and reports nothing has the lease from its start: give
  a long one a longer lease, or have it call `./harness.py lock renew` as it goes.
- **Who may take a held lock.** Whoever wants the lock waits while the lease is valid, checking every 10 s: up to
  `--lock-wait S` seconds for the commands that boot (default 7,200), `--wait S` for `lock run` (default 1,800). It takes the lock over when the owner's pid is dead, when the directory has had no `owner.json`
  for 60 s, or when the lease has run out. Taking over from a live owner is an eviction: the owner and its command
  get SIGTERM (the harness then kills its Lichii and puts the config back), and after 25 s whatever is left is
  killed, including the Lichii the owner recorded.
- **Breaking a lock by hand.** `./harness.py lock break --reason "why"` evicts the holder now, whatever its lease
  says. It is for a holder that is plainly stuck or wrong (a hung boot, a run started by mistake, a batch that must
  give way). Look first: `./harness.py lock status` shows the owner, its label, how long is left on the lease and
  its Lichii. Every eviction and its reason is written to `~/.local/share/lichii/verify.lock.log`.
- After taking the lock, the taker also checks for any running process named `lichii`. If one is running, the
  harness did not start it: the taker releases the lock and waits. A Lichii that holds no lock is yours to judge: a
  session the owner of the machine is playing is left alone; a leftover from a crashed script can be stopped with
  `kill -9`.
- Released on every exit, including SIGTERM and Ctrl-C (it stops its command and its Lichii first; a Lichii its
  command recorded and left running, because the command was killed or crashed, is killed too). Release removes
  the directory only if `owner.json` names this process.
- `lock status` exits 0 when the lock is free, 1 when it is held, 2 when it is held but stale or past its lease.
- Anything else that starts Lichii must run under the lock too: `./harness.py lock run -- COMMAND`. A script that
  kills running emulators without holding the lock would kill a measurement in progress.
- `touch PAUSE` in this folder makes every taker wait, outside the lock, until the file is removed.

## The ports

A boot listens on two local ports: the debug server on TCP 6545 and the frame hook on UDP 26799. Neither is fixed.
Before Lichii starts, the harness takes each usual port when it is free and the next free one above it when it is
not, passes them to Lichii (`EDEN_NX2_DEBUG_SERVER`, `VERIFY_PORT`) and writes them to
`~/.local/state/oot26/ports.json` (`$OOT26_PORTS` names another file). `debug_server.py` and the hook's client read
that file, so every script follows the boot without knowing the number. A boot that moved says so in one line:
`debug port 6545 is held by lichii pid 74930 (exiting, cannot be killed; ...): using 6546`.

This exists because a killed Lichii can stay behind for hours in the "exiting" state (`ps` STAT `?Es`, no memory):
`kill -9` does nothing to it, `pgrep` does not list it, and it keeps its listening ports until the Mac restarts.
With fixed ports every later boot then failed with "Debug server cannot listen on 127.0.0.1:6545: Address already
in use". Such a process needs no attention now: the next boot goes round it, and goes back to the usual ports once
they are free.

Not covered: the GDB stub's port 6543 (`use_gdbstub`, the lldb route) is set inside Lichii's own config, so a
debugger run still needs that port free.

## The frame hook

`frame_hook.m`, built to `build/libverifyhook.dylib` by the harness when it is missing or older than its source, is
loaded into Lichii with `DYLD_INSERT_LIBRARIES`. This works because Lichii copies are ad-hoc signed with no hardened
runtime. The hook removes itself from the environment, so Lichii's child processes do not load it.

- **Frame clock.** It swizzles `-[CAMetalLayer nextDrawable]`: MoltenVK takes one drawable per presented frame.
  Each call appends a timestamp to the run folder's `frames.bin`. The counts agree with Lichii's own `last 600
  presents` averages (stock, standing: hook 47.72 ms, Lichii 47.62 ms).
- **Lichii stays behind your work.** A started Lichii would take the keyboard from the app in front. Unless the
  spec says `"front": true`, the hook makes Lichii's own calls to activate itself do nothing, orders its window in
  without making it the key window, and, if the system activates Lichii during its first 30 s anyway, gives the
  focus back to the app that was in front. A click on Lichii's window brings it forward as usual. Checked on
  macOS 27.2.1 (2026-11-29): the app in front kept the focus through a whole boot, load and checks, and with
  `--front` Lichii took it within a second; a measured run behind another app's window walked at a 18.08 ms p50
  (run ab-20261129-170949, local run data, not tracked).
- **Screenshots, without the screen or focus.** A process may capture its own windows without the Screen Recording
  permission. So the hook captures Lichii's main window from inside, with `CGWindowListCreateImage` on its own
  window id. This works while the window is behind other windows; a minimised window or one on another Space was
  not tried. The window is captured at 1x (1280 points wide).
- Control is UDP on `127.0.0.1`, port 26799 unless that is held ("The ports"): `count` returns the frame count, `shot <path>` writes a PNG, `title <text>`
  sets the window title.

## The practice tool

The game in this setup has the practice tool sloperinaGZ installed ([PracticeROM/sloperina](https://github.com/PracticeROM/sloperina),
built on 2026-12-10 from upstream `master` at `0422a6a`, 0.0.18; its files are in Lichii's
`load/0400486024DEC000/sloperinaGZ` and `sdmc/sloperinaGZ`, installed as its INSTALLATION.md says, with the build line
in `sloperinaGZ/subsdk9-build.txt`). An earlier release is rebuilt from its tag in the sloperina repository. The smoke test with this
build (run ab-20261210-205014) walked at 18.6 ms and stood at 17.1 ms (p50); with 0.0.16 plus six commits (`1bac3c2`,
run ab-20261129-123438) it was 18.5 and 17.1 ms, with 0.0.14 (run ab-20261126-112724)
it was 18.9 and 17.5 ms, with 0.0.13 (run ab-20261126-080917) 18.6 and 16.9 ms, and the 2026-11-19 runs with 0.0.9
gave the same. sloperinaGZ reads the owner's `settings.ini` (version 1) and updates it in memory (to version 2 since
0.0.16) at each boot; the harness puts the file back after each run. The harness reads game state from memory
and does not need the tool, except for `variants` (its position save and restore, R + D-pad up / down) and
`flicker` (which hides its watch panel). The numbers in this repository were measured with it installed, and with
its remote control on (`remote_control=1` in the owner's `settings.ini`). Remote control costs no frame time that
one run each way can show (pinned build, 300-frame phases, p50 in ms):

| Run | Walk on | Walk off | Stand on | Stand off |
| --- | --- | --- | --- | --- |
| 2026-11-29, first (its folder was not kept) | 18.38 | 18.56 | 17.24 | 17.19 |
| ab-20261129-144451 (local run data, not tracked) | 18.96 | 18.52 | 17.45 | 17.49 |

In the second run the `remote-on` boot had the canopy shards of KNOWN-ISSUES KI-29 (the harness marked its picture
corrupt); its frame times are in line with the others.

A held game sets `remote_control=1` for its run whatever the owner's file says (the spec key `tool`). Remote
scripts are answered from the game's first frames, before a save is loaded: on the play root a script sent during
boot got its `status` back at game frame 11, with no map and the game not yet held.

The plugin runs one script at a time and has no cancel. When `harness.py do` gives up on the PC side after the
game took the script ("is still running in the game"), the plugin goes on running it, and every later `do` waits
behind it until its last line is over; a `wait until …` that never comes true takes its `max` (1,800 frames by default) each. Give such lines a
short `max`, and keep scripts whose waits may fail short.

For each run the harness switches off the tool's binds that collide with buttons it presses, and puts the tool's
`settings.ini` back afterwards (the owner's file is kept beside it as `settings.ini.harness-saved` during the run).
One bind collides: since 0.0.9 the right-stick click is the tool's "ragdoll" command, which knocks Link over, and
the harness clicks the right stick to put the camera behind Link whenever it turns him at a wall. Runs made with
0.0.9 before this was handled (2026-11-19, run ab-20261119-053233) have Link lying on the ground for part of the
walk and are not valid; walks with no turn are unaffected.

## Rules the harness follows

From what went wrong: game state comes from memory, never from screenshots; `main`'s address is read from each
boot's log (ASLR); several spec files go in one `harness.py run` call, not in separate waiters that watch for the one before to end
(they match their own command lines); a debugger attaches only once the guest is held.
