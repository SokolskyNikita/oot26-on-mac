# Does the same input from a load give the same Link?

The test: load the save, wait 1000 frames, hold full forward stick for N frames, wait 200, pause, read Link's
position and rotation from memory. Run on separate boots; "the same" means Link's position and facing.

## Result

**Not exactly.** From the same start, the 500-frame walk ends in one of two places about 0.5 m apart (facing
79.89° or 65.57°), and within each the boots differ by 0.02–0.3 mm. The split is one event: on **walk frame 29**,
about half a second into the run, Link's ground contact comes out different (y 109.929596 against 109.929550,
vertical speed 0.685 against 0.699). Up to frame 28 every boot is bit-identical: position as exact f32 bits, and
his animation (clip frame, frames in the animation state, phase, the animation clock). After frame 29 the boots
fall into two groups that are again bit-identical until a second, smaller split at walk frames 486–496.

What does **not** remove the split (each tried on 3 to 6 boots):

| Tried | Result |
| --- | --- |
| Start at one fixed frame-counter value | split stays |
| Start 1000 frames after the first frame Link has control after the save loads (`boot_script` pause) | split stays; Link's animation is identical at the walk's start in every boot (it begins 45 frames before control, always) |
| The game's global random generator set to one fixed state at the walk's start (`poke`) | split stays |
| The generator set to that state on every frame from the title screen to control | split stays |
| `rng_seed` (fixes `main`'s and the generator's addresses; heap objects such as Link still move every boot) | split stays |
| CPU accuracy Accurate | split stays |
| Single core (`use_multi_core=false`), with or without synchronous GPU | all four boots that loaded took the same branch; end spread 3.7–5.1 mm (second split still there); 2 of 6 failed in the load menus; with the debug-server driver, 2 of 2 stuck at "loading" for more than 600 s |

**What differs between the two groups one frame before the split.** A dump of Link's object graph on walk frame
28 (six boots: four in one group, two in the other; `graphdump.py`) finds about 160 words that agree within each
group and differ between them. Apart from what looks like neighbouring-allocation noise, they are counts and
ids, not positions: a field of 18 against 17 at `[[comp+0x0]+0x358]+0x14c` (`comp` = `[actor+0x270]`), 3
against 4 at `+0x28` of another physics actor reached from Link (`[actor+0x1b0]+0x7c0`, vtable `0x84b45e18`), and a
table of eight 0x60-byte records under `[[actor+0x148]+0x30]+0x70` that is filled in one group and empty in the
other.

The game's physics is Havok Physics 2025.2 (`hknp`, from the paths and class names in `main`). `hknp`'s results
repeat only when bodies enter the world in the same order; the order sets body ids, and those set the order of
pairs and contacts. *Inferred:* the map's bodies are created in an order that depends on host timing during the
load (streaming threads), so the contact sums under Link come out in a different order, which shows on frame 29.
Single core taking one branch every time fits this.

**Havok's body ids differ from boot to boot.** The body table (found in code: `hknpWorld::addBodies`,
`main+0x17c3040`): body = `pages[index / 42] + 0xC0 * (index % 42)`, `pages = *(world + 72)`, the index being the
low 24 bits of the body id; a body holds its rotation (three f32 columns) at `+0x00`, its translation (three f32,
game coordinates) at `+0x30` and its own id (`0x01000000 | index`) at `+0x58`. The game has two `hknpWorld`s, found
by their vtable (`main+0x48b51b0`). On walk frame 28 in six boots (three in each group; `hkbodies.py`,
`bodycmp.py`):

| | World 0 | World 1 |
| --- | --- | --- |
| Live bodies per boot | 446, 432, 432, 418, 418, 425 | 537, 527, 527, 527, 527, 537 |
| Bodies (by exact transform) present in all six | 271 | 384 |
| … with the same index in all six | 6 | 0 |

Link's own four bodies had indices 34–79, different in every boot. So the load creates the world's bodies in a
different order, and a different number of them, every boot. The two outcome groups do not follow any simple
order: no pair of bodies near Link (his own against the ground's, or two static ones) is ordered one way in one
group and the other way in the other. *Inferred:* the result depends on the ids through Havok's internal ordering
(pair caches, hashing), which six boots cannot map out. This is the leading explanation, not a proven one: the
direct test, boots with identical body ids, has not been possible (single core, which took one branch four times
in four, did not get through the load with the debug-server driver: two boots stuck at "loading" for more
than 600 s; the third was stopped).

The game's step is fixed per game frame in these runs: every boot is bit-identical for 28 frames whatever the
host's speed, and the 1000-frame wait ends on the same animation frame.

Raw data: `local/c.jsonl` (one line per boot: mode, label, start state, script answers with the trace),
`local/b.jsonl` (the first gold runs, sloperina script on the real folders), `local/dump28/` (the frame-28 dumps).

## How it is run

- `method_c.py WALK MODE…`, under `harness.py each --spec SPEC --plugin local/plugin-poke2`, one boot per spec
  entry. Modes are in the script's docstring. Spec files: `spec_c2.json` single core, `spec_c3.json` traced,
  `spec_c5.json` and `spec_c6.json` from the load, `spec_c7.json` `rng_seed`, `spec_c8.json` the generator set every
  frame, `spec_c9.json` the object-graph dumps, `spec_c10.json` the dumps with the body tables, `spec_c11.json`
  single core with the dumps (did not load). The from-load runs use the harness's `boot_script` key (`"driver":
  "dbg"`; `wait until map`, `wait until control`, `pause`).
- Data root: `local/home`, a private root made from the real folders with their shader cache (`harness.py home make
  local/home --with-shader-cache`, 4,242 pipelines); a boot takes about 2 minutes. The batches here booted it with
  the `play` test app (the pinned binary under its own bundle id) and with the plugin last installed in `local/home`
  by a `hold --root local/home --plugin …`: `each --spec` did not yet give an entry with its own `home` that home's
  app and plugin (it does since harness commit f63d614).
- `local/plugin-poke2`: sloperinaGZ upstream `master` 1bac3c2 plus two remote-control commands on the local branch
  `local/poke` of the sloperina clone: `poke <addr> <u32>…` (write memory; sent upstream as PracticeROM/sloperina
  PR 65) and `traceaddr <addr[>off…]>…` (memory words, through pointer chains, on each trace line; local only).
- Readers: `tracediff.py`, `worddiff.py` and `spread.py` (`local/c.jsonl`), `graphdump.py A=… B=…` (object-graph
  dumps), `bodycmp.py PREFIX` (body tables). On a held game: `animprobe.py` (finds Link's animation fields),
  `hkbodies.py` (the bodies nearest Link).
- The game's random generator: `../rng-seed/`.
- Lichii's guest clock in multicore mode is the host's wall clock (`core_timing.cpp`, `GetClockTicks`); in single-core
  mode it is counted from executed instructions. Every guest read of the counter goes through `GetCNTPCT` there.

## First runs (gold, real folders)

Six boots through `method_b.py` with `harness.py each --root gold`: 500 frames ended 0.84 mm apart in two boots
and 0.51 m away in the third; 750 frames ended 0.7–10.8 mm apart. Raw data: `local/b.jsonl`.
