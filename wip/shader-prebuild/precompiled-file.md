# The precompiled file: what it holds and what is wrong in it

The builder is Lichii PR #1366's `tools/nx2-precompile/py/build_precompiled.py --static`, with the Mac state model
`py/state_model_static.py`; the local changes are in
[patches/lichii-prebuild-on-pr1366.patch](patches/lichii-prebuild-on-pr1366.patch). Measured on 2026-11-17. Claims
are **measured** (counts from the files or logs), **read** (code) or **inferred**.

## What is in it

The builder writes four kinds of record:

1. every recorded pipeline from the training caches (`--train`);
2. for every vertex/pixel pair in the game's tables (`nx_pairs.json`) and every recorded pair, a list of candidate
   states from `model.candidates(vs, fs, kt, kl, kf, kd)`. That is the most likely state, then one part varied
   at a time. The defaults for `--static` are 6 render-target states, 4 vertex layouts, 2 topologies and 1
   depth/cull/stencil state;
3. predicted mesh records;
4. compute records, recorded or with an "oracle" environment.

A key covers 432 bytes of state. That includes the vertex layout, because this MoltenVK has no dynamic vertex
input and Lichii keeps extended dynamic state off on Apple.

| File | Records | Bytes | Notes |
| --- | ---: | ---: | --- |
| full, with the fixes below | 292,535 | 1,195,707,377 | not checked or prepared |
| trimmed (one state per pair), with the fixes below | 38,931 | 919,407,808 | not checked or prepared |
| trimmed, before the fixes | 42,629 | 1,014,120,983 | passed `nx2-precompile check` |
| upstream's model | 8,847 | 172,521,122 | recorded pipelines and compute only; the `exp-rec` baseline |

All **measured** from the build reports.

Most of a file's size is shader environments, not records. That is why the trimmed file is still 0.9 GB.

## Fixed in the builder

### Recorded keys that this device can never use (146 pipelines recovered)

Bit `0x1000` of the second state word (`raw2`, key offset 52) is `provoking_vertex_last`. **Read:**

- Lichii sets the bit only when the device reports `provokingVertexLast`.
- MoltenVK reports that feature only when built with Metal's private API (`MVKDevice.mm:793`:
  `provokingVertexLast = getMVKConfig().useMetalPrivateAPI`).
- The stock app's MoltenVK 1.4.1 has it (its dylib calls `setProvokingVertexMode:`). The prebuild app's MoltenVK
  1.4.3 does not, and every run logs "Device doesn't support feature provokingVertexLast".

So `cache1` and `cache2`, recorded with the stock app, carry the bit (2,051 of 3,109 and 2,055 of 3,745 graphics
records). `cache3`, from the prebuild app, never does (**measured**).

`KeyFitsDevice` rejects those keys, both when loading the disk cache (`LoadPipelinesV2`) and in preparation
(`PreparePrecompiled`, counted as "prepared before"). It does so without a message. In the old full file 2,019
records carried the bit and 0 of them were prepared; 1,873 had a twin with the bit clear, so 146 distinct recorded
pipelines were lost. **Measured** ([data/failed_prep_records.out](data/failed_prep_records.out), the `t4` log:
"2019 prepared before").

Clearing the bit is a safe conversion. On a device without last mode, `Refresh` turns a draw that asks for Last into
`provoking_vertex_last = 0`. The cleared key is therefore exactly what this build records for the same draw.
No cached key has transform feedback together with the bit. **Read** and **measured**. The fixed builder converts
4,106 recorded keys and recovers 146 pipelines in the full file (178 in the trimmed one).

The same trap voided the first predicted run, `exp-pred`, whose predicted keys came from the older build.
`--scene-from` takes the device part of the key from the current cache.

This is a picture difference as well as a cache one. The stock app draws with last-vertex provoking and the
prebuild app with first-vertex (KNOWN-ISSUES KI-21); it is suspected, not tested, as the cause of grass flashing
seen in the prebuild app.

### 1,857 pairs that are never drawn

The per-draw option `gsys_assign_type` is the render pass. Its choices are named in the shader archive:
`material`, `cubemap`, `zonly`, `depthshadow`, `xlu_zprepass`, `visualize`, `dynamic0..3`, `user0`. 1,857 pairs are
used only by `dynamic3` programs, and none of them was drawn in any cache. Dropping them keeps all 682 drawn pairs.
**Measured** ([shader-archives.md](shader-archives.md); applied with the builder's `--drop-pairs`).

### Warning when keys do not fit

- The builder prints one warning line and three report counts ("recorded graphics off the scene device bits",
  split into provoking vertex and dynamic state flags).
- At run time, a counter in `PipelineCache::PreparePrecompiled` logs how many records were skipped for not fitting
  the device.
- Both changes are in the patch.
- `LoadPipelinesV2` has the same silent skip for the disk cache, without a counter. **Read.**

## Still wrong (not fixed)

From the builder's report, sorted by cause ([data/unexplained_counts.out](data/unexplained_counts.out)), and the
full file's preparation ([data/failed_prep_records.out](data/failed_prep_records.out)). **Measured** unless marked.
The first three are KNOWN-ISSUES KI-24, KI-25 and KI-26.

| Count | What it is | Verdict |
| --- | --- | --- |
| 2 compute records fail in every preparation | agl_technique_pfx.sharcb `#BAHS@0x18ee08` (`9082510efbbcd227`) and `#BAHS@0x18ec00` (`aedac479bfa966d9`). Metal: `fatal error: bracket nesting level exceeded maximum of 256` in the MSL that SPIRV-Cross writes | A real bug: it loses two compute programs everywhere, in SPIRV-Cross's MSL output or the SPIR-V Lichii emits |
| 18 predicted mesh records fail in every full-file run | One mesh program, Model.bfsha `#BNSH@0x15a000#var7` (`4ef9b9f6abd60974`), in 3 mesh states × pixel `8dfdc4b9d04c677e` (Foliage) × 6 render states. "Mesh shader function could not be compiled" after Metal's compiler service died (`XPC_ERROR_CONNECTION_INTERRUPTED … after multiple retries`) | A Metal compiler crash in MoltenVK's mesh path. It costs 18 records that no cache recorded, plus retries each time |
| 102 programs fail lowering | 40 mesh, 28 compute, 28 fragment, 5 vertex, 1 task. Causes: register shadowing 33, unsupported opcode 30, per-tap gather proofs and operands 21, call linkage 4, other 14. 25 of them are in shader files the game does not load | They cannot be prepared, because the emulator's own lowering fails them too. The fix belongs in the native lowering. None is in any cache, but a cache cannot hold a program that fails lowering, so that proves nothing |
| 10 "pairs without oracle environment", 17 "mesh draws without environments" | The same lowering failures, counted again: their `code_hash` is 0 | Harmless: `game_tables.py` (lines 112–119) does not skip hash 0 |
| 941 "not-ok" in the scan, 839 of them `mesh-hash-only` | Mesh and task programs get no oracle environment by design; theirs come from the `mesh-envs` step | Harmless; the label is misleading. 87 of them were drawn and are covered |
| 3 compute "spirv-differs" | agl_ndsr_vr.pck `a107e12b6771be48`, `d9ee412f00ce399a`; agl_ndsr_vr_light.pck `a2fcaa95c5a162f3` | The oracle guesses the wrong texture format. These three are recorded, so the file is right. An unrecorded program of the same kind would be prepared for the wrong format |

## How much of the game the file covers

**Measured**, offline:

- The game's files list 33,253 vertex/pixel pairs in 894 shader files.
- The three saved caches drew 1,121 of those pairs, from 73 of the files.
- `Model.Product.110` alone lists 12,574 pairs, of which 682 were drawn (counted by `code_hash`; counting by
  fingerprint gives 12,427 and 661).

So most of what the file predicts is for pairs no saved play has drawn.

Prediction quality, held out: trained on the older cache and scored on the pipelines that only the live cache has.
**Measured:**

| File | Records | New fragment-side compiles covered (of 389) | New vertex-side covered (of 403) |
| --- | ---: | ---: | ---: |
| Upstream model | 7,131 | 0 | 0 |
| 1 render-target state per pair | 41,527 | 145 (37%) | 77 (19%) |
| 2 states | 74,682 | 171 (44%) | 77 (19%) |
| 3 states, 2 layouts | 137,211 | 209 (54%) | 114 (28%) |
| 6 states, 4 layouts, 2 topologies (full) | 321,379 | 354 (91%) | 148 (37%) |

The fragment half is the expensive one in Metal, about 200 ms against about 10 ms for the vertex half. Only 123 to
160 distinct vertex layouts occur in a cache, and 81% of vertex shaders are seen with one layout only.

Held out on cache3, 82 of 273 "known shader, new state" keys differ only in depth, cull and stencil fields, which
cost nothing in Metal; the builder gives each pair one such state (`--kd 1`). **Measured.**
