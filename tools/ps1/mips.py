"""A small assembler for our MIPS I code, with the checks that real consoles need and emulators forgive.

Source: one instruction a line, "label:" on its own line, "#" comments. Delay slots are written out by hand.
Checked: the instruction after a load must not use the loaded register; no branch or jump in a delay slot; a load in a
delay slot is refused when the branch target or the next instruction uses the register, or when the target is not in this
code; odd offsets, odd jump targets and shifts over 31."""
import re
import struct

REG = {n: i for i, n in enumerate("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split())}
R3 = {"addu": 0x21, "subu": 0x23, "and": 0x24, "or": 0x25, "xor": 0x26, "nor": 0x27, "slt": 0x2A, "sltu": 0x2B}
SHIFT = {"sll": 0, "srl": 2, "sra": 3}
SHIFTV = {"sllv": 4, "srlv": 6, "srav": 7}
IMM = {"addiu": 9, "slti": 10, "sltiu": 11, "andi": 12, "ori": 13, "xori": 14}
LOAD = {"lb": 32, "lh": 33, "lw": 35, "lbu": 36, "lhu": 37}
STORE = {"sb": 40, "sh": 41, "sw": 43}
BRANCH = {"beq": 4, "bne": 5, "blez": 6, "bgtz": 7, "bltz": 1, "bgez": 1}


def hi(v):
    return (v + 0x8000) >> 16 & 0xFFFF


def lo(v):
    return ((v & 0xFFFF) ^ 0x8000) - 0x8000


def assemble(source, base, symbols):
    lines, labels, pc = [], dict(symbols), base
    for raw in source.splitlines():
        t = raw.split("#")[0].strip()
        if not t:
            continue
        if t.endswith(":"):
            assert t[:-1] not in labels, t
            labels[t[:-1]] = pc
            continue
        lines.append((pc, t))
        pc += 4

    def val(x):
        m = re.fullmatch(r"(hi|lo)\((.+)\)", x)
        if m:
            return (hi if m[1] == "hi" else lo)(val(m[2]))
        return eval(x, {"__builtins__": {}}, labels)          # our own source only

    def imm(x, signed=True):
        v = val(x)
        if not (-0x8000 <= v < 0x8000 if signed else 0 <= v < 0x10000):
            raise SystemExit(f"value out of range: {x} = {v}")
        return v & 0xFFFF

    words, info = [], []                                       # info: (reads, writes, is load, target or None, is jump)
    for pc, t in lines:
        op, _, rest = t.partition(" ")
        a = [x.strip() for x in rest.split(",")] if rest else []
        r = lambda i: REG[a[i]]  # noqa: E731
        if op == "nop":
            w, i = 0, ((), None, 0, None, 0)
        elif op == "move":
            w, i = r(1) << 21 | r(0) << 11 | 0x21, ((r(1),), r(0), 0, None, 0)
        elif op in R3:
            w, i = r(1) << 21 | r(2) << 16 | r(0) << 11 | R3[op], ((r(1), r(2)), r(0), 0, None, 0)
        elif op in SHIFT:
            w, i = r(1) << 16 | r(0) << 11 | (val(a[2]) & 31) << 6 | SHIFT[op], ((r(1),), r(0), 0, None, 0)
        elif op in SHIFTV:
            w, i = r(2) << 21 | r(1) << 16 | r(0) << 11 | SHIFTV[op], ((r(1), r(2)), r(0), 0, None, 0)
        elif op in IMM:
            w, i = IMM[op] << 26 | r(1) << 21 | r(0) << 16 | imm(a[2], op[0] in "as" and op != "andi"), ((r(1),), r(0), 0, None, 0)
        elif op == "li":
            w, i = 9 << 26 | r(0) << 16 | imm(a[1]), ((), r(0), 0, None, 0)
        elif op == "lui":
            w, i = 15 << 26 | r(0) << 16 | imm(a[1], False), ((), r(0), 0, None, 0)
        elif op in LOAD or op in STORE:
            m = re.fullmatch(r"(.*)\((\w+)\)", a[1])
            b = REG[m[2]]
            w = (LOAD.get(op) or STORE[op]) << 26 | b << 21 | r(0) << 16 | imm(m[1])
            i = ((b,), r(0), 1, None, 0) if op in LOAD else ((b, r(0)), None, 0, None, 0)
        elif op in BRANCH:
            two = op in ("beq", "bne")
            d = (val(a[-1]) - pc - 4) // 4
            assert -0x8000 <= d < 0x8000
            rt = r(1) if two else (1 if op == "bgez" else 0)
            w = BRANCH[op] << 26 | r(0) << 21 | rt << 16 | d & 0xFFFF
            i = ((r(0), r(1)) if two else (r(0),), None, 0, val(a[-1]), 1)
        elif op == "b":
            d = (val(a[0]) - pc - 4) // 4
            w, i = 4 << 26 | d & 0xFFFF, ((), None, 0, val(a[0]), 2)
        elif op in ("j", "jal"):
            w = (2 if op == "j" else 3) << 26 | (val(a[0]) & 0x0FFFFFFF) >> 2
            i = ((), 31 if op == "jal" else None, 0, val(a[0]), 2 if op == "j" else 3)
        elif op == "divu":
            w, i = r(0) << 21 | r(1) << 16 | 0x1B, ((r(0), r(1)), None, 0, None, 0)
        elif op == "mflo":                                     # the processor waits for the result by itself
            w, i = r(0) << 11 | 0x12, ((), r(0), 0, None, 0)
        elif op == "jr":
            w, i = r(0) << 21 | 8, ((r(0),), None, 0, None, 2)
        else:
            raise SystemExit(f"unknown instruction: {t}")
        if op in SHIFT and not 0 <= val(a[2]) < 32:
            raise SystemExit(f"shift: {t}")
        if op in LOAD or op in STORE:
            if w & {"h": 1, "w": 3}.get(op[1], 0):
                raise SystemExit(f"odd offset: {t}")
        if i[3] is not None and i[3] % 4:
            raise SystemExit(f"jump target: {t}")
        words.append(w)
        info.append(i)
    n = len(info)
    for k, (_, wr, load, _, jump) in enumerate(info):
        text = f"{lines[k][0]:08X} {lines[k][1]}"
        if jump and (k + 1 >= n or info[k + 1][4]):
            raise SystemExit(f"jump without a proper delay slot: {text}")
        if load and wr:
            if k + 1 >= n:
                raise SystemExit(f"load at the end: {text}")
            after = [k + 1]
            if k and info[k - 1][4]:                           # the load itself sits in a delay slot
                target, kind = info[k - 1][3], info[k - 1][4]
                after = [] if kind >= 2 else after
                if target is not None and base <= target < base + 4 * n:
                    after.append((target - base) // 4)
                else:
                    raise SystemExit(f"load before a jump out of this code: {text}")
            for q in after:
                if wr in info[q][0]:
                    raise SystemExit(f"load delay: {text} -> {lines[q][1]}")
    return struct.pack(f"<{n}I", *words), labels


def pairs(words, start, end, gp):
    """Addresses that a function loads or uses: lui with a following low half (signed, or ori), or gp-relative. -> list of (address, instruction)"""
    high, out = {}, []
    for w in words[start:end]:
        op, rs, rt, rd = w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31
        im = lo(w)
        if op == 15:
            high[rt] = (w & 0xFFFF) << 16
        elif op == 0:
            if w & 63 == 0x21 and (rs in high) != (rt in high):         # base + index keeps the base
                high[rd] = high[rs] if rs in high else high[rt]
            elif w & 63 not in (8, 24, 25):
                high.pop(rd, None)
        elif op == 9 or 32 <= op < 48:
            at = gp + im if rs == 28 else high[rs] + im if rs in high else None
            if at is not None:
                out.append((at & 0xFFFFFFFF, w))
            if op < 40:
                high.pop(rt, None)
                if op == 9 and at is not None:
                    high[rt] = at
        elif op == 13:                                      # lui + ori: the low half has no sign
            at = high[rs] | w & 0xFFFF if rs in high and not high[rs] & 0xFFFF else None
            high.pop(rt, None)
            if at is not None:
                out.append((at, w))
                high[rt] = at
        elif 8 <= op < 15:
            high.pop(rt, None)
    return out


def code_area(b):
    """First and last byte of the machine code: from the first stack frame to the last return. Words there are not text."""
    words = struct.unpack(f"<{len(b) // 4}I", b[:len(b) // 4 * 4])
    frames = [k for k, w in enumerate(words) if w >> 16 == 0x27BD and w & 0x8000]
    ends = [k for k, w in enumerate(words) if w == 0x03E00008]
    for k in range(len(ends) - 1, 0, -1):                     # a few words of data more than 64 KB behind the code can look like a return
        if ends[k] - ends[k - 1] > 0x4000 and len(ends) - k < 10:
            ends = ends[:k]
            break
    return (frames[0] * 4, ends[-1] * 4 + 8) if frames and ends else (0, 0)
