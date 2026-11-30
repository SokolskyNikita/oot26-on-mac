# The game's random generator and Lichii's `rng_seed`

## The generator

The game's AI and script random queries (`QueryMathRandomF32` at main+0x2A58760, `QueryMathRandomInRangeF32` at
main+0x2A58BC0 and others in Kabosune's `e0f3ccfa-commands.csv`) draw from one global sead::Random, an
xorshift128: the pointer is at main+0x4E7F788 (through the GOT entry main+0x4C7DF08), the state is four u32 at that
pointer (`x ^= x << 11; … w ^ (w >> 19) ^ t ^ (t >> 8)`). The draw is inlined in about 100 places. In play it
draws about 878 numbers a frame (26,311–26,387 per 30 frames, standing in Kokiri Forest).

46 places hold sead's seeding constant 0x6C078965 (`movk #0x6c07`). Which one seeds the global generator, and from
what, is not found: no direct store to main+0x4E7F788 turned up in a static scan.

## `rng_seed` does not make it repeat (2026-11-29)

`spec.json`: four held boots, two with `rng_seed_enabled=true, rng_seed=12345`, two without; `probe.py` read the
state six times after the load; `compare.py` stepped each run's first state forward 20 million draws (about 22,800
frames) looking for any sample of the others.

- Seeded boots loaded main at 0x80059000 both times (unseeded: 0x80C70000, 0x80050000), as before, and the
  generator object at 0x210a0004a8. Heap objects made during the load do not repeat: Link's actor was at four
  different addresses in four seeded boots (`../walk-repeat/`).
- No run's state was found in any other run's stream, the two seeded boots included. Their samples were 2,213
  frames apart, about 1.9 million draws, well inside the search. So the global stream is not set by the process
  entropy or `spl` that `rng_seed` controls: it is seeded from something else (the system tick is sead's default),
  or seeded again later.

Data: `local/samples.jsonl`. Open: find the seeding (the 46 sites in IDA; or sample the state at the title screen
in two boots, to tell seeding at boot from seeding at load).
