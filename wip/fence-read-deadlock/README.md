# KI-31: the fence thread and the GPU back thread deadlock

The build pinned until 2026-12-15 (`gold-a1ee50a6ef`, Lichii `nx2` `d2ca32974d` with 7 patches) could freeze for
good: no more frames, the window stays up, the log repeats `WaitSubmitted: Waited N s for the GPU thread to submit
tick T` every 2 s with the same tick. Two threads wait for each other. The code is upstream Lichii's; upstream fixed
it on 2026-11-29 (PR #2536). The pinned build since 2026-12-15 is on `nx2` `4a95ffd493`, which contains that fix and
#3294 (a second deadlock fix under the buffer cache lock), so the hang is expected to be gone. Evidence so far:
about 25 actor spawns by sloperinaGZ in three held boots on 2026-12-15 (holds ab-20261215-061247, -065745 and
-070341, local run data: Hyrule Field, Lost Woods, Kokiri Forest), none hung and no `Waited N s for the GPU thread`
line in the logs. The 15-boot test below has not been run.

## The cycle

Read in the series on `d2ca32974d` (commit `a1ee50a6ef`) and matched against three stack samples of hung
processes ([stacks.txt](stacks.txt)).

| Thread | Holds | Waits for |
| --- | --- | --- |
| `GPUFencingThread` | `texture_cache.mutex` | the back thread to submit scheduler tick T |
| `GPUBack` (the split's back) | nothing | `texture_cache.mutex` |
| `GPU` (the split's front) | nothing | the back to finish its queue (`GpuSplit::Drain`) |
| a guest core | nothing | the GPU thread to run its read's flush (`GPU::Impl::OnCPURead`) |

1. **The back queues a read download and defers its submission.** After a compute dispatch the buffer cache copies
   pages the guest reads back often into a staging buffer ahead of the read (`BufferCache::NoteWorkRecorded` →
   `RecordEarlyDownloads` → `RecordReadDownload(…, early = true)`, `buffer_cache.h:997`, `:811`). Its tick comes
   from `BufferCacheRuntime::QueueForHostRead` (`vk_buffer_cache.cpp:572`), which does not submit when
   `Scheduler::DeferFlush` says the last submission was under 500 µs ago (`vk_scheduler.cpp:217`). Tick T is then
   recorded but not submitted. Only the back may submit it: at its next submission, or when its idle hook runs,
   which is between two queue entries or when the queue is empty (`gpu_split.cpp:975`, `:1012`).
2. **The fence thread takes the texture cache's lock and waits for T.** `FenceManager::ReleaseThreadFunc` pops a
   released fence's texture downloads under `texture_cache.mutex` (`fence_manager.h:330`).
   `TextureCache::PopAsyncFlushes` writes them to guest memory through `MemoryManager::WriteBlockImpl`, which first
   lands any read download over the same bytes (`FinishReadsBefore` → `RasterizerVulkan::FinishRead` →
   `BufferCache::FinishReadDownloads`, `buffer_cache.h:822`). That picks the newest download over the range, T, and
   waits for it: `WaitForHostRead` → `Scheduler::WaitSubmitted` (`vk_scheduler.cpp:244`), a poll with no time limit
   that asks for the back's idle hook and logs the warning every 2 s. `FinishReadDownloads` drops the buffer
   cache's lock for the wait; the texture cache's lock stays held by its caller.
3. **The back needs that lock before it reaches the hook.** Its next entry takes `texture_cache.mutex`: a compute
   dispatch (`RasterizerVulkan::DispatchCompute`, `std::scoped_lock{texture_cache.mutex, buffer_cache.mutex}`,
   samples 1 and 3) or a counter report's fence (`FenceManager::CommitCacheFlushes`, `fence_manager.h:417`,
   sample 2). The hook runs only after the entry returns, so T is never submitted.

The front and the guest core are victims: the front waits for the back's queue to drain, and the guest's read of
GPU-written memory waits for the front.

What the samples cannot show is who holds a spin lock. That the fence thread holds `texture_cache.mutex` is read
from the code (its stack is inside the `scoped_lock` block of `ReleaseThreadFunc`); that nothing else holds it
follows from every other thread's stack being idle or in one of the waits above.

## Whose code

Upstream's. `DeferFlush` and `WaitSubmitted` came with upstream #2006, early read downloads and
`FinishReadDownloads` with #1028 and its follow-ups; all are in the base `d2ca32974d`. That series changed none of
the functions in the cycle: its diff against the base in `fence_manager.h`, `memory_manager.cpp` and
`vk_fence_manager.cpp` is empty; in `vk_scheduler.cpp`, `gpu_split.cpp` and `vk_buffer_cache.cpp` it adds trace
events, an upload barrier and per-submission buffer usage tracking (from PR #1970); in `buffer_cache.h` only the
native uniform bank shadows of PR #1902. The series on `4a95ffd493` carries neither the barrier and tracking nor
PR #1902.

## Upstream

Fixed by Lichii PR #2536, "video_core: don't wait for unfinished reads while popping fences" (puddleglum56, merged
2026-11-29 as `9701b9ca2d`). Its description names this cycle, found in Kirby Air Riders with thread stacks. The fix
is 11 lines: a thread-local flag set by the fence thread around its texture and buffer pops, and
`FinishReadDownloads` then skips read downloads the host GPU has not finished. Those are newer than the fence and
still land when the guest reads the memory. It is in the pinned base `4a95ffd493`.
[lichii-pr2536-fence-pop-finished-reads.patch](lichii-pr2536-fence-pop-finished-reads.patch) is that commit as a
patch.

## When it happens

Every hang whose log is kept came in a boot where sloperinaGZ had spawned an actor (its debug menu's spawn, the
placer, or the remote `spawn` command), from under a second to a few seconds after a spawn. In the harness runs of
2026-12-03 to 2026-12-14 that loaded the tool (local run data, not tracked):

| Boots | Hung | |
| --- | --- | --- |
| 144 without a spawn | 0 | map loads and warps included |
| 11 with a spawn, the C tool 0.0.18 | 4 | runs ab-20261211-013853, -023744, -024142, ab-20261214-002419 |
| 23 with a spawn, C++ builds of the tool | 5 | runs ab-20261211-010518, -011930, -051226, -052052, ab-20261214-003112 |
| 1 with a spawn, build not recorded | 1 | run ab-20261211-052525 |

Two more hangs have stacks but no log, because the harness booted again into the same run folder: the first boot of
ab-20261214-003112 (sample 1) and the first of ab-20261214-005924 (sample 3). The tool's own notes record the same
log line about 2 s after a spawn on 2026-11-25. So the tally is a lower bound.

Both tool builds make a spawn the same way: one call of the game's actor-create function with a position and a
rotation. Why a spawn opens the window is not shown. The likely reason is that the game then loads the actor's
models and textures in the middle of a scene: the texture cache gets downloads to write back (leg 2) while the
frame's compute dispatches keep queuing early read downloads (leg 1). Nothing in the cycle is specific to the
tool, and upstream met it in another game without one, so ordinary play is not ruled out; none of the 144 boots
without a spawn hung.

The hang after a practice-menu warp on 2026-11-16 (`research/logs/log-run3-hang-on-warp.txt`, an earlier base) is
not shown to be this one: its log has no `WaitSubmitted` warning, and the GPU thread was still polling semaphores
(`CanResumeAcquire` warnings), which a front stuck in `Drain` does not do.

## How to recognise it

- The log's tail is `Waited N s for the GPU thread to submit tick T`, same T, N growing by 2. A slow back (a long
  shader translation) logs the same line a few times and then goes on.
- `sample <pid> 1`: `GPUFencingThread` in `PopAsyncFlushes` → `FinishReadDownloads` → `WaitSubmitted`, and
  `GPUBack` in `SpinRecursiveMutex::LockContended`.
- The harness kills a held game that stops presenting and boots again; the new boot replaces the hung boot's
  `eden_log.txt`.

## Next step

Show that the pinned build no longer hangs: boot it through the script that hung 10 times in 35 on the build before
(a held game, a warp, three enemy spawns); 15 clean boots in a row would happen by chance less than once in a
hundred at that rate. If they are clean, KI-31 moves to "Fixed" in [../../KNOWN-ISSUES.md](../../KNOWN-ISSUES.md).

Local, not tracked: `local/` holds the three full samples.
