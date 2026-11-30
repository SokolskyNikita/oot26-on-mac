"""Read Lichii's shader cache v2 (lichii-cache.v2.bin) and list its program records.

Layout from Lichii src/video_core/shader_cache_v2/{cache_format.h,records.cpp} (nx2 branch).
Usage: python3 lichii_cache.py CACHE.bin [--dump DIR]
"""
import struct, sys, os, json, collections

KINDS = {1: 'Program', 2: 'Graphics', 3: 'Compute', 4: 'Tombstone', 5: 'Used', 6: 'Migrated',
         7: 'DeviceIdentity', 8: 'GraphicsBinary', 9: 'ComputeBinary'}
# Shader::Stage in Lichii (src/shader_recompiler/stage.h)
STAGES = {0: 'VertexB', 1: 'TessellationControl', 2: 'TessellationEval', 3: 'Geometry', 4: 'Fragment',
          5: 'Compute', 6: 'VertexA', 7: 'Task', 8: 'Mesh'}


def records(buf):
    assert buf[:8] == b'LXSHCACH', buf[:8]
    hsize = struct.unpack_from('<I', buf, 12)[0]
    off = hsize
    while off + 24 <= len(buf):
        magic, kind, flags, size, key = struct.unpack_from('<IHHIQ', buf, off)
        if magic != 0x5243584C:
            off += 8
            continue
        payload = buf[off + 24: off + 24 + size]
        yield kind, flags, key, off, payload
        off += (24 + size + 8 + 7) // 8 * 8


def program(p):
    (ver, source, geometry, _r, stage, header_size, tess, tex_bound, n_native, n_traps, n_code,
     code_addr, stamp, source_size, unique_hash) = struct.unpack_from('<IBBHIIIIIIIQQQQ', p, 0)
    o = struct.calcsize('<IBBHIIIIIIIQQQQ')
    sph = p[o:o + 80]; o += 80
    native = p[o:o + 16 * n_native]; o += 16 * n_native
    o += 4 * n_traps
    lowered = p[o:o + 8 * n_code]
    return dict(version=ver, source=source, geometry=geometry, stage=stage, header_size=header_size,
                tess=tess, n_native=n_native, source_size=source_size, unique_hash=unique_hash,
                sph=sph, native=native, lowered=lowered, code_addr=code_addr)


def load(path):
    """The live records as {(kind, key): payload}, and a count of every record in the file by kind.
    As in Lichii's ParseLog: the latest record of a (kind, key) wins, and a tombstone, whose u16 payload
    names a kind, removes the earlier record of that kind with its key."""
    buf = open(path, 'rb').read()
    latest = {}
    counts = collections.Counter()
    for kind, flags, key, off, payload in records(buf):
        counts[KINDS.get(kind, kind)] += 1
        if kind == 4:
            if len(payload) == 2:
                latest.pop((struct.unpack('<H', payload)[0], key), None)
            continue
        latest[(kind, key)] = payload
    return latest, counts


if __name__ == '__main__':
    latest, counts = load(sys.argv[1])
    print(dict(counts))
    progs = [(k[1], program(v)) for k, v in latest.items() if k[0] == 1]
    print('programs', len(progs), collections.Counter(STAGES.get(p['stage'], p['stage']) for _, p in progs))
    if '--dump' in sys.argv:
        d = sys.argv[sys.argv.index('--dump') + 1]
        os.makedirs(d, exist_ok=True)
        idx = []
        for key, p in progs:
            open(f"{d}/{p['unique_hash']:016x}.native", 'wb').write(p['native'])
            idx.append(dict(key=f'{key:016x}', unique_hash=f"{p['unique_hash']:016x}", stage=p['stage'],
                            source=p['source'], geometry=p['geometry'], header_size=p['header_size'],
                            n_native=p['n_native'], source_size=p['source_size'], sph=p['sph'].hex()))
        json.dump(idx, open(f'{d}/index.json', 'w'), indent=1)
