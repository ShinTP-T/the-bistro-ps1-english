# Cheat codes

The codes on this page are for *The Bistro: Masters of Food & Wine* and change values in the memory of the running game. They were found by this project in the program of the game and can be used with the Japanese original and with the English edition alike.

> Every code was tested in the original and in the English edition with PCSX-Redux (with OpenBIOS). The codes were **not** tested on a console, with a cheat device, in other emulators, or over a longer time of play.

## Before use

- The game should be saved first, and a copy of the memory card file should be kept in another folder. A saved game that contains changed values cannot be repaired.
- Only the codes that are needed should be switched on, one after another. After use they should be switched off, and the game should be saved under a new entry.
- A code works only with the edition whose serial number stands above it. The serial number is printed on the disc.
- Codes marked "once" are switched on for a moment and then switched off again.

## Codes

| Code | Effect | Use |
|---|---|---|
| Funds of 90 million yen | The funds of the restaurant stay at 90,000,000 yen. | permanently |
| Sales of the day 3 million yen | The sales of the current day stay at 3,000,000 yen. | permanently |
| No dirt | The restaurant stays clean without cleaning. | permanently |
| The clock stands still | The time of day does not advance to the next hour while the code is active; no further guests arrive during this time. | permanently |
| All places completed | The restaurant places carry the mark "CLEAR!" in the choice of a place (seen for three places of the Western-style restaurant). To be used at the title screen, before a new game. The effect on the rest of the game is not known. | once |

The addresses of the following codes had been published before and were confirmed by this project:

- Funds of 90 million yen: GLADIATOR (PSX Data Center), for the Western-style restaurant

## SLPS-02294 (Western-style restaurant)

**Funds of 90 million yen**

```text
D0010448 0004
800C8558 4A80
D0010448 0004
800C855A 055D
```

**Sales of the day 3 million yen**

```text
D0010448 0004
800C8534 C6C0
D0010448 0004
800C8536 002D
```

**No dirt**

```text
D0010448 0004
300C85E8 0000
```

**The clock stands still**

```text
D0010448 0004
300C8451 0000
```

## SLPS-02294 (Italian restaurant)

**Funds of 90 million yen**

```text
D0010448 0009
800D1078 4A80
D0010448 0009
800D107A 055D
```

**Sales of the day 3 million yen**

```text
D0010448 0009
800D1054 C6C0
D0010448 0009
800D1056 002D
```

**No dirt**

```text
D0010448 0009
300D1108 0000
```

**The clock stands still**

```text
D0010448 0009
300D0F71 0000
```

## SLPS-02294 (French restaurant)

**Funds of 90 million yen**

```text
D0010448 0008
800D56D0 4A80
D0010448 0008
800D56D2 055D
```

**Sales of the day 3 million yen**

```text
D0010448 0008
800D56AC C6C0
D0010448 0008
800D56AE 002D
```

**No dirt**

```text
D0010448 0008
300D5760 0000
```

**The clock stands still**

```text
D0010448 0008
300D55C9 0000
```

## SLPS-02294 (all programs)

**All places completed**

```text
80010456 7FFF
```

## Files for emulators

The folder [cheats](cheats) contains the same codes as ready-made files. They are also in the file `-cheats.zip` of [the latest release](../../../releases/latest).

| Folder | Program |
|---|---|
| `gameshark` | GameShark, Action Replay, Pro Action Replay |
| `duckstation` | DuckStation |
| `pcsxr` | Pcsxr and stand-alone PCSX-ReARMed |
| `retroarch` | RetroArch |
| `epsxe` | ePSXe |
| `mednafen` | Mednafen |
| `pcsx-redux` | PCSX-Redux |

The files follow the published formats of these programs; the form for ePSXe is known only from guides by players. Only the programs that are named at the top of this page were used for the tests.
