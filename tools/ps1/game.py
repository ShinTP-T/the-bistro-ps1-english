"""Everything that is specific to this game, in one place."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TITLE = "The Bistro: Masters of Food & Wine"
EARLIER = {"5041e884b4b0fe404b3d87131fb132b5e9224e56": "1.0.0",       # SHA-1 of track 1 of the published versions
           "4c06286ffac12a1658e7d0590c8e38f86df25147": "1.1.0"}
CUT_TAIL = {"DATA/INTERI2.BIN": 2}                                # the game drops so many bytes before the last line end of these texts (table descriptions)
OWNER = "Syscom Entertainment"
MANUALS = "manual/bistro_manual.md",                             # published under this name since 1.0.0
REPO = "the-bistro-ps1-english"
VERSION = "1.1.1"
SERIAL = "SLPS-02294"
SHORT = "TheBistro-PS1-English"                                # release files
OUT = "The Bistro - Masters of Food & Wine (English)"      # name of the finished image
DISC = ROOT / "private-extracted" / "disc"
STEM = "Bistro, The - Ryouri & Wine no Shokunintachi (Japan)"
CUE = DISC / f"{STEM}.cue"
TRACK1 = DISC / f"{STEM} (Track 1).bin"
TRACKS = {                                  # file name -> (size, sha1); the known good dump
    f"{STEM} (Track 1).bin": (105306096, "36f417029abfa72d27fb812c2f974f2ce7ebfb11"),
    f"{STEM} (Track 2).bin": (23181312, "fdde93a93c1042e861656794bb22c60e58da1430"),
    f"{STEM} (Track 3).bin": (50885520, "d5610aa26d456e0a0aec55bb861ffbba6e503028"),
}
FILES = ROOT / "private-extracted" / "files"
SEPARATORS = "\uff20\uff32\u3000|"                          # signs of the game between texts, no letters (letters.py)
CODEC, ARCHIVES = "lz", (".BIN",)                           # packing of the pieces, see formats.py
MOVABLE = (".BIN",)                                         # files that disc.grow may move: the game finds them by name

# Changes of single instructions: program -> (address, original word, new word)
PATCHES = {
    # wine school: "exam" + number instead of number + "exam" (three words for the question, two for "Retry Exam"); digits one byte each, so the
    # perfect scores begin with the 0 of 10
    "WINE_S": [(0x80036884, 0x24A552F4, 0x24A525A4), (0x8003689C, 0x0C00F19B, 0x00000000),
               (0x80035ED0, 0x24A552F4, 0x24A52DBC), (0x80035EE8, 0x24A52DBC, 0x24A552F4),
               (0x80052D9C, 0x50824F82, 0x00B100B0), (0x80052DA0, 0x52825182, 0x00B300B2), (0x80052DA4, 0x54825382, 0x00B500B4), (0x80052DA8, 0x56825582, 0x00B700B6), (0x80052DAC, 0x58825782, 0x00B900B8)],
    # dish page and wine page: description lines start 3 pixels lower, 15 instead of 16 apart (first six);
    # staff card: name 112 pixels wide instead of 72 (next two); manager's dialogue box: text and the red arrow 3 pixels lower, so that the text does not touch the top of the frame
    "BISTRO": [(0x80059C64, 0x2463008E, 0x2463008C), (0x8005A5BC, 0x2463008E, 0x2463008C), (0x8005AB14, 0x2463008E, 0x2463008C), (0x8005B4A4, 0x2463008E, 0x2463008C),        # rankings: names 2 pixels lower, clear of the frame
               (0x8006A938, 0x24070034, 0x24070037), (0x8006A994, 0x24070044, 0x24070046), (0x8006A9F4, 0x24070054, 0x24070055),
               (0x8006BC34, 0x24070034, 0x24070037), (0x8006BC90, 0x24070044, 0x24070046), (0x8006BCF0, 0x24070054, 0x24070055),
               (0x800534A4, 0x24030048, 0x24030070), (0x80054FC0, 0x24030048, 0x24030070),
               (0x80044884, 0x00F33821, 0x24E70012), (0x80044890, 0x24030048, 0x24030060),        # hiring card: name 14 pixels higher, above the age, 96 pixels wide
               (0x80043A9C, 0x26130004, 0x26130007), (0x80043C28, 0x24E7002E, 0x24E70031),
               # monthly report: number of the month behind the word "Month" (x 116 instead of 24)
               (0x80051D78, 0xAFBE001C, 0xAFA2001C), (0x80051DA8, 0x3C06800D, 0x24010074), (0x80051DAC, 0x80C684AD, 0x8226DB7D), (0x80051DC0, 0xAFBE001C, 0xAFA1001C),
               # prize of the gourmet magazine: 1 (million yen) instead of 100 (ten thousands)
               (0x8005B864, 0x24060064, 0x24060001),
               # panel of the day: the word "Year" before its number; a slash (u 232, v 232) for "month"; nothing for "day"
               # names in the two staff lists of the cleaning duty: 92 pixels wide instead of 84, 4 pixels to the left
               (0x800566FC, 0x24030054, 0x2403005C), (0x8005673C, 0x24C60014, 0x24C60010), (0x80056828, 0x24030054, 0x2403005C), (0x80056868, 0x24C60098, 0x24C60094), (0x8005790C, 0x24030054, 0x2403005C), (0x8005794C, 0x24C60098, 0x24C60094),
               # list of the cooks ("Add to Menu"): names 90 pixels wide, 8 pixels to the left
               (0x8006CB88, 0x24030054, 0x2403005A), (0x8006CBC8, 0x00C33021, 0x24C60004),
               (0x8007BCC0, 0x240600CA, 0x240600CD), (0x8007BC14, 0x2406009E, 0x24060076), (0x8007BCC8, 0x24080098, 0x240800E8), (0x8007BCD4, 0xAFB40014, 0xAFA80014), (0x8007BCD8, 0xAFB00018, 0xAFB50018),
               (0x8007BD6C, 0x24030088, 0x240300C8), (0x8007BD78, 0xAFB40014, 0xAFA30014), (0x8007BD7C, 0xAFB00018, 0xAFB50018)],
    "ITALY": [(0x8005A414, 0x2463008E, 0x2463008C), (0x8005AD6C, 0x2463008E, 0x2463008C), (0x8005B2C4, 0x2463008E, 0x2463008C), (0x8005BC54, 0x2463008E, 0x2463008C),        # rankings: names 2 pixels lower, clear of the frame
               (0x8006B6EC, 0x24070034, 0x24070037), (0x8006B748, 0x24070044, 0x24070046), (0x8006B7A8, 0x24070054, 0x24070055),
               (0x8006CB00, 0x24070034, 0x24070037), (0x8006CB5C, 0x24070044, 0x24070046), (0x8006CBBC, 0x24070054, 0x24070055),
               (0x80053984, 0x24030048, 0x24030070), (0x800554B4, 0x24030048, 0x24030070),
               (0x80044300, 0x00F33821, 0x24E70012), (0x80044308, 0x24030048, 0x24030060),        # hiring card: name 14 pixels higher, above the age, 96 pixels wide
               (0x800433C0, 0x26130004, 0x26130007), (0x8004354C, 0x24E7002E, 0x24E70031),
               # monthly report: number of the month behind the word "Month" (x 116 instead of 24)
               (0x80052170, 0xAFBE001C, 0xAFA2001C), (0x800521A0, 0x3C06800D, 0x24010074), (0x800521A4, 0x80C60FCD, 0x8226DB7D), (0x800521B8, 0xAFBE001C, 0xAFA1001C),
               # prize of the gourmet magazine: 1 (million yen) instead of 100 (ten thousands)
               (0x8005C014, 0x24060064, 0x24060001),
               # panel of the day: the word "Year" before its number; a slash (u 232, v 232) for "month"; nothing for "day"
               # names in the two staff lists of the cleaning duty: 92 pixels wide instead of 84, 4 pixels to the left
               (0x80056EAC, 0x24030054, 0x2403005C), (0x80056EEC, 0x24C60014, 0x24C60010), (0x80056FD8, 0x24030054, 0x2403005C), (0x80057018, 0x24C60098, 0x24C60094), (0x800580BC, 0x24030054, 0x2403005C), (0x800580FC, 0x24C60098, 0x24C60094),
               # list of the cooks ("Add to Menu"): names 90 pixels wide, 8 pixels to the left
               (0x8006DB3C, 0x24030054, 0x2403005A), (0x8006DB7C, 0x00C33021, 0x24C60004),
               (0x8007CEF8, 0x240600CA, 0x240600CD), (0x8007CE4C, 0x2406009E, 0x24060076), (0x8007CF00, 0x24080098, 0x240800E8), (0x8007CF0C, 0xAFB40014, 0xAFA80014), (0x8007CF10, 0xAFB00018, 0xAFB50018),
               (0x8007CFA4, 0x24030088, 0x240300C8), (0x8007CFB0, 0xAFB40014, 0xAFA30014), (0x8007CFB4, 0xAFB00018, 0xAFB50018)],
    "FRANCH": [(0x8005CFE8, 0x2463008E, 0x2463008C), (0x8005D984, 0x2463008E, 0x2463008C), (0x8005DF20, 0x2463008E, 0x2463008C), (0x8005E8F4, 0x2463008E, 0x2463008C),        # rankings: names 2 pixels lower, clear of the frame
               (0x8006E688, 0x24070034, 0x24070037), (0x8006E6E4, 0x24070044, 0x24070046), (0x8006E744, 0x24070054, 0x24070055),
               (0x8006FC04, 0x24070034, 0x24070037), (0x8006FC60, 0x24070044, 0x24070046), (0x8006FCC0, 0x24070054, 0x24070055),
               (0x80056440, 0x24030048, 0x24030070), (0x80058064, 0x24030048, 0x24030070),
               (0x800470A8, 0x00F33821, 0x24E70012), (0x800470B0, 0x24030048, 0x24030060),        # hiring card: name 14 pixels higher, above the age, 96 pixels wide
               (0x80046168, 0x26130004, 0x26130007), (0x800462F4, 0x24E7002E, 0x24E70031),
               # monthly report: number of the month behind the word "Month" (x 116 instead of 24)
               (0x80055194, 0xAFBE001C, 0xAFA2001C), (0x800551C4, 0x3C06800D, 0x24010074), (0x800551C8, 0x80C65625, 0x8226DB7D), (0x800551DC, 0xAFBE001C, 0xAFA1001C),
               # prize of the gourmet magazine: 1 (million yen) instead of 100 (ten thousands)
               (0x8005ECF8, 0x24060064, 0x24060001),
               # panel of the day: the word "Year" before its number; a slash (u 232, v 232) for "month"; nothing for "day"
               # names in the two staff lists of the cleaning duty: 92 pixels wide instead of 84, 4 pixels to the left
               (0x80059D18, 0x24030054, 0x2403005C), (0x80059D58, 0x24C60014, 0x24C60010), (0x80059E44, 0x24030054, 0x2403005C), (0x80059E84, 0x24C60098, 0x24C60094), (0x8005AFC4, 0x24030054, 0x2403005C), (0x8005B004, 0x24C60098, 0x24C60094),
               # list of the cooks ("Add to Menu"): names 90 pixels wide, 8 pixels to the left
               (0x80070C50, 0x24030054, 0x2403005A), (0x80070C90, 0x00C33021, 0x24C60004),
               (0x8007F090, 0x240600CA, 0x240600CD), (0x8007EFE4, 0x2406009E, 0x24060076), (0x8007F098, 0x24080098, 0x240800E8), (0x8007F0A4, 0xAFB40014, 0xAFA80014), (0x8007F0A8, 0xAFB00018, 0xAFB50018),
               (0x8007F13C, 0x24030088, 0x240300C8), (0x8007F148, 0xAFB40014, 0xAFA30014), (0x8007F14C, 0xAFB00018, 0xAFB50018)],
    # description of a place: 6 pixels higher, so that the L1 mark does not cover line 4. Name entry: the letters are page 1 and the page at the
    # start (3), the cursor stands on "letters" and moves only between letters, space and end; no kana and kanji pages
    "SEL_MODE": [(0x80035780, 0x24E70090, 0x24E7008A),
                 (0x8003B9EC, 0x24020067, 0x24020097), (0x8003BA0C, 0x24424FE4, 0x2442517C), (0x8003BA18, 0x3C028005, 0x24010003),
                 (0x8003BA1C, 0x244250B0, 0xA7810040), (0x8003BA24, 0x3C028005, 0xA78102BE), (0x8003BA28, 0x2442517C, 0x00000000),
                 (0x8003C248, 0x24020067, 0x24020097), (0x8003C26C, 0x24020067, 0x24020097), (0x8003BD64, 0x2647005F, 0x2647008F)],
    # bottle page: right halves of name, class and appellation one pixel to the left (no gap inside a letter); the price strip 8 pixels to the
    # left and 12 wider, room for "yen", which stands 2 pixels higher
    "WINE_C": [(0x8005828C, 0x01400028, 0x013F0028), (0x800582C8, 0x0120003A, 0x011F003A), (0x80058304, 0x0120002B, 0x011F002B),
               (0x80058450, 0x00390154, 0x0039014C), (0x80058458, 0x00100090, 0x0010009C), (0x8003D62C, 0x24050015, 0x24050013)],
    "CHEZ_C": [(0x80056560, 0x010D0010, 0x010C0010)],        # list: right half one pixel to the left
}
# Wine and cheese catalogue, wine school (catalogue.py). room = glyph function and the text functions behind it; dead = calls in a function that
# nothing calls (letter by letter); menu, page, heading, price = functions that we replace; sort = the sort by kana, count = its register.
CATALOGUE = {
    "WINE_C": {"sha": "691e92b50a9d", "room": (0x8003811C, 0x80038B4C), "dead": (0x80038F04,), "step": True,
               "menu": 0x800385D8, "page": 0x80039C8C, "heading": 0x8003D93C, "price": 0x8003889C, "sort": (0x80039360, 0x80039560), "count": "s2",
               "VIDEO": 0x380, "WIDTH": 0x49, "PITCH": 16, "LOWER": 0x30, "COLOUR": 0x8005B2D6, "CELLS": 0x8005B2E0, "BMP": 0x8005B7B0,
               "LOADIMAGE": 0x80040D4C, "DRAWSYNC": 0x80040AA0, "OLD_PAGE": 0x80039C8C, "OLD_HEADING": 0x8003D93C, "NAME": 0x8008E8E8,
               "LIGHT": 5, "SHADOW": 1, "HEADING": 384, "TABLE": 0x800883D0, "NAMES": 0x800889D2, "ENTRY": 0x42},
    "CHEZ_C": {"sha": "fd5a886ce917", "room": (0x800380D4, 0x80038B08), "dead": (0x80038D9C,), "step": False,
               "menu": 0x80038590, "page": 0x800397E4, "heading": 0x8003C808, "sort": (0x80039194, 0x8003936C), "count": "s4",
               "VIDEO": 0x380, "WIDTH": 0x48, "PITCH": 16, "LOWER": 0x30, "COLOUR": 0x800596A6, "CELLS": 0x800596B0, "BMP": 0x80059B80,
               "LOADIMAGE": 0x8003FB1C, "DRAWSYNC": 0x8003F870, "OLD_PAGE": 0x800397E4, "OLD_HEADING": 0x8003C808, "NAME": 0x8008E328,
               "LIGHT": 1, "SHADOW": 3, "HEADING": 400, "TABLE": 0x8008BCA8, "NAMES": 0x800871A8, "ENTRY": 0x40},
    "WINE_S": {"sha": "a8f9ab6c352e", "room": (0x8003A268, 0x8003A9D4), "dead": (0x8003AC68,), "step": False, "menu": 0x8003A724,
               "VIDEO": 0x3C0, "WIDTH": 0x3C, "PITCH": 14, "LOWER": 0x2A, "COLOUR": 0x80055372, "CELLS": 0x80061EA0, "BMP": 0x80062370,
               "LOADIMAGE": 0x8003E174, "DRAWSYNC": 0x8003DEC8},
}
# Order ticker: the call that measures its text (address, original word)
TICKER = {"BISTRO": (0x8007D70C, 0x0C028629), "ITALY": (0x8007E944, 0x0C02A490), "FRANCH": (0x80080ADC, 0x0C02AC76)}
# Menus whose notes are drawn beside the bottle (192 pixels); True = 8 lines for a wine and no colour codes
WINE_NOTES = {"B_MENU/B_WINE.BIN": False, "I_MENU/I_WINE.BIN": True, "F_MENU/WINE_TXT.BIN": True}
# Ready-made restaurants: 110 dishes of 273 bytes a piece (name 49, four lines of 55, number); the same texts as in the menus
DEFAULTS = ("DATA/DEF.BIN", range(22, 33), 110, 273)
# Files that may take more sectors than on the original disc -> most bytes that the game loads to the same address (0x8018B000) elsewhere
GROW = {"DATA/MAIN.BIN": 281148}
# Rival restaurants: one piece a district (40 names with a list of offsets, name of the magazine); lists of names for the end of the month
DISTRICTS = ("DATA/DEF.BIN", range(52, 67))
NAME_LISTS = "DATA/GETUMATU.BIN"
# Tables of program strings with fixed fields: first, last, bytes of a field
SLOTS = {
    "BISTRO": [(0x800BA934, 0x800BA970, 15), (0x800BBF44, 0x800BC764, 20), (0x800BD12C, 0x800BD16C, 16), (0x800BD894, 0x800BD8F4, 32),
               (0x800C0868, 0x800C0D22, 110)],
    "ITALY": [(0x800C22D0, 0x800C230C, 15), (0x800C3924, 0x800C4144, 20), (0x800C4B0C, 0x800C4B4C, 16), (0x800C538C, 0x800C53EC, 32),
              (0x800C9260, 0x800C971A, 110)],
    "FRANCH": [(0x800C4268, 0x800C42A4, 15), (0x800C58C4, 0x800C60E4, 20), (0x800C6AAC, 0x800C6AEC, 16), (0x800C77A4, 0x800C7804, 32),
               (0x800CD868, 0x800CDD22, 110)],
    "ENDING": [(0x80050934, 0x80050970, 15), (0x80050980, 0x800509BC, 15), (0x800509CC, 0x80050A08, 15), (0x80050B54, 0x800529D4, 128)],
    "SEL_MODE": [(0x800537DC, 0x80053A0C, 40)],
    "WINE_C": [(0x80056D90, 0x80057D08, 120)], "CHEZ_C": [(0x80055BE0, 0x800563D8, 120)], "WINE_S": [(0x800522D4, 0x80052D24, 120)],
}
# Titles for the console's memory card screen (sha of the original): only two-byte characters may stand there
CARD = {"c106e88f3908", "f02b11377c5e", "22a97c63cd3c"}


def limits(path, k):
    """Known limits of a text piece: bytes, bytes of a page or part, pixels of a line, lines of a page. None = no limit is known yet.
    Read from the programs BISTRO and SEL_MODE."""
    if path.startswith("FACE") and k == 3:
        return {"bytes": 179, "pixels": 240, "lines": 4}
    if path.startswith("FACE") and k > 3:
        return {"bytes": 1023, "page": 255, "pixels": 288, "lines": 3}
    if path == "DATA/MAIN.BIN" and 0 < k < 52:
        return {"bytes": 5119}
    if path == "DATA/MAIN.BIN" and 52 <= k < 212:
        return {"bytes": 89, "pixels": 284, "lines": 2}
    if path == "DATA/MAIN.BIN" and k >= 212:
        return {"bytes": 511, "page": 127, "pixels": 156 if k < 308 else 284, "lines": 2 if k < 308 else 3}     # guests' balloon; staff
    return None
