# Patches prepared for upstream

Changes from the pinned build, cut to apply to the upstream projects' own branches. None has been sent as a pull
request from here. The `04` patches were cut from the series as it was on Lichii `nx2` `d2ca32974d`.

| File | What it is | Applies to |
| --- | --- | --- |
| `dynarmic-pr2101-tree-shared-jit-cache-with-tests.patch` | One A64 code cache shared by a process's cores on arm64, with tests | Lichii PR #2101's head `f27f16c247` |
| `02-moltenvk-mesh-cull-mode-pr2842-b93bdef3.patch` | The pipeline's cull mode applied to mesh draws | MoltenVK PR #2842's head `b93bdef3` |
| `maxPushDescriptors-16.patch` | `maxPushDescriptors` reported as 16 | MoltenVK `main` `5189f8de` |
| `04a-lichii-hmma-through-workgroup-memory-nx2-d2ca3297.patch` | Shuffle-free multiply for the game's upscaling network, as measured. Assumes 32-lane subgroups | Lichii `nx2` `d2ca32974d` |
| `04a2-lichii-hmma-through-workgroup-memory-any-subgroup-size-nx2-d2ca3297.patch` | The same multiply for any host subgroup size of 32 or more, falling back to the shuffles when its arrays would not fit in shared memory; replaces `04a` for upstream. Not built or run | Lichii `nx2` `d2ca32974d` |
| `04b-lichii-uint8-indices-widened-on-cpu-nx2-d2ca3297.patch` | 8-bit indices widened on the CPU | Lichii `nx2` `d2ca32974d` |
| `04c-lichii-list-indirect-moltenvk-limit-nx2-d2ca3297.patch` | List-indirect draws enabled on MoltenVK | Lichii `nx2` `d2ca32974d` |
| `05-moltenvk-keep-encoder-across-barriers-main-5189f8de.patch` | The Metal render encoder kept open across barriers, without the profiler and App Nap hooks | MoltenVK `main` `5189f8de` |

The four `04` patches are parts of that series' path-60 patch with the `P60_*` switches removed (`04a2` also
changes how `04a` indexes lanes). Of them only `04b` is still in the pinned build (`patches/lichii/0005-…`):
upstream has since added its own staged upscaler multiply (Lichii PRs #2772 and #2779) and accepts MoltenVK's
list-indirect limit itself, so `04a`, `04a2` and `04c` are not in the pinned build. `05` is `patches/moltenvk/0007-…`
and `0008-…` together.
