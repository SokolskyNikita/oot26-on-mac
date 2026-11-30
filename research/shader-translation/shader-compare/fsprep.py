#!/usr/bin/env python3
"""fsprep.py FS.metal OUTDIR: prepare one of the game's fragment shaders for standalone timing (fsxd.swift, fsx2.swift).
Buffer indices are masked to the test buffer sizes (with patch.py); writes fs.metal, a matching vertex
shader vs.metal and meta.json (which argument-buffer slots need a buffer, texture or sampler). Exit 2 = unsupported."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch as P
src, out = sys.argv[1:3]; s = open(src).read()
m = re.search(r'struct spvDescriptorSetBuffer0\s*\{(.*?)\n\};', s, re.S)
sig = re.search(r'^fragment (\w+) main0\((.*)\)$', s, re.M)
if not m or not sig: sys.exit(2)
extra = [x for x in re.findall(r'\[\[buffer\((\d+)\)\]\]', sig.group(2)) if x != '0']
if extra or 'gl_FragDepth' in s or 'uint4 ' in re.search(r'struct main0_out\s*\{(.*?)\};', s, re.S).group(1): sys.exit(2)
body = m.group(1); res = P.resources(s)
tex, samp = [], []
for line in body.split('\n'):
    if 'Overlapping' in line: continue
    t = re.match(r'\s*(?:array<)?(texture2d|texture3d|texture2d_array|texturecube|sampler)(?:<float>)?(?:, (\d+)>)? \w+ \[\[id\((\d+)\)\]\];', line)
    if t: (samp if t.group(1) == 'sampler' else tex).append(dict(kind=t.group(1), count=int(t.group(2) or 1), id=int(t.group(3))))
    elif '[[id(' in line and not re.match(r'\s*(constant|const device|device) \w+\* \w+ \[\[id', line): sys.exit(2)
for r in res.values():
    if r['kind'] == 'constant' and r['count'] & (r['count'] - 1): sys.exit(2)
s2, n = P.mask(s, res)
ins = re.findall(r'(float[234]?) (\w+) \[\[user\(locn(\d+)\)', re.search(r'struct main0_in\s*\{(.*?)\};', s, re.S).group(1)) if 'struct main0_in' in s else []
ncolor = len(re.findall(r'\[\[color\((\d+)\)\]\]', re.search(r'struct main0_out\s*\{(.*?)\};', s, re.S).group(1)))
vs = ['#include <metal_stdlib>', 'using namespace metal;', 'struct VOut { float4 pos [[position]];'] + ['    %s a%s [[user(locn%s)]];' % (t, l, l) for t, _, l in ins] + ['};',
      'vertex VOut main0(uint vid [[vertex_id]]) {', '    VOut o; float2 uv = float2(vid == 1 ? 2.0 : 0.0, vid == 2 ? 2.0 : 0.0); o.pos = float4(uv * 2.0 - 1.0, 0.5, 1.0);']
vs += ['    o.a%s = %s(%s);' % (l, t, ', '.join(['uv.x', 'uv.y', '0.5', '1.0'][:int(t[5:] or 1)])) for t, _, l in ins] + ['    return o;', '}']
os.makedirs(out, exist_ok=True); open(out + '/fs.metal', 'w').write(s2); open(out + '/vs.metal', 'w').write('\n'.join(vs) + '\n')
bufs = [dict(name=k, **{x: v[x] for x in ('id', 'kind', 'elem', 'count')}) for k, v in res.items() if not v['alias']]
ids = [int(x) for x in re.findall(r'\[\[id\((\d+)\)\]\]', body)]
json.dump(dict(buffers=bufs, textures=tex, samplers=samp, ncolor=ncolor, max_id=max(ids) + 64, helpers=len(re.findall(r'spvFMul|spvFAdd', s)), samples=len(re.findall(r'\.sample\(|\.read\(', s)), lines=s.count('\n')), open(out + '/meta.json', 'w'))
