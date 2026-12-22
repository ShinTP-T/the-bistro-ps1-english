"""The English text routine. It takes the place of the game's four text functions, which lie together in every program that shows text:

glyph (1312 bytes): draws one 12x12 character into a buffer of 3x12 words      -> our code
three functions that print a string, 24 and 36 or 40 cells a line   -> jumps to our code

Same buffers, same uploads (3x12 words, each followed by DrawSync) and same codes as the original, so Japanese text comes out identical.
New: letters of one byte (font.py) take only the width they need; 0x99 n sets the column or draws a letter of the second set."""
import struct

import font
import mips

CODE = """
text_main:                      # a0 = string, a1 = line width in words
  addiu sp, sp, -0x70
  sw ra, 0x68(sp)
  sw fp, 0x64(sp)
  sw s7, 0x60(sp)
  sw s6, 0x5C(sp)
  sw s5, 0x58(sp)
  sw s4, 0x54(sp)
  sw s3, 0x50(sp)
  sw s2, 0x4C(sp)
  sw s1, 0x48(sp)
  sw s0, 0x44(sp)
@LOAD@
  move s3, zero                 # pen inside the cell, 0..11
  li fp, INDENT                 # margin before the first letter of a line; none before a Japanese character
  move s4, zero                 # number of the current cell buffer, 0..15
  jal clear
  move a0, zero
  jal clear
  li a0, 1
next:
  lbu t0, 0(s0)
  addiu s0, s0, 1
  beq t0, zero, finish
  li t1, 0x30
  beq t0, t1, finish
  li t1, 0x52
  beq t0, t1, newline
  li t1, 0x43
  beq t0, t1, colour
  li t1, 0x54
  beq t0, t1, skip
  li t1, 0x99
  beq t0, t1, column
  sltiu t1, t0, 0x9A
  bne t1, zero, twobyte
  addiu t0, t0, -0x9A           # one byte: our letters
letter:                         # t0 = number of the letter
  lui t2, hi(FONT)
  addiu t2, t2, lo(FONT)
  addu s3, s3, fp
  move fp, zero
  andi t3, s1, 63               # column 255 of a video page is never shown (a sprite ends before it): a letter steps over it
  sll t3, t3, 2
  li a2, EDGE
  subu a2, a2, t3               # that column, counted from the current cell
  slt t3, a2, s3
  beq t3, zero, crossing
  nop
  li a2, 99                     # already behind it
crossing:
  addu t1, t2, t0
  lbu t8, 0(t1)                 # width
  sll t1, t0, 1
  addu t1, t1, t0
  sll t1, t1, 3
  addu t1, t1, t2
  b blit
  addiu t9, t1, GLYPHS          # 12 rows of 16 bits, leftmost pixel in the top bit
twobyte:
  addiu t0, t0, 0x9A
  lbu t1, 0(s0)
  addiu s0, s0, 1
@LATIN@
  move fp, zero
  li a2, 99
  li t8, 12
  addiu t9, sp, 0x20            # rows are collected on the stack
  li t2, 0x20
  beq t0, t2, blank
  li t2, 4400
  addiu t3, t0, -0x81
  sll t4, t3, 7                 # * 188
  sll t5, t3, 6
  addu t4, t4, t5
  sll t5, t3, 2
  subu t4, t4, t5
  addiu t1, t1, -0x40
  slti t5, t1, 0x3F
  bne t5, zero, cell
  nop
  addiu t1, t1, -1
cell:
  addu t1, t1, t4
  sltu t5, t1, t2
  beq t5, zero, blank           # outside the font
  move t3, zero
rowof80:                        # t1 = cell number -> t3 row, t1 column
  slti t5, t1, 80
  bne t5, zero, found
  nop
  addiu t1, t1, -80
  b rowof80
  addiu t3, t3, 1
found:
  sll t4, t3, 5                 # 12 rows * 120 bytes = 1440 = 1024 + 256 + 128 + 32
  sll t5, t3, 7
  addu t4, t4, t5
  sll t5, t3, 8
  addu t4, t4, t5
  sll t5, t3, 10
  addu t4, t4, t5
  lui t2, hi(BMP + 0x3E + 659 * 120)
  addiu t2, t2, lo(BMP + 0x3E + 659 * 120)
  subu t2, t2, t4
  sll t5, t1, 1
  addu t5, t5, t1               # column * 12 / 8
  srl t5, t5, 1
  addu t2, t2, t5
  andi t1, t1, 1
  sll t1, t1, 2                 # odd columns start in the middle of a byte
  li t4, 12
  move t5, t9
fetch:
  lbu t6, 0(t2)
  lbu t7, 1(t2)
  sll t6, t6, 8
  or t6, t6, t7
  nor t6, t6, zero              # ink is 0 in the picture
  sllv t6, t6, t1
  andi t6, t6, 0xFFF0
  sh t6, 0(t5)
  addiu t5, t5, 2
  addiu t4, t4, -1
  bne t4, zero, fetch
  addiu t2, t2, -120
  b blit
  nop
blank:
  sw zero, 0x20(sp)
  sw zero, 0x24(sp)
  sw zero, 0x28(sp)
  sw zero, 0x2C(sp)
  sw zero, 0x30(sp)
  sw zero, 0x34(sp)
blit:                           # t9 = rows, t8 = width
  jal buffer
  move a0, s4
  move t2, v0                   # current cell
  addiu a0, s4, 1
  jal buffer
  andi a0, a0, 15
  move t3, v0                   # the cell after it
  li t4, 12
line:
  lhu t0, 0(t9)
  addiu t9, t9, 2
  move t1, s3
dots:
  beq t0, zero, linedone
  andi t5, t0, 0x8000
  beq t5, zero, dotdone
  slt t7, t1, a2
  xori t7, t7, 1
  addu t7, t1, t7
  slti t5, t7, 12
  bne t5, zero, here
  move t6, t2
  move t6, t3
  addiu t7, t7, -12
here:
  srl t5, t7, 2
  sll t5, t5, 1
  addu t6, t6, t5
  andi t7, t7, 3
  sll t7, t7, 2
  andi t5, s6, 15
  sllv t5, t5, t7
  lhu t7, 0(t6)
  nop
  or t7, t7, t5
  sh t7, 0(t6)
dotdone:
  sll t0, t0, 1
  andi t0, t0, 0xFFFF
  b dots
  addiu t1, t1, 1
linedone:
  addiu t2, t2, 6
  addiu t4, t4, -1
  bne t4, zero, line
  addiu t3, t3, 6
  addu s3, s3, t8
  slt t0, a2, s3
  addu s3, s3, t0
  slti t0, s3, 12
  bne t0, zero, next
  nop
  jal upload                    # the cell is full
  addiu s3, s3, -12
  addiu s1, s1, 3
@STEP@
  slt t0, s1, s5
  bne t0, zero, next
  addiu t1, s2, PITCH
  move s2, t1
  lw s1, 0x40(sp)
  slt t0, s2, s7
  bne t0, zero, next
  nop
  b leave
  nop
newline:
  jal flush
  li fp, INDENT
  lw s1, 0x40(sp)
  b next
  addiu s2, s2, PITCH
colour:
  lbu t0, 0(s0)
  addiu s0, s0, 1
  addiu t1, t0, -0x30
  sltiu t2, t1, 10
  bne t2, zero, setcolour
  nop
  addiu t1, t0, -0x37
setcolour:
  move s6, t1
  lui t2, hi(COLOUR)
  b next
  sh s6, lo(COLOUR)(t2)
skip:
  lbu t0, 0(s0)
  addiu s0, s0, 1
  addiu t0, t0, -0x30
  sltiu t1, t0, 10
  beq t1, zero, next
  sll t1, t0, 1
  beq t0, zero, next
  addu t1, t1, t0
  beq s3, zero, skipmove
  sw t1, 0x3C(sp)
  jal upload
  nop
skipmove:
  lw t1, 0x3C(sp)
  b next
  addu s1, s1, t1
column:
  lbu t0, 0(s0)
  addiu s0, s0, 1
  sltiu t1, t0, 0x60
  beq t1, zero, letter          # second set: its letters follow the first in the table
  addiu t0, t0, SECOND
  addiu t0, t0, -SECOND - 0x20
  jal flush
  sw t0, 0x3C(sp)
  lw t0, 0x3C(sp)
  li fp, INDENT
  sll t1, t0, 1
  addu t1, t1, t0
  lw t2, 0x40(sp)
  b next
  addu s1, t2, t1
finish:
  jal flush
  nop
leave:
  lw ra, 0x68(sp)
  lw fp, 0x64(sp)
  lw s7, 0x60(sp)
  lw s6, 0x5C(sp)
  lw s5, 0x58(sp)
  lw s4, 0x54(sp)
  lw s3, 0x50(sp)
  lw s2, 0x4C(sp)
  lw s1, 0x48(sp)
  lw s0, 0x44(sp)
  jr ra
  addiu sp, sp, 0x70

flush:                          # upload the cell that is begun, if any
  beq s3, zero, noflush
  nop
  j upload
  move s3, zero
noflush:
  jr ra
  nop

upload:                         # current cell -> video memory at s1, s2; go on with the next buffer
  sw ra, 0x18(sp)
  sh s1, 0x10(sp)
  sh s2, 0x12(sp)
  li t0, 3
  sh t0, 0x14(sp)
  li t0, 12
  sh t0, 0x16(sp)
  jal buffer
  move a0, s4
  move a1, v0
  jal LOADIMAGE
  addiu a0, sp, 0x10
  jal DRAWSYNC
  move a0, zero
  addiu s4, s4, 1
  andi s4, s4, 15
  addiu a0, s4, 1
  andi a0, a0, 15
  lw ra, 0x18(sp)
clear:                          # a0 = buffer number; empties it (falls through from upload)
  sll v0, a0, 3
  sll v1, a0, 6
  addu v0, v0, v1
  lui v1, hi(CELLS)
  addiu v1, v1, lo(CELLS)
  addu v0, v0, v1
  addiu v1, v0, 0x48
wipe:
  sw zero, 0(v0)
  addiu v0, v0, 4
  bne v0, v1, wipe
  nop
  jr ra
  nop

buffer:                         # a0 = number -> v0 = address
  sll v0, a0, 3
  sll v1, a0, 6
  addu v0, v0, v1
  lui v1, hi(CELLS)
  addiu v1, v1, lo(CELLS)
  jr ra
  addu v0, v0, v1
"""
WIDTH = """
measure:                        # a0 = string -> v0 = twice the number of 12-pixel cells that it takes; the order ticker expects a byte count
  li v0, INDENT + 11
  lui t2, hi(FONT)
  addiu t2, t2, lo(FONT)
measurenext:
  lbu t0, 0(a0)
  addiu a0, a0, 1
  beq t0, zero, measured
  sltiu t1, t0, 0x9A
  beq t1, zero, measureone
  addiu t0, t0, -0x9A
  lbu t1, 0(a0)
  addiu a0, a0, 1
  li t3, 0x99 - 0x9A
  bne t0, t3, measureadd        # two bytes: Japanese
  li t0, 12
  addiu t0, t1, SECOND
measureone:
  addu t0, t0, t2
  lbu t0, 0(t0)
  nop
measureadd:
  b measurenext
  addu v0, v0, t0
measured:
  li t1, 12
  divu v0, t1
  mflo v0
  jr ra
  sll v0, v0, 1
"""
LOAD = """
  move s0, a0
  lui t0, hi(PEN_X)
  lh s1, lo(PEN_X)(t0)
  lui t0, hi(PEN_Y)
  lh s2, lo(PEN_Y)(t0)
  addu s5, s1, a1               # right edge
  sw s1, 0x40(sp)               # left edge
  addiu s7, s2, 0xFC            # lower edge
  lui t0, hi(COLOUR)
  lhu s6, lo(COLOUR)(t0)
"""
LATIN = """
  li t2, 0x82                   # full-width letters and digits (the name that the player enters) become ours
  bne t0, t2, japanese
  addiu t3, t1, -0x81
  sltiu t3, t3, 26
  bne t3, zero, letter          # a to z
  addiu t0, t1, 0x60 - 0x9A
  addiu t3, t1, -0x60
  sltiu t3, t3, 26
  bne t3, zero, letter          # A to Z
  addiu t0, t1, 0x61 - 0x9A
  addiu t3, t1, -0x4F
  sltiu t3, t3, 10
  bne t3, zero, letter          # 0 to 9
  nop
  li t0, 0x82
japanese:
"""
ENTRY = "  j text_main\n  li a1, {}\n"


def source(load=LOAD, step="", latin=""):
    """The routine with its first part (where the text and the place come from), an extra step after each cell, and the full-width letters."""
    return CODE.replace("@LOAD@", load).replace("@STEP@", step).replace("@LATIN@", latin)


def u32(b, p):
    return struct.unpack_from("<I", b, p)[0]


START = struct.pack("<3I", 0x00E07021, 0x30C6000F, 0x00005821)      # move t6,a3; andi a2,a2,15; move t3,zero
GLYPH = 1312
SHAPES = {(752, 652, 644), (652, 652, 644)}                         # the restaurants and the title; the ending
NAMES = (644, 644, 704)                                             # name entry and choice of place: the third function lays out the letter
#                                                                     table and stays, with the glyph function; the second has no caller


def find(exe):
    """Places in one program, or None. Every value is read from the original code, and the functions must have the known shape."""
    base = u32(exe, 24)
    body = exe[2048:]
    at = body.find(START)
    if at < 0:
        return None
    if at % 4 or body.find(START, at + 4) >= 0:
        raise SystemExit("text functions: not exactly one place")
    words = struct.unpack(f"<{len(body) // 4}I", body)
    gp = next(((w & 0xFFFF) << 16) + mips.lo(words[k + j]) for k, w in enumerate(words) if w >> 16 == 0x3C1C
              for j in range(1, 8) if words[k + j] >> 16 == 0x279C)
    p, k = [at // 4, at // 4 + GLYPH // 4], at // 4 + GLYPH // 4
    while len(p) < 5:                                               # three functions follow; each ends with jr ra + delay slot
        if words[k] == 0x03E00008:
            p.append(k + 2)
        k += 1
    shape = tuple((b - a) * 4 for a, b in zip(p[1:], p[2:]))
    if words[p[1] - 2] != 0x03E00008 or shape not in SHAPES | {NAMES}:
        return None                                                 # a relative with other arguments: catalogue.py
    addr = [base + 4 * x for x in p]
    second = (addr[2] & 0x0FFFFFFF) >> 2
    if shape == NAMES and {0x0C000000 | second, 0x08000000 | second, addr[2]} & set(words):
        raise SystemExit("the second function has a caller")
    widths = []
    for a, b in zip(p[1:3 if shape == NAMES else 4], p[2:]):
        w = {x & 0xFFFF for x in words[a:b] if x >> 26 == 9 and x >> 21 & 31 == x >> 16 & 31 != 29 and x & 0xFFFF in (0x48, 0x6C, 0x78)}
        assert len(w) == 1, "line width"
        widths.append(w.pop())
    users = [k for k, w in enumerate(words) if w == 0x0C000000 | (addr[0] & 0x0FFFFFFF) >> 2]
    if len(users) != 3 or not all(p[1] <= k < p[4] for k in users):
        raise SystemExit("the glyph function has other users")
    text = mips.pairs(words, p[1], p[2], gp)
    half = [a for a, w in text if w >> 26 in (33, 37)]               # lh / lhu: pen x, pen y, colour
    cells = [a for a, w in text if w >> 26 == 9 and a > base]
    calls = [((w & 0x3FFFFFF) << 2) | 0x80000000 for w in words[p[1]:p[2]] if w >> 26 == 3]
    pixels = {a for a, w in mips.pairs(words, p[0], p[1], gp) if w >> 26 == 36}
    if len(calls) != 3 or calls[0] != addr[0] or half[1] != half[0] + 2 or half[0] + 4 not in half or len(set(cells)) != 1:
        raise SystemExit("text functions: not as expected")
    picture = min(pixels) - 0x3E
    if picture != max(a for a, w in mips.pairs(words, p[4], p[4] + 8, gp) if w >> 26 == 9):    # the loader reads KANJI.BMP to the same place
        raise SystemExit("KANJI.BMP: two different places")
    return {"base": base, "places": addr, "shape": shape, "widths": widths, "PEN_X": half[0], "PEN_Y": half[0] + 2, "COLOUR": half[0] + 4,
            "CELLS": cells[0], "BMP": picture, "FONT": picture + font.OFFSET, "LOADIMAGE": calls[1], "DRAWSYNC": calls[2]}


def patch(exe, ticker=None):
    """Program with our text routine, or None if its text functions are not of this kind. ticker = (address, word) of the call that measures the
    order ticker's text."""
    f = find(exe)
    if f is None:
        return None
    names = {k: v for k, v in f.items() if k.isupper()}
    names |= {"INDENT": font.INDENT, "GLYPHS": font.GLYPHS, "SECOND": font.COUNT - 0x60, "PITCH": 14, "EDGE": 255}
    place = f["places"]
    small = f["shape"] == NAMES
    start, room = (place[1] + 8, place[3] - place[1] - 8) if small else (place[0], GLYPH)
    code, labels = mips.assemble(source(latin="" if small else LATIN), start, names)
    if len(code) > room:
        raise SystemExit("our routine is too long")
    out = bytearray(exe)

    def put(addr, data, room):
        p = addr - f["base"] + 2048
        out[p:p + room] = data.ljust(room, b"\0")
    put(start, code, room)
    if small:
        put(place[1], mips.assemble(ENTRY.format(f["widths"][0]), place[1], labels)[0], 8)
        return bytes(out)
    for a, b, width in zip(place[1:], place[2:], f["widths"]):
        extra = WIDTH if ticker and a == place[1] else ""
        data, more = mips.assemble(ENTRY.format(width) + extra, a, names | {"text_main": labels["text_main"]})
        put(a, data, b - a)
        if extra:
            if u32(exe, ticker[0] - f["base"] + 2048) != ticker[1]:
                raise SystemExit("order ticker: not as expected")
            put(ticker[0], struct.pack("<I", 0x0C000000 | (more["measure"] & 0x0FFFFFFF) >> 2), 4)
    return bytes(out)
