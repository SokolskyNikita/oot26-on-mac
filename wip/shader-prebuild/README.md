# Prebuilding shaders before play (Lichii on the M4 Pro, MoltenVK)

Lichii can build the game's pipelines from a predicted file before play, and Metal's on-disk cache then answers
those compiles during play: in a held-out first visit, compile work fell from 175.6 s to 7.3 s and time lost to
long frames from 56.6 s to 10.4 s. The full file does not stay prepared, because Metal keeps at most 1 GiB per cache
file and evicts the oldest entries; a file small enough to fit was built but never tested. The thread is not being
worked on. Its built files, test app and run data were local and are not kept, so what is here is what was learned.
Nothing of it is in the pinned build.

Everything was measured on 2026-11-17, Apple M4 Pro, macOS 27.0 / 27.0.1. Each number is **measured** (with its run
label), **read** (source or disassembly), **inferred**, or **reported** by a named public source.

| File | What it holds |
| --- | --- |
| this README | how it works, what had to change for the Mac, the first-visit test, the full file, extended dynamic state |
| [metal-shader-cache.md](metal-shader-cache.md) | Metal's cache: the 1 GiB clamp, eviction, how to see hits and misses |
| [binary-archives.md](binary-archives.md) | what a standalone probe showed about `MTLBinaryArchive`, the route past 1 GiB |
| [precompiled-file.md](precompiled-file.md) | what the precompiled file holds, the silent key skip, records that always fail, coverage |
| [shader-archives.md](shader-archives.md) | the layout of the game's shader archives and model materials, and what it says about prediction |
| [upstream.md](upstream.md) | what was posted upstream |
| `patches/lichii-prebuild-on-pr1366.patch` | the Mac changes below plus the builder fixes, on Lichii PR #1366 |
| `scripts/metal-probes/`, `scripts/archive-probe/`, `scripts/decoder/` | the standalone probes and the archive readers the findings cite |
| `data/` | two raw outputs from the full file's preparation ([precompiled-file.md](precompiled-file.md)) |

## How it works

1. **Lichii PR #1366** (open upstream, "precompiled pipelines built from the player's own play") reads the `.nup`,
   extracts every shader program (56,382 here) and the tables of which programs are drawn together (33,253
   vertex/pixel pairs), and writes a "precompiled file" of pipeline records. It was merged onto the Lichii source
   of 2026-11-17 (`gold~2`, before the shared JIT cache), with one compile error fixed.
2. **Preparation.** The emulator builds every record once and drops the pipeline. Metal's cache keeps the compiled
   code, and Lichii keeps each pipeline's translated shader.
3. **At draw time** a pipeline whose key was predicted is created from the kept translation. Any other pipeline is
   translated as usual, and its Metal compile is answered from Metal's cache if that shader and state were prepared.

Two facts about Metal make this work (**measured**): it keeps what was compiled (5,114 pipelines took 198.3 s cold
and 3.5 s when prepared again, `t2`, `t3-warm-force`), and it compiles and caches the two halves of a pipeline
separately: a new blend state or colour format costs about 200 ms (fragment half), a new vertex stride or vertex
function about 10 ms, a new depth format 0 ms. So a file covers each shader's likely states once, not every
combination.

### What had to change for the Mac

| Change | Why | Where |
| --- | --- | --- |
| Preparation enabled on MoltenVK | Upstream skips it where the driver has no pipeline cache of its own. Metal has one, per bundle id | `vk_pipeline_cache.cpp` |
| Preparation passes no `VkPipelineCache` | MoltenVK holds one lock across every conversion and compile that shares a cache (MoltenVK #2863). Without it, seven compiles run at once (**measured**: `MTLCompilerService` at about 650% CPU) | `vk_pipeline_cache.cpp`, `.h` |
| 256 MiB stacks for shader worker threads | SPIRV-Cross walks control flow recursively and overflowed the 512 KiB macOS thread stack on one compute program (**measured**: crash in `t1-cold`; reported as MoltenVK #2907) | `shader_jobs.cpp` |
| A state model for Mac keys | Upstream predicts keys only for GPUs with dynamic vertex input, which gives 0 predictions here (**measured**). A key covers 432 bytes here, including the vertex layout | `py/state_model_static.py`, `py/build_precompiled.py --static` |

## The first-visit test

Same load each time: boot, menus, load the top save (a desert canyon), stand. Each run used empty Lichii caches and
a fresh Metal cache (an app copy with its own bundle id). The training cache lacked 192 of the canyon's 509
graphics pipelines. One run each, so the spread is not known. **Measured:**

| Run | Label | Compile work on workers | Time over 33 ms | Frames over 250 ms | Worst frame |
| --- | --- | ---: | ---: | ---: | ---: |
| Nothing prepared | `exp-base` | 175.6 s | 56.6 s | 14 | 20.1 s |
| Recorded pipelines and all compute prepared (upstream's model) | `exp-rec` | 92.2 s | 24.8 s | 10 | 6.8 s |
| Predicted pipelines too (Mac model, trained on the older cache only) | `exp-pred2` | 7.3 s | 10.4 s | 8 | 3.8 s |
| Everything already cached (floor) | `exp-ref` | 2.7 s | 8.9 s | 6 | 3.8 s |

- `exp-pred` is void: its predicted keys carried a device bit of the older build, which Lichii skips without a
  warning ([precompiled-file.md](precompiled-file.md)).
- One compute pipeline (`b6af6ff137fc7d85`) still built on the GPU thread in 2.9 s in `exp-rec` (9.6 s unprepared):
  its recorded pointer state was not the one the game used.
- `exp-pred2`'s preparation left about 300 MB of Metal cache, well under the cap.

## The full file

- 311,091 records (4,789 recorded graphics, 294,821 predicted vertex/pixel, 7,423 predicted mesh, 4,058 compute)
  in 1,306,267,932 bytes, trained on three saved caches. It passed `nx2-precompile check`. **Measured.**
- Preparation took about 105 minutes on seven driver threads and could be resumed (`t4-full-cold`, then
  `t5-full-resume`). Peak memory 7.2 GB; 20 distinct records failed every time. Lichii's kept translations came to
  914 MB plus a 28 MB index. **Measured.**
- Metal's two cache files stopped at about 1.2 GB each, 16 minutes into the pass. A repeat ran at the cold rate from
  its first record, and so did a repeat with a raised size value (`t6`, `t14`): the 1 GiB clamp
  ([metal-shader-cache.md](metal-shader-cache.md)). **Measured.**
- The file is prepared most-likely-first and eviction is oldest-first, so an overflowing file keeps its least
  likely part.
- A trimmed file with one state per pair (38,931 records, 919 MB) should fit Metal's cache by the estimate in
  [metal-shader-cache.md](metal-shader-cache.md). In the held-out table one state per pair covered about 37% of new
  fragment-side compiles (**inferred** for that file). It was never prepared.

## Extended dynamic state

Lichii keeps extended dynamic state (EDS) off on Apple. Counted offline on the three saved caches (9,347 graphics
records, the provoking-vertex bit cleared because it differs between the builds that recorded them, not between
draws), with the key rules read from the source (`fixed_pipeline_state.{h,cpp}`, `vk_pipeline_cache.cpp`,
`vk_graphics_pipeline.cpp`):

| | Disabled | EDS1 | EDS2 | EDS3 (what MoltenVK offers) |
| --- | ---: | ---: | ---: | ---: |
| Vertex/pixel keys (1,121 shader combinations) | 2,540 | 2,104 | 2,099 | 2,082 |
| … states beyond the first per combination | 1,419 | 983 | 978 | 961 |
| Mesh keys (124 combinations) | 499 | 430 | 430 | 427 |

- **No Metal compile changes.** The distinct Metal pipelines (2,082), fragment halves (939) and vertex halves
  (1,189) are the same at every level; EDS removes depth, cull and stencil state, which Metal does not compile, and
  in these caches the vertex stride never varies apart from the attribute layout. **Measured** offline. So EDS
  helps only key matching: held out (train on two caches, test the third), it removes 82 of the 273 "known
  shaders, new state" keys a predictor has to guess. The same 82 differ only in depth/cull/stencil fields, so a
  predictor that varies those fields gets the same gain without EDS.
- **The SPIR-V does not change** with the level, and keys of another level fail `KeyFitsDevice` and are skipped,
  so existing caches and precompiled files stop matching. **Read.**
- **MoltenVK** (`5189f8de` plus PRs) supports EDS1 fully, EDS2 without logic op, and from EDS3 only depth clamp and
  a few raster modes; it has no dynamic blend and no `VK_EXT_vertex_input_dynamic_state`. **Read.**
- **Why Apple defaults to off:** Eden PR #372 (2025-09-01), "EDS is forced to 0, otherwise games do not show
  graphics", with no root cause given; kept through later changes to other platforms' defaults. No Lichii issue or
  PR re-tests it on the Mac (`gh search`, 2026-11-17). **Read.**

## Open

- Whether the trimmed file fits and helps in play, and whether Metal's cache survives a reboot.
- Whether binary archives hold up at scale ([binary-archives.md](binary-archives.md), "Not known").
- Whether the game still draws with EDS on this build.
- The spread of every result here: each is one run.
