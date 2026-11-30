# The game's shader archives and model materials

What the game's shader archives (BFSHA) and model files (BFRES) hold, read on 2026-11-17 to see whether game data
could predict pairs and states better than play does. Four game files were unpacked into a scratch folder (not
kept): `Model.Product.110` bfsha, `MergeShader` bfsha, `ExternalBinaryString.bfres` and one model,
`Model/Land_Deku_Room_A.Land_Deku_Candle_A_01.bfres`. The shader-archive readers are `scripts/decoder/fsha.py`,
`opts.py` and `keys.py` (each takes an unpacked `.bfsha`). Every statement is marked **verified** (with how),
**measured**, **assumed** or **recalled** (from public layouts, not re-read).

## What it says about prediction

- **The full precompiled file already holds every `Model.Product` pair**: its report lists 294,821 predicted
  vertex/pixel records and only 10 pairs without an environment, of 33,253 (**verified**, read from the report). So
  a material reader cannot add recall there; it can only drop records or rank them.
- **The archive is an explicit list, not every combination of options.** Shading model `model` has 243 static
  options, 216 of which take more than one value in the key table, yet only 2,218 distinct static keys exist
  (**verified**, key table). Each static key comes with exactly one skin-weight value (`gsys_weight`) and all 9
  render passes, as if each key were built for one real material on a mesh with a known skin count (**assumed**).
  Decoding every material would then give back about the 2,218 keys the file already holds.
- **The render pass is readable straight from the key table.** The per-draw option `gsys_assign_type` names its
  choices (`material`, `cubemap`, `zonly`, `depthshadow`, `xlu_zprepass`, `visualize`, `dynamic0..3`, `user0`).
  1,857 `Model.Product.110` pairs are used only by `dynamic3` programs and none of them was drawn in the three
  saved caches; dropping them keeps all 682 drawn pairs (**measured**). Dropping `dynamic0`, `dynamic1` or `user0`
  as well would lose 26, 20 and 15 drawn pairs.
- **State is the bigger lever, not pairs.** Model files carry each mesh's vertex layout and each material's render
  state (the candle's strings include `src_alpha`, `one_minus_src_alpha`, `lequal`, `gequal`, `front`, `opaque`;
  **verified**, `strings`), and vertex-side coverage of new compiles is 37% ([precompiled-file.md](precompiled-file.md)).

Pairs of `Model.Product.110` by pass (**measured**, pair → its programs' passes; drawn = in the three saved caches):

| Pass | Pairs | Drawn |
| --- | ---: | ---: |
| `dynamic0` | 2,279 | 26 |
| `xlu_zprepass` | 2,198 | 155 |
| `material` | 2,184 | 299 |
| `dynamic3` | 1,857 | 0 |
| `cubemap` | 1,714 | 89 |
| `dynamic1` | 1,612 | 20 |
| `user0` | 421 | 15 |
| `depthshadow` and/or `zonly` | 288 | 76 |

## The archive and model layouts

**`Shader/Model.Product.110.product.Nin_Ounce_NVN2.bfsha`** (320,672,184 bytes unpacked). Verified in hex:

| Field | Value |
| --- | --- |
| Magic | `FSHA    ` |
| Version bytes | `01 01 09 00` (9.1.1) |
| Byte-order mark | `fffe` |
| Relocation table at 0x18 | 0x131d0000 |
| File size at 0x1c | equals the real size |
| Shading-model array at 0x48 | 0x80, records of 0x100 bytes |
| Count | u16 at 0x78 = 2 |

The count is at 0x78. 0x7a holds 0x1a in both files read, so it is not the count.

| Shading model | Static options | Dynamic options | Programs | Key words (static + dynamic) | BNSH variations |
| --- | ---: | ---: | ---: | --- | ---: |
| `model` | 243 | 5 | 23,346 | 21 + 1 | 23,346 at 0xf7d000 |
| `model_meshlet_taskmesh_override` | 243 | 8 | 1,683 | 21 + 1 | 1,683 at 0x11543000 |
| (MergeShader) `ui` | 55 | 1 | 121 | 4 + 1 | 121 |

Shading-model record fields, **verified** by values that agree across both archives (the sloperina offsets hold
for `Model.Product.110` too):

- +0x00 name
- +0x08 static option array, +0x18 dynamic option array (records of 0x28 bytes)
- +0x88 program array (records of 0x40 bytes, +0x20 = file offset of the BNSH variation)
- +0x90 key table: one row of static words then dynamic words per program, all 23,346 rows distinct
- +0xa8 BNSH
- +0xe4 / +0xe6 / +0xe8 static, dynamic and program counts
- +0xea / +0xeb key words

Option record fields, **verified**:

- +0x00 name
- +0x08 choice dictionary (a Switch-style dictionary: u32 0, u32 count, then 16-byte nodes, name pointer at +8)
- +0x18 choice count
- +0x1a default
- +0x20 mask, +0x24 word, +0x25 shift

The dynamic options' word is 21, right after the static words. Fields not identified: option +0x1c/+0x1e (u16 0,
then 0x0200 for static and 0x1500 for dynamic options), and most pointer pairs of the shading model from +0x28 to
+0x80. Going by the public layout, those are probably attributes, samplers, uniform blocks and storage blocks
with their dictionaries (**recalled from memory**).

Compared with the public Switch BFSHA as I remember it (BfshaLibrary and Switch-Toolbox, versions up to about 8;
**recalled, not checked**): the same idea of static and dynamic options with bit-packed keys and one BNSH per
shading model. What is new here is version 9.1.1, task and mesh slots in the binary program (+0x40, +0x48), and
the program order differing from the BNSH variation order. A public reader for 9.1.1 itself exists only as
sloperina's `uishader.c` (MergeShader, verified to agree).

Dynamic options of `model` (**verified**, choice names read):

| Option | Choices |
| --- | --- |
| `gsys_weight` | `-1`…`8` |
| `gsys_assign_type` | `gsys_assign_material`, `cubemap`, `zonly`, `depthshadow`, `xlu_zprepass`, `visualize`, `dynamic0..3`, `user0` |
| `gsys_index_stream_format` | one choice |
| `foliage_motion_output_enabled` | one choice |
| `system_id` | one choice |

The meshlet model adds three `gsys_meshlet_vertex_attribute_bitmask_*` options. Static option name prefixes:
`ns_` 155, `o_` 81, `gsys_` 7.

Static keys per shading model (**verified**): `model` has 2,218 distinct static keys. 1,976 of them have 9
programs, the rest 18 to 54. Within a key, `gsys_weight` is fixed and `gsys_assign_type` takes 9 values. The
meshlet model has 185 keys of 9 or 18 programs.

**`Model/Land_Deku_Room_A.Land_Deku_Candle_A_01.bfres`** (664,392 bytes):

- **Verified:** magic `FRES    `, version `00 04 0a 00` (10.4). One `FMDL` at 0xf0, two `FMAT` (0x298, 0x348),
  two `FSHP`, two `FVTX`, one `FSKL`, `_STR` at 0x4850, `_RLT` at 0xa2120.
- **Verified:** a shared block at 0x3f0 names shader archive `Model` and shading model `model`. Its dictionaries
  have 35 entries (options), 129 (parameters), 4 (attributes `_p0 _n0 _t0 _u0`), 3 (samplers `_a0 _n0 _rgh0`) and
  17 (render info). The option dictionary's keys are **64-bit values, not string pointers**: an array at 0x2df0
  of 35 (u64 hash, u64 value) records.
- **Verified:** all 35 hashes occur in `ExternalBinaryString.bfres`, which is also an `FRES` 10.4 file.
- **Inferred from the layout, pairing not confirmed:** the external string file holds an array of 454 u64
  hashes at 0xf0 (ascending in the first entries), a dictionary of 454 entries at 0xf20, and `_STR` at 0x2b98
  with 455 names (`ns_` 213, `p_` 106, `o_` 82, `gsys_` 43).
- **Verified:** the material's option choices are local strings (`0`, `1`, `2`, `300`, `10`, …; the array
  starts at 0x2290). Its +0x10 points at 0x2200, whose first pointer is the shared block's name pair.
- **Not identified:** the per-material index arrays (0x1998: u16s of 1; 0x19e0: u16 offsets; 0x1f98 and 0x21b8:
  0xffff fill), how a material overrides the shared values, and whether the 35 shared options are per model or
  per material.
- Compared with public BFRES 5–9 (**recalled**): there each material's ShaderAssign carries its own option
  dictionary with string names. This file instead shares one block per model and stores names as hashes in an
  external file, as Tears of the Kingdom's files do (**recalled**).

## How Lichii's extractor names variations

`nx2_shader_extract.cpp`, `Walker::Walk` → `EmbeddedBnsh` → `Bnsh()`, lines about 411–500 (**verified**, read).
The extractor never parses the FSHA container. It scans any blob for `BNSH\0\0\0\0`, takes the BNSH size at
+0x1c, and walks `grsc` +0x1c/+0x20, the variation array. `varN` is the index `v` in that array, and the label is
`<file>#BNSH@<offset>#var<v>`. Everything outside the BNSH goes unread: the shading-model names, all option
records and choice dictionaries, the key table, and the program array that maps program to variation: it skips
the whole FSHA header. `research/shader-extraction/README.md` notes only the shading-model name (+0x00) and BNSH
(+0xa8).

Also **verified:** the program order is not the variation order. Program 0 of `model` uses BNSH variation 2,808,
and 23,319 of 23,346 programs differ from their own index. The map is one-to-one: a reader must go program →
+0x20 → variation, never assume `varN` = program.

## All the game's pairs, by source

Pairs from the PR #1366 tables grouped by source file family, with drawn = in the three caches (**measured**; a pair
is counted in every family that holds it):

| Family | Pairs | Drawn | Read by a material reader? |
| --- | ---: | ---: | --- |
| `Effect/*.vsetb` | 13,987 | 267 | no (effect sets, a different format) |
| `Model.Product.110` | 12,574 | 682 | yes |
| `Lib/agl` `.sharcb` (engine: post-processing, shadows, …) | 4,969 | 68 | no |
| ApplicationPackage `.sharcb` | 1,161 | 29 | no |
| `Lib/Terrain` `.sharcb` | 289 | 2 | no |
| `Layout2Shader` (UI) | 113 | 57 | no (and small) |
| `TerrainGround.Product.110` | 67 | 15 | too small to bother; keep all |
| `Lib/gsys` `.sharcb` | 48 | 1 | no |
| ApplicationPackage `Model` / `TerrainGround` bfsha | 40 / 12 | 0 / 0 | keep all |
| `SceneMaterial.*` | 1 each | 0 | keep all |

- A material reader's scope is about 12,700 of 33,253 pairs (38%) and 697 of 1,121 drawn pairs that appear in the
  tables (62%). Effects are the largest family left out: 42% of pairs, 24% of drawn.
- `Foliage.Product.110` has **no** vertex/pixel pairs. It is mesh-only (it is in the mesh tables, 1,271
  combinations in all). Terrain is 67 pairs, foliage needs the mesh path, and foliage materials probably come from `Foliage/` placement data, not
  `Model/` (**assumed**).
- Cutscenes: no separate shader file for them was seen. If their models are `Model/*.bfres`, they are in scope
  (**assumed**).
- Also seen: 1,235 vertex/pixel pairs in the caches, of which 114 are in no extracted table. That is a gap in the
  pairing tables.

## Not known

- How the hashed option names map to text: the hash function was not identified, and the hash ↔ name pairing in
  `ExternalBinaryString.bfres` was not confirmed.
- How per-material values override the model-wide shader block, and whether a material can change the shading
  model or archive.
- Whether the archive's static keys equal the set used by the game's materials (the main open question).
- Which static options the engine sets itself.
- Only one model file was read. Other models (skinned characters, translucent props, other folders) may use other
  layouts or other shader archives.
- Public BFSHA and BFRES layouts were recalled from memory, not re-read. No external source was fetched.
