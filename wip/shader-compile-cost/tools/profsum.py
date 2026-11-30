# profsum.py [pass|leaf] PROFILE: summarise a `sample` profile of MTLCompilerService under the compile request.
#   pass (default)  attribute every sample to the deepest "pass-like" frame on its stack
#   leaf            for chosen stack selectors, list where the samples end up (self time) and the first named callee
import re, sys, collections
view = sys.argv[1] if len(sys.argv) > 2 else "pass"
L = open(sys.argv[-1]).read().split("\n")
start = max((i for i, l in enumerate(L) if "split_stack_call" in l), key=lambda i: int(re.search(r"(\d+) split_stack_call", L[i]).group(1)))
rx = re.compile(r"^(\s+[+!:| ]*)(\d+) (.+?)  \(in ([^)]+)\)(.*)")
nodes = []; base = None
for l in L[start:]:
    m = rx.match(l)
    if not m: break
    d = len(m.group(1))
    if base is None: base = d
    elif d <= base: break
    nodes.append((d, int(m.group(2)), m.group(3), m.group(4), m.group(5)))
total = nodes[0][1]
# self counts: a node's samples minus those of its direct children (indented 2 more)
selfs = []
for i, (d, n, *_r) in enumerate(nodes):
    c = 0; j = i + 1
    while j < len(nodes) and nodes[j][0] > d:
        if nodes[j][0] == d + 2: c += nodes[j][1]
        j += 1
    selfs.append(n - c)


def view_pass():
    SKIP = ("PassManager", "PassAdaptor", "FPPassManager", "MPPassManager", "CGSCC", "RepeatedPass", "DevirtSCC", "PassModel", "ModuleInlinerWrapper")
    def label(name, lib):
        m = re.match(r"(?:\(anonymous namespace\)::|llvm::(?:\w+::)*)?([\w<>:, ]+?)::(run|runOnFunction|runOnMachineFunction|runOnModule|runImpl|runOnSCC)\(", name)
        if m and not any(s in name for s in SKIP): return m.group(1).split("::")[-1]
        return None
    phase_keys = [("__clang_metalfe_GPUCompiler_compileFromSourceWrapper", "FE"), ("linkToBufferWrapper", "FE link"), ("AIRNTEmitPipelineImage", "BE"), ("runFrameworkPasses", "BE framework lowering"), ("readModuleFromBinaryRequest", "BE read bitcode")]
    agg = collections.Counter(); stack = []
    for i, (d, n, name, lib, _rest) in enumerate(nodes):
        while stack and stack[-1][0] >= d: stack.pop()
        stack.append((d, name, lib))
        self_n = selfs[i]
        if self_n <= 0: continue
        phase = "other"; lab = None
        for dd, nm, lb in stack:
            for k, p in phase_keys:
                if k in nm: phase = p
            x = label(nm, lb)
            if x: lab = x
        if lab is None:
            lab = "(clang parse/sema/codegen, unsymbolised)" if phase == "FE" else "(driver glue: " + stack[-1][2] + ")"
        agg[(phase, lab)] += self_n
    print("total samples", total)
    byphase = collections.Counter()
    for (p, l), n in agg.items(): byphase[p] += n
    for p, n in byphase.most_common():
        print(f"\n{p}: {100*n/total:.1f}%")
        rest = 0
        for (pp, l), m in sorted(agg.items(), key=lambda x: -x[1]):
            if pp != p: continue
            if 100 * m / total >= 0.7: print(f"   {100*m/total:5.1f}%  {l}")
            else: rest += m
        if rest: print(f"   {100*rest/total:5.1f}%  (smaller items)")


def view_leaf():
    short = [(d, n, re.sub(r"\(.*", "", name)[:64], lib) for d, n, name, lib, _rest in nodes]
    SEL = [("FE InstCombine", lambda st: any("compileFromSource" in s[2] for s in st) and any(s[2].endswith("InstCombinePass::run") for s in st)),
           ("FE unsymbolised (no pass on stack)", lambda st: any("compileFromSource" in s[2] for s in st) and not any("Pass" in s[2] for s in st)),
           ("BE machine passes", lambda st: any("MachineFunctionPass::runOnFunction" in s[2] for s in st)),
           ("BE outside named passes", lambda st: any("AIRNTEmitPipelineImage" in s[2] for s in st) and not any("Pass" in s[2] for s in st)),
           ("FE LICM", lambda st: any("compileFromSource" in s[2] for s in st) and any("LICMPass::run" in s[2] for s in st))]
    res = {k: [0, collections.Counter(), collections.Counter()] for k, _ in SEL}
    stack = []
    for i, nd in enumerate(short):
        while stack and stack[-1][0] >= nd[0]: stack.pop()
        stack.append(nd)
        if selfs[i] <= 0: continue
        for k, f in SEL:
            if f(stack):
                res[k][0] += selfs[i]
                res[k][1][f"{nd[2]} [{nd[3].split('.')[0]}]"] += selfs[i]
                named = [s[2] for s in stack if s[2] != "???" and ("llvm::" in s[2] or "clang" in s[2])]
                res[k][2][named[-1] if named else "?"] += selfs[i]
    for k, (n, leaf, deep) in res.items():
        print(f"\n== {k}: {100*n/total:.1f}% of all samples")
        print("  self time by function:")
        for a, b in leaf.most_common(9): print(f"    {100*b/total:4.1f}%  {a}")
        print("  by deepest named LLVM frame:")
        for a, b in deep.most_common(9): print(f"    {100*b/total:4.1f}%  {a}")


{"pass": view_pass, "leaf": view_leaf}[view]()
