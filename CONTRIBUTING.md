# Contributing

This repository is one person's research build, shared so others can learn from it, rebuild it and check it. Questions,
reports from other Macs and corrections are welcome. Words you don't know are in [GLOSSARY.md](GLOSSARY.md).

## Asking a question

Use [Discussions](https://github.com/SokolskyNikita/oot26-on-mac/discussions): "does it run on my M1?", "why
is this patch needed?", "how do I read this table?". Issues are for something that is wrong.

## Reporting a problem with the build

First check [KNOWN-ISSUES.md](KNOWN-ISSUES.md): it lists every fault known in the pinned build. If yours is not there,
open an issue with:

- your Mac (model and chip, memory) and macOS version;
- the game version (the build is tested on 1.1.1 only) and what you did (where in the game, what happened, how often);
- the commit of this repository you built from (`git rev-parse --short HEAD`) and the output of `./build.sh versions`;
- whether your settings match [config/settings.txt](config/settings.txt), and any switches you set;
- for a crash, the end of Lichii's log (`~/.local/share/lichii/log/eden_log.txt`) and the newest
  `~/Library/Logs/DiagnosticReports/lichii*.ips`; for a wrong picture, a screenshot.

A fault that stock Lichii has as well belongs upstream, in [Lichii](https://github.com/zortos293/Lichii) or
[MoltenVK](https://github.com/KhronosGroup/MoltenVK); say in the issue if you have checked.

## Sharing a measurement from your Mac

Every number here comes from one M4 Pro, so numbers from other Macs are the most useful thing you can add. The
harness sets up and measures the same way on any Apple silicon Mac: follow
[tools/harness/README.md](tools/harness/README.md), "Setting up on a new machine", then run

```bash
cd tools/harness && ./harness.py run specs/smoke.json
```

and post the line it prints for the `smoke` run (boot, load and the stand / walk / stand2 medians) in Discussions,
with your Mac, macOS version and the commit you built. Close other programs first: frame times are only comparable on
a quiet machine.

## Pull requests

Welcome for:

- corrections to the write-ups, and anything that is unclear or out of date;
- fixes to the harness and the other tools, with `python3 -m unittest discover -s tools/harness/tests` passing;
- new findings, as a short write-up that says what was measured, on what, and how.

A change to the pinned build itself (a patch added to the series, a new upstream commit) has to show a clear gain
over the current build, measured with the harness and with the pictures looked at: the rule is in
[README.md](README.md), "Changing the pinned build". Open an issue or discussion first, so the measurement can be
agreed before the work.

Write-ups here state what is true now, mark each claim as measured or read from code, and give the numbers they
rest on.

## What never goes in

No game files of any kind: no dumps, keys, firmware, extracted shaders or textures, saves or captured game data
beyond screenshots. Don't attach them to issues either, and don't ask where to get them.

## Licence

The scripts and write-ups are MIT ([LICENSE](LICENSE)). A patch to Lichii is under GPL-3.0-or-later and a patch to
MoltenVK under Apache-2.0, like the projects they change. By sending a contribution you agree it is under the same
licence.
