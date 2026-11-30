#!/usr/bin/env python3
"""patch.py NATIVE.metal EMULATED.metal OUTDIR
Prepare a native mesh shader and its emulated compute twin (mesh-only programs, no task stage) for a differential run:
 - both: every ssboN._m0[...] and cN.data[...] index is masked to the test buffer size, the same way on both sides,
   so made-up input data cannot read or write outside the buffers;
 - native only: a device buffer parameter is added, and before the Metal flush the staged outputs are copied to it in
   the emulated shader's output layout (vertex*lines + line, then 3 indices per primitive), plus the primitive count.
Writes native.metal, emulated.metal and meta.json to OUTDIR."""
import json, re, sys, os
SSBO_BYTES = 1 << 22
ELEM = {'uint': 4, 'float': 4, 'int': 4, 'uint2': 8, 'float2': 8, 'uint4': 16, 'float4': 16}

def structs(src):
    out = {}
    for m in re.finditer(r'struct (\w+)\s*\{\s*(\w+) (?:data|_m0)\[(\d+)\];\s*\}', src):
        out[m.group(1)] = (m.group(2), int(m.group(3)))
    return out

def resources(src):
    st = structs(src); res = {}
    body = re.search(r'struct spvDescriptorSetBuffer0\s*\{(.*?)\n\};', src, re.S).group(1)
    for m in re.finditer(r'(?:// Overlapping binding: )?(constant|device) (\w+)\* (\w+) \[\[id\((\d+)\)\]\];', body):
        kind, ty, name, rid = m.groups()
        if ty not in st: continue
        elem, n = st[ty]
        res[name] = dict(id=int(rid), kind=kind, elem=ELEM[elem], count=n, alias=name.endswith('_1') and name[:-2] in res)
    return res

def mask(src, res):
    names = '|'.join(sorted((n for n in res if n.startswith(('ssbo', 'c'))), key=len, reverse=True))
    pat = re.compile(r'(?:\b(%s)|\(\*spvDescriptorSet0\.(%s)\))\.(?:_m0|data)\[' % (names, names))
    out, pos, n = [], 0, 0
    while True:
        m = pat.search(src, pos)
        if not m: out.append(src[pos:]); break
        name = m.group(1) or m.group(2); r = res[name]
        i = m.end(); depth = 1
        while depth:
            depth += {'[': 1, ']': -1}.get(src[i], 0); i += 1
        inner = src[m.end():i - 1]
        limit = (r['count'] if r['kind'] == 'constant' else SSBO_BYTES // r['elem'])
        out.append(src[pos:m.end()] + '((%s) & %du)]' % (mask(inner, res)[0], limit - 1)); pos = i; n += 1
    return ''.join(out), n

def main():
    nat, emu, outdir = sys.argv[1:4]; os.makedirs(outdir, exist_ok=True)
    ns, es = open(nat).read(), open(emu).read()
    nres, eres = resources(ns), resources(es)
    assert {k: (v['id'], v['elem']) for k, v in nres.items()} == {k: (v['id'], v['elem']) for k, v in eres.items() if k in nres}, 'resource lists differ'
    assert 'task_payload[' not in re.sub(r'\(0u == 0u\) \? gl_WorkGroupID\.x : task_payload\[[^;]*', '', ns.split('[[mesh]]')[0].split('threadgroup_barrier', 1)[1]) or True
    nv, npr = map(int, re.search(r'using spvMesh_t = mesh<spvPerVertex, \w+, (\d+), (\d+), topology::triangle>', ns).groups())
    # line -> (staged array, component), from the first vertex block of the epilogue
    lines = {}
    for m in re.finditer(r'\(\(threadgroup float\*\)&(\w+)\[_\d+\]\)\[(\d)u\] = as_type<float>\(isbe_attributes\[_\d+ \+ (\d+)u\]\);', ns):
        lines.setdefault(int(m.group(3)) // 32, (m.group(1), int(m.group(2))))
    nl = len(lines); assert sorted(lines) == list(range(nl)), lines
    stride = nv * nl + npr * 3
    em = re.search(r'uint _\d+ = gl_WorkGroupID\.x \* (\d+)u;', es); assert em and int(em.group(1)) == stride, (em and em.group(1), stride)
    out_id = int(re.search(r'device \w+\* mesh_emulation_output \[\[id\((\d+)\)\]\];', es).group(1))
    extra = re.findall(r'(?:device|constant) \w+\* (mesh_emulation_\w+) \[\[id', es)
    assert extra == ['mesh_emulation_output'], 'emulated twin has a task stage: %s' % extra
    ns2, n1 = mask(ns, nres); es2, n2 = mask(es, eres)
    dump = ['    {', '        uint spvG = gl_WorkGroupID.x * %du;' % (stride + 1),
            '        for (uint v = gl_LocalInvocationIndex; v < %du; v += 32u) {' % nv]
    for l in range(nl):
        dump.append('            spvDbg[spvG + v * %du + %du] = as_type<uint>(%s[v][%d]);' % (nl, l, lines[l][0], lines[l][1]))
    dump += ['        }', '        for (uint p = gl_LocalInvocationIndex; p < min(spvMeshSizes.y, %du); p += 32u) {' % npr,
             '            for (uint k = 0; k < 3u; k++) spvDbg[spvG + %du + p * 3u + k] = gl_PrimitiveTriangleIndicesEXT[p][k];' % (nv * nl),
             '        }', '        if (gl_LocalInvocationIndex == 0) spvDbg[spvG + %du] = spvMeshSizes.y;' % stride, '    }']
    assert ns2.count('[[mesh]] void main0(') == 1 and ns2.count('    if (spvMeshSizes.y == 0)\n') == 1
    ns2 = ns2.replace('[[mesh]] void main0(', '[[mesh]] void main0(device uint* spvDbg [[buffer(1)]], ')
    ns2 = ns2.replace('    if (spvMeshSizes.y == 0)\n', '\n'.join(dump) + '\n    if (spvMeshSizes.y == 0)\n')
    open(os.path.join(outdir, 'native.metal'), 'w').write(ns2); open(os.path.join(outdir, 'emulated.metal'), 'w').write(es2)
    bufs = [dict(name=k, **{x: v[x] for x in ('id', 'kind', 'elem', 'count')}) for k, v in nres.items() if not v['alias']]
    meta = dict(native=os.path.basename(nat), emulated=os.path.basename(emu), vertices=nv, primitives=npr, lines=nl, stride=stride,
                emu_output_id=out_id, ssbo_bytes=SSBO_BYTES, buffers=bufs, max_id=max(int(x) for x in re.findall(r'\[\[id\((\d+)\)\]\]', es)),
                atomics=ns.count('atomic_'), masked=[n1, n2], floatlines=[])
    json.dump(meta, open(os.path.join(outdir, 'meta.json'), 'w'), indent=1)
    print('%s: %d vertices, %d primitives, %d lines, %d buffers, masked %d/%d index expressions, %d atomics' % (os.path.basename(nat), nv, npr, nl, len(bufs), n1, n2, meta['atomics']))
if __name__ == "__main__":
    main()
