"""Are two runs on the same xorshift128 stream? From each sample of run A, step forward up to N draws and look for
any sample of run B (a sample can be torn: the four words are not read atomically). Prints the first hit."""
import json, sys, itertools
M = 0xFFFFFFFF
def step(s):
    x, y, z, w = s; t = (x ^ (x << 11)) & M
    return (y, z, w, (w ^ (w >> 19) ^ t ^ (t >> 8)) & M)
recs = [json.loads(l) for l in open(sys.argv[1])]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20_000_000
runs = {r["run"].split("/")[-1]: [(x["frame"][0], tuple(int(v, 16) for v in x["state"])) for x in r["samples"]] for r in recs}
for a, b in itertools.permutations(runs, 2):
    targets = {st: f for f, st in runs[b]}
    fa, s = runs[a][0]
    for n in range(N):
        if s in targets:
            print(f"{b} (frame {targets[s]}) is {n:,} draws after {a} (frame {fa})"); break
        s = step(s)
    else:
        print(f"{b}: none of its samples within {N:,} draws after {a} (frame {fa})")
