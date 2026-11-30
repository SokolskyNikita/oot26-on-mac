"""Trace the jumpslash code live through Lichii's GDB stub (use_gdbstub=true, port 6543). Its breakpoints (BREAKS)
are the jumpslash work's; another study edits BREAKS or adds its own with "bp NAME OFFSET".

    PYTHONPATH="$(lldb -P)" /usr/bin/python3 bp_logger.py LOGFILE

Design, from reading Lichii's stub (src/core/hle/kernel/physical_core.cpp, arm/dynarmic/arm_dynarmic_64.cpp):
- Software breakpoints are the stub's clean path (the thread context is saved and rewound). Watchpoints drop the
  store and rely on lldb re-stepping it, so this tool sets none. The per-frame clock is two breakpoints: the
  jumpslash node's per-frame method and Fall's scheduler per-frame method.
- Every stop arrives as a plain SIGTRAP, guest faults included (with the debugger enabled an unmapped guest access
  halts the thread). So a stop that matches no breakpoint is a FAULT: it is dumped (registers, stack) and the
  process is left stopped; it is never blindly continued.
- lldb stepping over a breakpoint can hang the guest (seen in the packet log: the stub answers "vCont;s" with a
  stale stop, pc unchanged; lldb steps again and gets no reply). So after each hit this tool moves pc past the
  breakpoint instruction itself, and lldb just continues.
- lldb interrupts (process.Stop) have hung the guest too. Commands are therefore taken at breakpoint stops.
  Only the file jsdbg.int forces an interrupt (for when nothing is firing).

Breakpoints are armed by the "arm" command, sent once after the save has loaded (a breakpoint hit during the map
load was followed by a guest fault; see README.md). Command file jsdbg.cmd (one command per line), read at the next
breakpoint stop: mark TEXT | arm | bp NAME OFFSET | del NAME | any lldb command. Each batch ends with one snapshot line.
Every log line has "w" = wall-clock time, so tools can select a time window without marks.
Offsets are for game 1.1.1 (v131072).

The logger compares what it reads from the guest with the game's own code, so it needs the flat image of the
game's `main` (unpacked from your own dump): $OOT26_MAIN_IMG, else exefs/main.img in this repository or beside it.
"""
import json
import os
import re
import signal
import struct
import sys
import time

import lldb

D = os.path.dirname(os.path.abspath(__file__))
IMG = os.environ.get("OOT26_MAIN_IMG") or next(
    (p for p in (os.path.join(D, "..", "..", "exefs", "main.img"), os.path.join(D, "..", "..", "..", "exefs", "main.img"))
     if os.path.exists(p)), None)
if not IMG:
    raise SystemExit("jsdbg: no image of the game's main: set OOT26_MAIN_IMG to exefs/main.img unpacked from your dump")
CMD, INT = D + "/jsdbg.cmd", D + "/jsdbg.int"
LINK_GLOBAL, LINK_VTABLE = 0x4E371D0, 0x4B25E18
BREAKS = {
    "ja_frame": 0x93BA90,       # ExecutePlayerJumpAttack per-frame method: one stop per running frame of a slash
    "fall_frame": 0x7F3960,     # SelectorPlayerSchedulerFall per-frame method: one stop per running frame of Fall
    "ja_start": 0xA42020,       # JumpAttack node start, x0 = node
    "launch": 0xA42860,         # ExecutePlayerJumpAttack_Launch, x0 = node
    "cf_end": 0xA427D4,         # the state check's "mov w0, #2" block (not busy), x19 = node
    "leave": 0x2B35AA0,         # scheduler leaves JumpAttack (-> Fall / Wait)
    "jreq": 0xB77D18,           # jump height -> speed (0xB77D10 + 8, its pacibsp): s0 = height, x2 = context
    "jump_start": 0x93B000,     # ExecutePlayerJump_StartJump (sets the cap)
    "player_ctor": 0x11A69B0,   # writes FLT_MAX to the cap
}

log = open(sys.argv[1], "a", buffering=1)
stop_flag = False


def emit(**d):
    d["w"] = round(time.time(), 3)
    log.write(json.dumps(d) + "\n")


def on_signal(*_):
    global stop_flag
    stop_flag = True


signal.signal(signal.SIGINT, on_signal)
signal.signal(signal.SIGTERM, on_signal)

dbg = lldb.SBDebugger.Create()
dbg.SetAsync(True)
target = dbg.CreateTarget("")
listener = dbg.GetListener()
err = lldb.SBError()
process = target.ConnectRemote(listener, "connect://127.0.0.1:6543", "gdb-remote", err)
if not err.Success():
    raise SystemExit(f"connect failed: {err}")


def wait_stopped(timeout=10):
    ev = lldb.SBEvent()
    end = time.time() + timeout
    while time.time() < end:
        if process.GetState() == lldb.eStateStopped:
            return True
        listener.WaitForEvent(1, ev)
    return False


def lldb_cmd(c):
    r = lldb.SBCommandReturnObject()
    dbg.GetCommandInterpreter().HandleCommand(c, r)
    return r.GetOutput() or "", r.GetError() or ""


wait_stopped(5)
out, _ = lldb_cmd("process plugin packet monitor get info")
m = re.search(r"response: ([0-9a-f]+)", out)
m = m and re.search(r"(0x[0-9a-f]+) - 0x[0-9a-f]+ Owl\.nss", bytes.fromhex(m.group(1)).decode(errors="replace"))
if not m:
    raise SystemExit(f"jsdbg: the stub's \"get info\" answer names no Owl.nss module, so main's address is unknown: {out[:300]!r}")
base = int(m.group(1), 16)
emit(event="attached", main=hex(base))


def mem(a, n):
    e = lldb.SBError()
    b = process.ReadMemory(a, n, e)
    return b if e.Success() and b and len(b) == n else None


def u64(a):
    b = mem(a, 8)
    return struct.unpack("<Q", b)[0] if b else None


def chain(a, *offs):
    for o in offs:
        if not a:
            return None
        a = u64(a + o)
    return a


def F(b, o):
    return round(struct.unpack_from("<f", b, o)[0], 5)


def U(b, o):
    return struct.unpack_from("<I", b, o)[0]


ptrs = {}       # cached object addresses; dropped when Link's vtable check fails
ja_node = [None]


def resolve():
    link = ptrs.get("link")
    if link and u64(link) == base + LINK_VTABLE:
        return True
    ptrs.clear()
    link = chain(base + LINK_GLOBAL, 0, 0x480)
    if not link or u64(link) != base + LINK_VTABLE:
        return False
    comp = u64(link + 0x270)
    player = chain(comp, 0x358)
    ctrl = chain(comp, 0x50, 0x20, 0x10, 0x8)
    ptrs.update(link=link, player=player, act=chain(player, 0x18, 0x270, 0x188), ctrl=ctrl,
                impl=u64(ctrl + 0x28) if ctrl else None, obj=u64(ctrl + 0x38) if ctrl else None,
                hand=chain(comp, 0x200))
    return True


def slot(p):
    b = mem(p + 0x28, 0x28) if p else None
    if not b:
        return None
    v = U(b, 0)
    return U(b, 0x24) if v == 282 else v


def snapshot():
    if not resolve():
        return {"link_ok": False}
    d = {"link_ok": True}
    link, player, act, impl, obj, hand = (ptrs.get(k) for k in ("link", "player", "act", "impl", "obj", "hand"))
    b = mem(link + 0x31C, 0x78)
    if b:
        d.update(x=F(b, 0), y=F(b, 4), z=F(b, 8), vx=F(b, 0x6C), vy=F(b, 0x70), vz=F(b, 0x74))
    if player:
        b = mem(player + 0x1600, 0x150)                 # 0x1604 .. 0x1748
        if b:
            d.update(atk_buf=[F(b, 0x1C), F(b, 0x04)],  # [+0x161C (button 6), +0x1604 (button 18)]
                     cooldowns=[F(b, 0x118), F(b, 0x124), F(b, 0x130), F(b, 0x13C)])
        b = mem(player + 0x18E8, 8)
        if b:
            cap = F(b, 0)
            d.update(cap="MAX" if cap > 1e37 else cap, takeoffY=F(b, 4))
        b = mem(player + 0x7D8, 4)
        k = U(b, 0) if b else None
        d["weapon_kind"] = -1 if k == 0xFFFFFFFF else k
        b = mem(player + 0x13D0, 1)
        d["ground"] = b[0] & 1 if b else None
        b = mem(player + 0x1C74, 4)
        d["lock"] = U(b, 0) if b else None
        d["buttons"] = hex(chain(player, 0x40, 0) or 0)
        d["held"] = hex(chain(player, 0x50, 0) or 0)
    if act:
        b = mem(act + 0x1C0, 0x10)
        h = mem(act + 0x54, 12)
        if b:
            m, w = struct.unpack("<QQ", b)
            d["act"] = {"main": slot(m), "weapon": slot(w), "prev": list(struct.unpack("<3I", h)) if h else None}
    if impl:
        b = mem(impl + 0x1C0, 0x1C)
        g = mem(impl + 0x234, 0x28)
        if b:
            d.update(move_dir=[F(b, 0), F(b, 4), F(b, 8)], req_speed=F(b, 0x18))
        if g:
            d.update(g_base=[F(g, 0), F(g, 4), F(g, 8)], g_scale=F(g, 0x18), g_eff=[F(g, 0x1C), F(g, 0x20), F(g, 0x24)])
    if obj:
        b = mem(obj + 0x120, 0x74)
        if b:
            d.update(obj120=F(b, 0), obj190=b[0x70])
    if hand:
        b = mem(hand + 5050, 2)
        if b:
            d["hand_flags"] = [b[0], b[1]]
    if ja_node[0]:
        b = mem(ja_node[0] + 0x20, 0x38)
        if b:
            d.update(node_phase=U(b, 0), node_cd=[F(b, 4), F(b, 8), F(b, 12)], node_30=b[0x10], node_54=U(b, 0x34))
    return d


bp_by_addr = {}   # address -> (name, lldb breakpoint id)
bp_insn = {}      # address -> the original instruction word, from the image
PACIBSP, MOV_W0_2 = 0xD503237F, 0x52800040
hits = {}


def add_bp(name, off):
    bp = target.BreakpointCreateByAddress(base + off)
    bp_by_addr[base + off] = (name, bp.GetID())
    live = mem(base + off, 4)
    with open(IMG, "rb") as img:
        img.seek(off)
        word = img.read(4)
        same = live == word
    bp_insn[base + off] = struct.unpack("<I", word)[0]
    emit(event="bp", name=name, skippable=bp_insn[base + off] in (PACIBSP, MOV_W0_2), addr=hex(base + off), off=hex(off), resolved=bp.GetNumResolvedLocations(),
         matches_image=same)


def del_bp(name):
    for a, (n, bid) in list(bp_by_addr.items()):
        if n == name:
            target.BreakpointDelete(bid)
            del bp_by_addr[a]
            emit(event="bp_deleted", name=name)


def run_cmds(path):
    cmds = open(path).read().splitlines()
    os.remove(path)
    for c in cmds:
        if c.startswith("mark "):
            emit(event="MARK", text=c[5:], hits=dict(hits))
        elif c == "arm":
            for _n, _o in BREAKS.items():
                if _n not in [v[0] for v in bp_by_addr.values()]:
                    add_bp(_n, _o)
        elif c.startswith("bp "):
            _, name, off = c.split()
            add_bp(name, int(off, 16))
        elif c.startswith("del "):
            del_bp(c.split()[1])
        elif c.strip():
            o, e = lldb_cmd(c)
            emit(event="cmd", cmd=c, out=o[-4000:], err=e)
    emit(event="snapshot", **snapshot())


def handle(thread, t):
    frame = thread.GetFrameAtIndex(0)
    pc = frame.GetPC()
    if pc not in bp_by_addr:
        return False
    name = bp_by_addr[pc][0]
    reg = lambda r: frame.FindRegister(r).GetValueAsUnsigned()
    hits[name] = hits.get(name, 0) + 1
    if name in ("ja_start", "launch"):
        ja_node[0] = reg("x0")
    d = snapshot()
    if name == "jreq":
        ctx = reg("x2")
        b = mem(ctx + 0x18, 0x30)
        try:
            d["height"] = float(frame.FindRegister("s0").GetValue())
        except (TypeError, ValueError):
            d["height"] = str(frame.FindRegister("s0").GetValue())
        if b:
            d.update(g_ctx=[F(b, 0), F(b, 4), F(b, 8)], dt=F(b, 0x2C))
    if name not in ("ja_frame", "fall_frame"):
        d["lr"] = hex(reg("lr") - base)
    emit(t=t, event=name, **d)
    # Never let lldb single-step over the breakpoint: Lichii's stub sometimes answers the step with a stale stop
    # (pc unchanged) and the retried step never returns, which hangs the guest. The breakpoints sit on a pacibsp
    # (a HINT, which the JIT treats as a NOP) or on "mov w0, #2", so do the instruction's work here and move on.
    insn = bp_insn.get(pc)
    if insn == MOV_W0_2:
        frame.FindRegister("x0").SetValueFromCString("2")
    if insn in (PACIBSP, MOV_W0_2):
        if not frame.SetPC(pc + 4):
            emit(event="WARN", note="SetPC failed; lldb will single-step", name=name)
    return True


def dump_fault(t):
    rows = []
    for i in range(process.GetNumThreads()):
        th = process.GetThreadAtIndex(i)
        f = th.GetFrameAtIndex(0)
        pc = f.GetPC()
        inside = base <= pc < base + 0x5000000
        rows.append((th.GetIndexID(), hex(th.GetThreadID()), hex(pc), hex(pc - base) if inside else None,
                     th.GetStopReason(), th.GetStopDescription(80)))
    sus = [r for r in rows if r[4] not in (lldb.eStopReasonNone, lldb.eStopReasonInvalid)]
    emit(t=t, event="FAULT", stopped_threads=sus, n_threads=len(rows))
    for r in sus[:3]:
        th = process.GetThreadByIndexID(r[0])
        f = th.GetFrameAtIndex(0)
        R = lambda n: f.FindRegister(n).GetValueAsUnsigned()
        regs = {n: hex(R(n)) for n in ["pc", "lr", "sp", "fp"] + [f"x{i}" for i in range(29)]}
        sp = R("sp")
        b = mem(sp, 8 * 64)
        stack = [hex(v) for v in struct.unpack("<64Q", b)] if b else None
        code = mem(R("pc") - 16, 32)
        ref = None
        off = R("pc") - 16 - base
        if 0 <= off < 0x4A00000:
            with open(IMG, "rb") as img:
                img.seek(off)
                ref = img.read(32)
        emit(event="FAULT_THREAD", index=r[0], tid=r[1], regs=regs, stack=stack, lr_off=hex(R("lr") - base),
             code=code.hex() if code else None, code_in_image=ref.hex() if ref else None,
             code_corrupted=bool(ref and code and ref != code))


lldb_cmd(f'log enable -f "{os.path.dirname(os.path.abspath(sys.argv[1]))}/gdbremote.log" gdb-remote packets')   # packet trace, beside the log
t0 = time.time()
_ev = lldb.SBEvent()
while listener.GetNextEvent(_ev):      # drop the attach stop event
    pass
process.Continue()
held = False            # True once a fault was seen: the process stays stopped until "continue" arrives in jsdbg.int
while not stop_flag:
    if os.path.exists(INT):
        if not held and process.GetState() != lldb.eStateStopped:
            process.Stop()
            _ev = lldb.SBEvent()        # wait for the interrupt's own stop event, so it is not taken for a fault later
            _end = time.time() + 5
            while time.time() < _end:
                if listener.WaitForEvent(1, _ev) and lldb.SBProcess.GetStateFromEvent(_ev) == lldb.eStateStopped:
                    break
        _ev = lldb.SBEvent()
        while listener.GetNextEvent(_ev):      # drop the interrupt's own stop event so it is not taken for a fault
            pass
        cmds = open(INT).read()
        os.remove(INT)
        if held and "continue" in cmds.split():
            held = False
        rest = "\n".join(c for c in cmds.splitlines() if c.strip() and c.strip() != "continue")
        if rest:
            with open(CMD, "w") as _f:
                _f.write(rest + "\n")
            run_cmds(CMD)
        if not held:
            process.Continue()
        continue
    ev = lldb.SBEvent()
    if not listener.WaitForEvent(1, ev):
        continue
    if not lldb.SBProcess.EventIsProcessEvent(ev):
        continue
    state = lldb.SBProcess.GetStateFromEvent(ev)
    if state == lldb.eStateExited:
        emit(event="exited")
        break
    if state != lldb.eStateStopped or held:
        continue
    if lldb.SBProcess.GetRestartedFromEvent(ev) or process.GetState() != lldb.eStateStopped:
        continue                # a stale stop event (the attach stop, or one the process already moved past)
    t = round(time.time() - t0, 3)
    matched = handle(process.GetSelectedThread(), t)
    if not matched:
        for i in range(process.GetNumThreads()):
            if handle(process.GetThreadAtIndex(i), t):
                matched = True
                break
    if matched:
        if os.path.exists(CMD):
            run_cmds(CMD)
        process.Continue()
    else:
        dump_fault(t)
        held = True
        emit(event="HELD", note="guest fault: process left stopped; write 'continue' to jsdbg.int to resume")

if not held:
    process.Detach()
emit(event="detached")
