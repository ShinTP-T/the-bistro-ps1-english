"""English text in the wine catalogue, the cheese catalogue and the wine school. Their text functions are relatives of those in the restaurants
(textcode.py) with other arguments; the two catalogues also have pages in 512x480 with the console's own Japanese font, and lists sorted by kana.

Our code takes the place of the glyph function and the functions behind it, up to the one that clears a rectangle; all callers are led to it.
menu    x, y, text, colour: 12x12 letters as in the restaurants, 24 (school: 20) cells a line
page    video x, y, text, cells: the same letters 15 rows high, a line every 18 rows. Japanese text goes to the old function.
heading the name over a page: thicker letters with a shadow, in the middle
sort    A to Z by letters: accents and capitals do not count, a hyphen counts as a space
Pages are shown through two strips of 255 pixels each: column 255 of the video page is never seen, so no letter is drawn into it."""
import hashlib
import struct

import font
import game
import mips
import textcode

MENU_LOAD = """
  move s0, a2
  bgez a0, right
  sra t0, a0, 2
  addiu a0, a0, 3
  sra t0, a0, 2
right:
  addiu s1, t0, VIDEO
  addiu s2, a1, 0x100
  addiu s5, s1, WIDTH           # right edge
  sw s1, 0x40(sp)               # left edge
  addiu s7, s2, LOWER
  move s6, a3
  lui t0, hi(COLOUR)
  sh s6, lo(COLOUR)(t0)
"""
STEP = """
  li t0, 0x3BF                  # this cell would lie on two video pages: the list shows it one cell further on
  bne s1, t0, onepage
  nop
  addiu s1, s1, 3
onepage:
"""
PAGE = """
page:                           # a0 = video x, a1 = y, a2 = text, a3 = cells a line (old function only)
  lbu t0, 0(a2)
  nop
  beq t0, zero, pageback
  sltiu t1, t0, 0x99
  beq t1, zero, pagetext
  move v1, zero                 # plain letters
  j OLD_PAGE
  nop
pageback:
  jr ra
  nop
pagetext:
  addiu a1, a1, 0x100
  li v0, INDENT
draw:                           # v0 = first column, v1 = 0 or 1 for a heading
  addiu sp, sp, -0x178
  sw ra, 0x174(sp)
  sw fp, 0x170(sp)
  sw s7, 0x16C(sp)
  sw s6, 0x168(sp)
  sw s5, 0x164(sp)
  sw s4, 0x160(sp)
  sw s3, 0x15C(sp)
  sw s2, 0x158(sp)
  sw s1, 0x154(sp)
  sw s0, 0x150(sp)
  move s0, a2
  move s1, a0                   # left edge
  move s2, a1
  move s6, v0
  move s7, v1
  jal pageclear
  addiu a0, sp, 0x20
  jal pageclear
  addiu a0, sp, 0xA0
pageline:
  srl s4, s6, 4                 # number of the cell
  andi s3, s6, 15               # pen inside the cell
  li s5, 16                     # its width; cell 15 is one pixel narrower
  li t0, 15
  bne s4, t0, pagenext
  nop
  li s5, 15
pagenext:
  lbu t0, 0(s0)
  addiu s0, s0, 1
  beq t0, zero, pageend
  li t1, 0x52
  beq t0, t1, pagebreak
  li t1, 0x99
  bne t0, t1, pageone
  sltiu t1, t0, 0x9A
  lbu t0, 0(s0)
  addiu s0, s0, 1
  b pageletter
  addiu t0, t0, SECOND
pageone:
  beq t1, zero, pageletter
  addiu t0, t0, -0x9A
  b pagenext                    # two bytes: only the full-width space after a grape's name
  addiu s0, s0, 1
pagebreak:
  jal pageflush
  nop
  b pageline
  addiu s2, s2, 18
pageend:
  jal pageflush
  nop
  lw ra, 0x174(sp)
  lw fp, 0x170(sp)
  lw s7, 0x16C(sp)
  lw s6, 0x168(sp)
  lw s5, 0x164(sp)
  lw s4, 0x160(sp)
  lw s3, 0x15C(sp)
  lw s2, 0x158(sp)
  lw s1, 0x154(sp)
  lw s0, 0x150(sp)
  jr ra
  addiu sp, sp, 0x178
pageletter:                     # t0 = number of the letter
  lui t2, hi(FONT)
  addiu t2, t2, lo(FONT)
  addu t1, t2, t0
  lbu fp, 0(t1)                 # width
  sll t1, t0, 1
  addu t1, t1, t0
  sll t1, t1, 3
  addu t1, t1, t2
  addiu t9, t1, GLYPHS
  li t8, 0x222                  # letter rows 1, 4 and 7 are drawn twice: 12 rows become 15; the 16th is for the shadow
  addiu t4, sp, 0x20            # row in the cell buffers
  addiu t3, sp, 0x20 + 15 * 8
pagerow:
  lhu t0, 0(t9)
  move t1, s3
pagedot:
  beq t0, zero, pagerowdone
  andi t5, t0, 0x8000
  beq t5, zero, pagedotdone
  nop
  beq s7, zero, pageplain
  li a2, 1
  li a2, SHADOW
  addiu a0, t1, 2
  jal plot
  addiu a1, t4, 8
  li a2, LIGHT
  addiu a0, t1, 1
  jal plot
  move a1, t4
pageplain:
  move a0, t1
  jal plot
  move a1, t4
pagedotdone:
  sll t0, t0, 1
  andi t0, t0, 0xFFFF
  b pagedot
  addiu t1, t1, 1
pagerowdone:
  andi t5, t8, 1
  srl t8, t8, 1
  bne t5, zero, pagesame        # the same row once more
  addiu t4, t4, 8
  addiu t9, t9, 2
pagesame:
  bne t4, t3, pagerow
  nop
  addu s3, s3, fp
  addu s3, s3, s7               # a heading is one pixel thicker
  slt t0, s3, s5
  bne t0, zero, pagenext
  nop
  jal pageupload
  subu s3, s3, s5
  b pagenext
  nop

plot:                           # a0 = pixel from the left of the cell, a1 = row, a2 = colour
  slt t5, a0, s5
  bne t5, zero, plothere
  nop
  subu a0, a0, s5
  addiu a1, a1, 0x80
plothere:
  srl t5, a0, 1
  addu a1, a1, t5
  andi a0, a0, 1
  sll a0, a0, 2
  lbu t5, 0(a1)
  li t6, 15
  sllv t6, t6, a0
  li t7, SHADOW
  bne a2, t7, plotover
  and t7, t5, t6
  bne t7, zero, plotdone        # a shadow stays behind the letters
  nop
plotover:
  nor t6, t6, zero
  and t5, t5, t6
  sllv t6, a2, a0
  or t5, t5, t6
  sb t5, 0(a1)
plotdone:
  jr ra
  nop

pageflush:                      # the begun cell, and what a shadow has left in the next one
  sw ra, 0x14C(sp)
  jal pageupload
  nop
  jal pageupload
  nop
  lw ra, 0x14C(sp)
  nop
  jr ra
  nop
pageupload:                     # cell -> video memory, then the next cell becomes the current one
  sw ra, 0x148(sp)
  sll t0, s4, 2
  addu t0, t0, s1
  sh t0, 0x10(sp)
  sh s2, 0x12(sp)
  li t0, 4
  sh t0, 0x14(sp)
  li t0, 16
  sh t0, 0x16(sp)
  addiu a1, sp, 0x20
  jal LOADIMAGE
  addiu a0, sp, 0x10
  jal DRAWSYNC
  move a0, zero
  addiu s4, s4, 1
  li s5, 16
  li t0, 15
  bne s4, t0, pagewide
  addiu a0, sp, 0x20
  li s5, 15
pagewide:
  addiu t0, sp, 0xA0
pagemove:
  lw t1, 0x80(a0)
  addiu a0, a0, 4
  bne a0, t0, pagemove
  sw t1, -4(a0)
  lw ra, 0x148(sp)
pageclear:                      # a0 = cell buffer (falls through with the second one)
  addiu v0, a0, 0x80
pagewipe:
  sw zero, 0(a0)
  addiu a0, a0, 4
  bne a0, v0, pagewipe
  nop
  jr ra
  nop

heading:
  lui a2, hi(NAME)
  addiu a2, a2, lo(NAME)
  li t1, 0x81
headingspace:                   # the game has put full-width spaces before a short name
  lbu t0, 0(a2)
  nop
  bne t0, t1, headingtext
  sltiu t2, t0, 0x99
  b headingspace
  addiu a2, a2, 2
headingtext:
  beq t2, zero, headingwidth
  move t3, a2
  beq t0, zero, pageback
  nop
  j OLD_HEADING
  nop
headingwidth:
  move t4, zero
  lui t5, hi(FONT)
  addiu t5, t5, lo(FONT)
  li t6, 0x99
headingadd:
  lbu t0, 0(t3)
  addiu t3, t3, 1
  beq t0, zero, headingstart
  nop
  bne t0, t6, headingone
  addiu t0, t0, -0x9A
  lbu t0, 0(t3)
  addiu t3, t3, 1
  addiu t0, t0, SECOND
headingone:
  addu t0, t0, t5
  lbu t0, 0(t0)
  addiu t4, t4, 1
  b headingadd
  addu t4, t4, t0
headingstart:
  li v0, HEADING
  subu v0, v0, t4
  bgtz v0, headingfits
  srl v0, v0, 1
  move v0, zero
headingfits:
  li a0, VIDEO
  li a1, 0x100
  b draw
  li v1, 1
"""
SORT = """
  li t0, 1                      # insertion sort of the numbers in the table: equal names keep their order
sortnext:
  slt t1, t0, COUNTREG
  beq t1, zero, sortend
  sll t1, t0, 1
  lui t2, hi(TABLE)
  addiu t2, t2, lo(TABLE)
  addu t2, t2, t1               # t2 -> place of the entry that is moved down
  lhu t3, 0(t2)
  lui t4, hi(NAMES)
  addiu t4, t4, lo(NAMES)
{size3}
  addu t5, t5, t4               # t5 -> its name
  lui a3, hi(KEYS - 0x9A)
  addiu a3, a3, lo(KEYS - 0x9A)
sortdown:
  lui t1, hi(TABLE)
  addiu t1, t1, lo(TABLE)
  beq t2, t1, sortplace
  nop
  lhu t6, -2(t2)
  nop
{size6}
  addu t7, t7, t4               # t7 -> name before it
  move a0, t5
compare:
  lbu v0, 0(a0)
  lbu v1, 0(t7)
  addiu a0, a0, 1
  addiu t7, t7, 1
  sltiu a1, v0, 0x9A
  bne a1, zero, keyone
  addu a1, a3, v0
  lbu v0, 0(a1)
keyone:
  sltiu a1, v1, 0x9A
  bne a1, zero, keytwo
  addu a1, a3, v1
  lbu v1, 0(a1)
  nop
keytwo:
  bne v0, v1, differ
  sltu a1, v0, v1
  bne v0, zero, compare
  nop
differ:
  beq a1, zero, sortplace       # not smaller: its place is found
  nop
  sh t6, 0(t2)
  b sortdown
  addiu t2, t2, -2
sortplace:
  sh t3, 0(t2)
  b sortnext
  addiu t0, t0, 1
"""


def keys():
    """Order of the one-byte letters. Codes of the second set (0x99 n) are compared as they are: their first byte sorts after all letters."""
    base = {**{k: v[0] for k, v in font.ACCENT.items()}, **{k: v[0] for k, v in font.CAPITAL.items()}, "ç": "c", "î": "i", "ï": "i"}
    back = {v: k for k, v in font.CODE.items()}
    out = bytearray()
    for c in range(font.FIRST, font.FIRST + font.COUNT):
        s = base.get(back[c], back[c]).lower()
        out.append(1 if s in " -" else ord(s) if s.isascii() and s.isalnum() else 2)
    return bytes(out)


def size(entry, src, dst):
    """number * size of an entry, with shifts"""
    if entry == 0x40:
        return f"  sll {dst}, {src}, 6"
    assert entry == 0x42
    return f"  sll {dst}, {src}, 5\n  addu {dst}, {dst}, {src}\n  sll {dst}, {dst}, 1"


def patch(name, exe):
    """Program with English text, or None if it is not one of the three."""
    f = game.CATALOGUE.get(name)
    if f is None:
        return None
    if hashlib.sha1(exe).hexdigest()[:12] != f["sha"]:
        raise SystemExit(f"{name}: another program than the known one")
    base, out = textcode.u32(exe, 24), bytearray(exe)
    words = struct.unpack(f"<{(len(exe) - 2048) // 4}I", exe[2048:])
    start, end = f["room"]

    def put(addr, data, room):
        if len(data) > room:
            raise SystemExit(f"{name}: our code at {addr:08X} is too long")
        p = addr - base + 2048
        out[p:p + room] = data.ljust(room, b"\0")
    names = {k: v for k, v in f.items() if k.isupper()}
    names |= {"FONT": f["BMP"] + font.OFFSET, "INDENT": font.INDENT, "GLYPHS": font.GLYPHS, "SECOND": font.COUNT - 0x60, "EDGE": 0x7FFF if f["step"] else 255}
    code = textcode.source(MENU_LOAD, STEP if f["step"] else "") + (PAGE if "page" in f else "")
    data, labels = mips.assemble(code, start, names)
    put(start, data, end - start)
    lead = {f["menu"]: labels["text_main"]}
    if "page" in f:
        lead |= {f["page"]: labels["page"], f["heading"]: labels["heading"]}
    if "price" in f:
        lead[f["price"]] = labels["page"]
    seen = set()
    for k, w in enumerate(words):
        at, to = base + 4 * k, (w & 0x3FFFFFF) << 2 | 0x80000000
        if w >> 26 == 3 and to in lead and not start <= at < end:
            put(at, struct.pack("<I", 0x0C000000 | (lead[to] & 0x0FFFFFFF) >> 2), 4)
            seen.add(to)
        elif w >> 26 in (2, 3) and start <= to < end and not start <= at < end and at not in f["dead"] or start <= w < end:
            raise SystemExit(f"{name}: {at:08X} leads into the old text functions")
    if seen != set(lead):
        raise SystemExit(f"{name}: a text function without callers")
    if "sort" in f:
        a, b = f["sort"]
        body = SORT.format(size3=size(f["ENTRY"], "t3", "t5"), size6=size(f["ENTRY"], "t6", "t7")).replace("COUNTREG", f["count"])
        length = len(mips.assemble(body + "sortend:\n  nop\n", a, names | {"KEYS": a})[0]) + 4
        names["KEYS"] = a + length
        data, _ = mips.assemble(body + f"sortend:\n  j {b}\n  nop\n", a, names)
        put(a, data + keys(), b - a)
    return bytes(out)
