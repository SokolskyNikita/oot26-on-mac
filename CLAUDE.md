# Working in this repository

A pinned, rebuildable build of the Lichii emulator for the 2026 Switch 2 remake of Ocarina of Time on an Apple
silicon Mac, with its patches, measurement tools and research. Start with [README.md](README.md). What is in the
build and what was tried: [TRACKER.md](TRACKER.md). What is wrong with it: [KNOWN-ISSUES.md](KNOWN-ISSUES.md).

## Running the emulator: the rules

1. **Use the harness, not a hand-rolled launch.** `tools/harness/harness.py` is the one command:
   `run SPEC.json` boots the game, loads a save by name, drives it, measures, scores the picture and restores the
   config; `hold`, `play`, `check` and `each` keep one game up for scripts or a person. Read
   [tools/harness/README.md](tools/harness/README.md) before the first run. Write a new spec rather than a new
   launch script.
2. **One emulator at a time: the lock.** `~/.local/share/lichii/verify.lock` is held by whoever runs Lichii.
   Every harness command that boots takes it. Anything else that starts Lichii runs as `tools/harness/harness.py lock run -- COMMAND`. Check
   with `tools/harness/harness.py lock status` before starting. By default, wait for a held lock: the holder is
   probably someone's useful run. The lock has a lease (30 minutes from the holder's last sign of progress, 5 to 90
   by choice), and a taker evicts a holder whose lease has run out without being asked.
   **Exceptions happen.** A holder can hang, loop, or have been started by mistake, and waiting out a lease then only
   loses time. When the evidence says so (`lock status`, the holder's label and age, a log or window that has not
   moved, an owner that is your own earlier run), evict it with
   `tools/harness/harness.py lock break --reason "what you saw"`, which stops it in order and logs the reason, rather
   than with a bare `kill` or by deleting the lock folder. Say in your report that you did and why. The same
   judgment applies to a Lichii that holds no lock: leave one the owner of the machine is using, stop a leftover
   with `kill -9`.
3. **Input goes through Lichii's debug server or sloperinaGZ's remote control.** Inside a run the harness sends
   buttons and sticks with the debug server's `input` and `input_sequence` calls (`tools/harness/debug_server.py`); a held
   game (`harness.py hold`, `play`, `check`, `each`) takes remote-control scripts with `harness.py do`. No
   controller server is needed. What each of the two can do and which to use when:
   [tools/harness/README.md](tools/harness/README.md), "The debug server and sloperinaGZ".
4. **Game state comes from memory, never from a screenshot.** Screenshots are for checking the picture afterwards,
   and they must be looked at: picture corruption does not show in the logs.
5. **Only the pinned app on the real folders.** `build/app/lichii.app` (the same as `/Applications/lichii.app`) is
   the only app that may run against `~/.config/lichii`, `~/.local/share/lichii` and `~/.cache/lichii`. A different
   Lichii build, or a MoltenVK library with a different pipeline cache id, makes the next boot translate every shader
   again (about 330 s), and so does coming back. Any other build runs in a private data root (`"home"` in the spec)
   and with its own bundle id: `tools/harness/harness.py apps make NAME --home` makes both.
6. **Never execute a Lichii binary directly**, not even with `--help` or `--version`: it opens the GUI, rotates the
   log (a run in progress then never sees its boot line and stalls) and rewrites the config. `eden-cli` is only run
   by `tools/statecheck/record.sh` and `tools/speckcheck/replay.sh`, which give it a private data folder;
   `eden-cli --help` rotates the real log too. To learn a build's version, read the first line of a run's
   `eden_log.txt`, run `strings` on the binary, or ask git; for `eden-cli`'s options, `strings` it or read Lichii's
   `docs/nx2/gpu-trace.md`. Whenever something other than the harness starts Lichii, say why.
7. **Stop Lichii with `kill -9`**, as the harness does: `pkill -9 -f '[l]ichii.app/Contents/MacOS'`, or
   `harness.py lock break --reason "…"` for a lock holder. The Quit menu needs a confirm dialog and rewrites the config, and
   SIGTERM is ignored while the GDB stub has the guest suspended. A killed Lichii can stay behind as an
   "exiting" process (`ps` STAT `?Es`) that no signal reaches and that keeps its ports until the Mac restarts:
   leave it, the harness boots round it ([tools/harness/README.md](tools/harness/README.md), "The ports").
8. **Long commands run in the background** with a shell `timeout`; a build or a harness batch is never run in the
   foreground with a raised tool timeout. Emulator runs fail silently (a hung guest or a stuck stage neither exits
   nor logs an error): watch a background run stage by stage (boot line, title, save loaded, in game) instead of
   waiting for it to exit. The held game's clients `harness.py do`, `menu`, `shot`, `status` and `release` end
   within 50 s by themselves and say why they stopped (exit 1 refused, 2 no answer, 124 out of time), so they need
   no `timeout`, `cd` or `2>&1 | tail`: a quick step runs in the foreground, a longer script takes `--within S` and
   runs in the background, and so does `wait`, which says once when the game is held
   ([tools/harness/README.md](tools/harness/README.md), "The held game").
9. **The debug server answers one request at a time:** no memory reads while an `input_sequence` runs, and 1-frame
   `input` calls step every 2 presents.
10. **Every run says what it tests** in its window title: the spec's `desc` (or `--title`), written as "what build |
   which checks or what is measured", most important words first.

## Investigating

- **A fault gets its root cause, not a workaround.** For an emulator or rendering fault, keep going until a test
  shows the mechanism, fix it in the source, verify at the same spot, and leave a write-up that says how to
  diagnose this class of fault (tools, order of tests, traps). A switch that hides the fault is evidence about the
  cause, not an outcome; switches used as experiments are fine.
- **Performance experiments run as screening batches:** one control, then every experiment once. A single run shows
  only effects larger than the run-to-run spread, so state that spread, drop what does not clear it, and repeat
  (pairs, more controls) only for an experiment whose single run shows a big gain.
- **A slow frame time may be App Nap,** not the change under test: a run with a median near 50 ms, or thirds that
  disagree, is suspect ([KNOWN-ISSUES.md](KNOWN-ISSUES.md), KI-12). Confirm with `metalperftrace collect --last 20m
  DIR`, then `metalperftrace overview --json FILE.atrc`: per pid, `CPU P-Core User Time / CPU User Time` is 93–97 %
  in normal runs and 51–66 % in demoted ones.
- **An unexpected cold boot** (about 330 s) has two known causes: an app with another MoltenVK cache id on the same
  folders, or a macOS update, which resets every Metal cache. Check both (the harness README, "Cold boots") before
  touching a cache, and never delete or move the Metal cache to "fix" one.
- **Frame times are valid only on a quiet Mac.** The lock covers Lichii, not builds: check that no CPU-heavy build
  or sweep is running before a measured batch. Don't use parallel pipeline loading
  (ours, or MoltenVK PR 2905): it corrupted the picture in 2 of about 9 runs.

## Changing the pinned build

A new base (another Lichii or MoltenVK revision, or a re-pinned series) needs a clear gain over the installed
build: frame times accepted by `tools/harness/harness.py accept` (the rule is in
[tools/harness/README.md](tools/harness/README.md), "Judging a change by frame times"), 20 % faster loads, or a
visible fault fixed. "As good as gold" is not enough. Say beforehand which gain it should bring, and recommend
against promoting when none is met. Small fixes to the current series are not new bases. What is kept from older
builds: `build/keep/README.txt`.

A change is a commit on branch `gold` in `build/src/lichii` or `build/src/moltenvk` (author date equal to committer
date, so `build.sh` reproduces the commit id), a re-export of the patch series, new ids in `versions.lock`, a row in
`TRACKER.md`, and a comparison against the installed build in the harness with the pictures looked at. A MoltenVK
change that touches shader translation also needs a new `MOLTENVK_CACHE_ID`. `./build.sh install` is the only way the
app in `/Applications` changes; it ends with a warm-up boot (`tools/harness/harness.py warm`), which is also the step to
run by hand after a macOS update, so that the cold boot is not a measured one.

`./build.sh app` does not reproduce the installed app byte for byte. The installed binaries (2026-12-15) were built
from trees identical to the pinned ones, but on working branches with other commit ids: Lichii's window title and
log say `ecc580dcd9-final`, where a build from `patches/` says `f009929c14-gold` (`versions.lock`). To change only
MoltenVK, copy the installed app, replace `Contents/Frameworks/libMoltenVK.dylib` (ad-hoc signed), then
`./build.sh install`. Compare the binary's checksum with `/Applications` (`GOLD_LICHII_SHA1` and
`GOLD_MOLTENVK_SHA1` in `versions.lock`) before trusting `build/app`, and check the Lichii build tree was built from
the pinned commit.

## Where things go

- A finished result: a write-up under `research/<topic>/`, stating what is true now, not how it was reached.
- Unfinished work: `wip/<topic>/`, large local data in its git-ignored `local/`.
- A fault of the pinned build: a row in `KNOWN-ISSUES.md`. An experiment or an idea: `TRACKER.md`.
- Run data stays in `tools/harness/runs/` (not tracked); cite it as "run ab-… (local run data, not tracked)".
