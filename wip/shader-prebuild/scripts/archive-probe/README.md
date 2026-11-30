# MTLBinaryArchive probes

Standalone; nothing here touches Lichii or MoltenVK. Results are in `../../binary-archives.md`.

- `batest.swift`: `batest <mode> <seed> <dir>`. Modes `make` (compile, add to an archive, serialise), `noarch`
  (control), `arch` (strict lookup from the archive in a new process), plus `dup`, `addfunc`, `fileonly`,
  `bytesonly`, `fromfile` as used in the write-up. `NSTMT` sets the fragment shader's length. Build with
  `swiftc -O batest.swift -o batest`; run with `MTL_SHADER_CACHE_SIZE=0` so Metal's own cache does not answer.
- `pathtest.swift`: checks which cache folders `MTLSetShaderCachePath` moves (shader and module caches, not
  `com.apple.gpuarchiver`).
