# Binary archives: the route past Metal's 1 GiB cache

Metal's own cache holds at most 1 GiB per file ([metal-shader-cache.md](metal-shader-cache.md)), and the full
precompiled file needs several times that. An `MTLBinaryArchive` is a file the emulator owns, with no size cap and
no eviction. This is what a standalone probe showed on 2026-11-17; nothing was built in MoltenVK. Each claim is **measured** (probe, M4 Pro, macOS 27.0.1, `MTL_SHADER_CACHE_SIZE=0`), **read**
(source or headers), **reported** (a named third party) or **inferred**.

## Result

- **Archives alone, used the obvious way, cover only half.** Setting `binaryArchives` on pipeline descriptors
  keeps the AIR→GPU-code step. Every process still compiles the library from MSL, because a lookup needs the
  descriptor's `MTLFunction` objects. **Measured:** library 318–618 ms every process, then the pipeline from the
  archive in 1.6 ms, against 4,330–5,165 ms without it.
- **The same archive file also works as a library.** A serialised `MTLBinaryArchive` opens with
  `newLibraryWithURL:` or `newLibraryWithData:`. It lists every function that went into it through a pipeline:
  0.4–12.5 ms to load, against 318–618 ms to compile the MSL. Pipelines from those functions are then found in
  the archive (strict lookup, 0.2–0.8 ms). **Measured.**
  - That this works is not documented in `MTLBinaryArchive.h`, so a future macOS could change it. **Read.**
  - If it changes, the fallback is the normal compile, so the risk is speed, not correctness.
- **So archives can replace both cache files.** That needs pipelines looked up in the archives *and* libraries
  loaded from the archive files instead of compiled from MSL.

## Probe measurements

`scripts/archive-probe/batest.swift`, each mode in its own process. The shaders are synthetic: a vertex function, a
fragment function of 600 unrolled `sin`/`cos`/sample statements (150 or 20 in some modes), a trivial kernel, and a
mesh + fragment pair. The 4–5 s compile comes from that shader. The game's figures are about 200 ms (fragment GPU
code) and 260 ms (fragment library). **Measured:**

| Step | Time |
| --- | ---: |
| Library from MSL (every process) | 318–618 ms |
| Render pipeline, cold | 4,408 / 4,966 / 5,165 ms |
| `addRenderPipelineFunctions` *after* that create | 4,725 ms: it compiles again |
| Add first, then create from the in-memory archive | add 517–555 ms (150-statement shader); create 1.6 ms |
| Compute / mesh compile; add | 6–7 / 18–24 ms; 6 / 15 ms. Mesh works |
| Serialise 3 pipelines (839,344 bytes) | 20 ms |
| Load the archive file | 0.75 ms |
| Render / compute / mesh from archive, strict, new process | 1.6 / 0.1 / 9.7 ms |
| Strict lookup with another label, or a depth format added | hit (0.4, 0.2 ms) |
| Strict lookup with vertex stride 48, or blending on | miss in 0.1 ms ("Unable to find function fmain … in binary archives") |
| Library from source with one comment added, then strict lookup | library 317 ms, pipeline hit 0.3 ms (the key is the AIR function hash) |
| Library from the archive file / from its bytes | 0.8–12.5 ms / 0.4 ms |
| Pipeline from that library, no archive, new process | 4,935 / 4,330 ms: the library holds AIR, not GPU code |
| Pipeline from that library, with the archive | 0.2–0.8 ms |
| Two libraries with the same entry names in one archive | come back as `fmain`, `vmain`, `__fmain_1`, `__vmain_1`; both pipelines hit |

Other facts from the probe and the SDK:

- **A library reaches an archive only through a pipeline.** `addFunctionWithDescriptor:library:` with a vertex
  or fragment function returns success, but the archive then says "Nothing to serialize". **Measured.**
- **Serialising works only to a file URL.** A missing file gives "Invalid URL", so check that the file exists
  before loading. **Measured.** This was the blocker in MoltenVK#1765 for `vkGetPipelineCacheData`. It does not
  apply here, because the archive is our own file.
- **No offline compiler is installed.** `xcrun -f metal` fails, and only Command Line Tools are present, so
  `.metallib` files cannot be precompiled without Xcode. **Measured.**
- `MTLDynamicLibrary` only serves compute (`preloadedLibraries`), so it is not a way to keep vertex or fragment
  functions. **Read.**
- Metal 4 (`MTL4Archive`, `MTL4PipelineDataSetSerializer`, macOS 26+) would need MoltenVK to move to
  `MTL4Compiler`, a much larger change. **Read**, headers only.

### Sizing, inferred

Both cache files stopped at about 1.2 GB after about 117,000 of 311,091 records. That suggests about 10 KB of
GPU code and 10 KB of library per record, so **about 5–7 GB of archives** for the full file. The error is easily
±50%.

- **Memory.** An in-memory archive keeps everything until it is serialised, and `serializeToURL:` rewrites the
  whole file.
- **Load.** A 0.8 MB file loads in 0.75 ms. Multi-GB files are not measured.
- **Staleness.** The archive key includes hashes of the "air-nt plugin" and the "metal framework" (**measured**,
  from Metal's miss message). So an OS update makes every pipeline miss and the collection has to run again. A
  change to the MoltenVK, SPIRV-Cross or Lichii translation changes the MSL, so the library keys miss too.

## Where it would go in MoltenVK

**Read** in the pinned MoltenVK (`build/src/moltenvk`), which has no `binaryArchive` code. Every Metal pipeline goes
through three functions in `MVKPipeline.mm`: the two `MVKRenderPipelineCompiler::newMTLRenderPipelineState`
overloads (render and tessellation stages; mesh) and `MVKComputePipelineCompiler::newMTLComputePipelineState`.
Libraries are compiled eagerly in `MVKShaderLibrary::compileLibrary` (`MVKShaderModule.mm`) with
`newLibraryWithSource`, before any pipeline call; MoltenVK already loads compiled libraries with
`newLibraryWithData:`. It holds `@synchronized (mtlDev)` around every library and pipeline creation, so archive
work done inside that lock would serialise preparation. Lichii passes `pSpecializationInfo = nullptr` everywhere,
so the function-constant recompiles, which archives do not cover, do not run for this game (**read**, grep,
2026-11-17).

## Prior work

- KhronosGroup/MoltenVK#1765 (open since 2022-11-10) has no linked PR. Upstream PRs #1847 and #1968 only mention the
  topic.
- `TarbleFR/RewindBox`, `build-utils/melonx/metal-archive/moltenvk-v1.4.2-binary-archives.patch` (710 lines):
  - hooks the same three functions, collects on a serial queue, and uses segments with identity directories and
    checksums;
  - covers pipelines only, and was not integrated because library creation was 81–84% of the time in their iPhone
    logs;
  - has no mesh support.
- `braedonsaunders/caboose`, `moltenvk-pipeline-binary-archive.patch` (223 lines): render and compute only, one
  archive.
- `dttdrv/mullion` issue 171: the maintainer's fix for re-compiles on the second launch keeps pipelines in an
  archive beside their own cache.

None of these loads libraries from the archive. Their figures are from other hardware and were not reproduced
here. **Reported.**

## Not known

- Anything at scale (nothing has gone past 3 pipelines per archive), and anything through MoltenVK or Lichii.
- Whether SPIRV-Cross really names nearly every entry point `main0`, and whether renaming is safe.
- Whether AIR in an archive loads after a macOS update.
- Whether concurrent `add…Functions` calls are thread-safe.
- Whether pipelines served from an archive also enter Metal's own cache. A third party says they do not.
