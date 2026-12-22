# Creating the English disc image

[Guide home](README.md) · **Creating the image** · [Playing](playing.md) · [Troubleshooting](troubleshooting.md) ·
[Player's Manual](../../manual/bistro_manual.md)

---

## Requirements

| | |
|---|---|
| **Game** | *The Bistro: Ryouri & Wine no Shokunintachi* for PlayStation, Japanese edition, SLPS-02294, as a disc image of the player's own disc |
| **Form** | A CUE file with its BIN files, or one BIN or IMG file with all tracks. The image must contain all three tracks (one data track, two music tracks), 179,372,928 bytes together. |
| **Windows program** | Windows 11: tested. Windows 10 is expected to work but has not been tested. |
| **Python program** | Written for Python 3.8 or later. Tested only with Python 3.12 on Windows 11; other systems have not been tested. |
| **Disk space** | 180 MB |

Compressed images (CHD, PBP, ECM) and ISO files cannot be read. They must first be converted to BIN and CUE.

## Windows program

1. Download `TheBistro-PS1-English-1.0.0.exe` from [the latest release](../../../../releases/latest) and start it. The program is not
   digitally signed. If Windows shows the message "Windows protected your PC", choose **More info** > **Run anyway**.
2. Choose **Browse...** and select the CUE file of the copy.
3. The program proposes a new folder for the English image. Another folder can be selected.
4. Choose **Create image**. The copy is verified, and the English image is written within a few seconds.

   ![The patch program after the image has been created](../media/patcher.png)

The program does not use the network, installs nothing and requires no administrator rights.

## Python program

For systems other than Windows, `apply.py` and `TheBistro-PS1-English-1.0.0.patch` are downloaded from
[the latest release](../../../../releases/latest) into one folder. A terminal is opened in that folder and the following command is
entered. On some systems the command is `python3` instead of `python`.

```
python apply.py TheBistro-PS1-English-1.0.0.patch "<copy of the game>.cue" "<new folder>"
```

Both programs create the identical image.

## Verifying the copy

The patch programs accept only an exact copy of the disc and refuse any other file. The checksums (SHA-1) are:

| Track | Size in bytes | SHA-1 |
|---|---|---|
| 1 (data) | 105,306,096 | `36f417029abfa72d27fb812c2f974f2ce7ebfb11` |
| 2 (music) | 23,181,312 | `fdde93a93c1042e861656794bb22c60e58da1430` |
| 3 (music) | 50,885,520 | `d5610aa26d456e0a0aec55bb861ffbba6e503028` |

## Updating

A newer version is applied to the original Japanese copy, not to an English image. Saved games on Memory Cards remain usable as long as
the release notes do not state otherwise.
