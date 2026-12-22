<p align="center">
  <img src="docs/media/banner.png" alt="The Bistro: Masters of Food &amp; Wine - English Edition" width="100%">
</p>

# The Bistro: Masters of Food & Wine

<p align="center">
  <a href="../../releases/latest"><b>Download the English Edition 1.1.1</b></a> &nbsp;&middot;&nbsp;
  PlayStation (emulators; not yet tested on a console) &nbsp;&middot;&nbsp;
  English &nbsp;&middot;&nbsp;
  <a href="LICENSE.md">Licence: MIT and CC BY 4.0</a>
</p>

<p align="center">
  <a href="#about">About</a> &nbsp;&middot;&nbsp;
  <a href="#installation">Installation</a> &nbsp;&middot;&nbsp;
  <a href="#screenshots">Screenshots</a> &nbsp;&middot;&nbsp;
  <a href="#features">Features</a> &nbsp;&middot;&nbsp;
  <a href="manual/bistro_manual.md">Player's Manual</a> &nbsp;&middot;&nbsp;
  <a href="#technical-overview">Technical overview</a> &nbsp;&middot;&nbsp;
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <b>First time playing?</b> The <a href="manual/bistro_manual.md#1-quick-start">quick start</a> in the manual describes the first
  restaurant step by step.
</p>

<br>

## About

***The Bistro: Masters of Food & Wine*** (*The Bistro: Ryouri & Wine no Shokunintachi*, Syscom Entertainment, 2000) is a restaurant
simulation for the PlayStation. The player takes over a restaurant in one of fifteen districts of Tokyo, in the Western, Italian or
French style, employs chefs, servers and sommeliers, composes the menu and the wine list, and works towards three stars. A wine
school with examinations and two illustrated catalogs of wines and cheeses complete the game.

No earlier English translation is known. This project translates the Japanese edition in full. The English disc image is created
from a copy of the game that the player owns.

> [!IMPORTANT]
> A disc image of the player's own copy of the Japanese edition (SLPS-02294) is required. The download does not contain the game. This is an unofficial fan project, not affiliated with or endorsed by Syscom Entertainment or Sony Interactive
> Entertainment.

> [!NOTE]
> The English Edition is designed for real hardware but has not yet been tested on a console.

## Installation

| Step | Procedure |
|---|---|
| **1. Download** | Download `TheBistro-PS1-English-1.1.1.exe` from [the latest release](../../releases/latest). |
| **2. Start the program** | The program is not digitally signed. If Windows shows the message "Windows protected your PC", choose **More info** > **Run anyway**. |
| **3. Select the copy of the game** | Choose **Browse...** and select the copy, or drop the file on the window. The copy is verified and never changed. |
| **4. Create the image** | Select a format (BIN and CUE, CHD, one BIN and CUE, or IMG and CCD) and choose **Create image**. The English disc image is written to a new folder within a few seconds. |
| **5. Play** | Open the new image in an emulator. |

For systems other than Windows, the release contains a Python program that creates the identical image. The release also contains the
patch in the common formats **xdelta**, **PPF** and **BPS** for use with other patch programs; these files also hold parts of changed
game files. Supported copies, checksums and
all methods are described in [Creating the English disc image](docs/guide/installing.md).

## System requirements

| | |
|---|---|
| **Game** | *The Bistro: Ryouri & Wine no Shokunintachi*, PlayStation, Japanese edition (SLPS-02294), as a disc image (BIN and CUE, IMG, CCD, MDS, NRG or CHD; also inside a ZIP, 7Z or RAR archive) |
| **Patch program** | Windows 11: tested. Windows 10 is expected to work but has not been tested. The Python program is written for Python 3.8 or later and was tested only with Python 3.12 on Windows 11. |
| **Emulators** | PCSX-Redux: tested. DuckStation: tested with version 1.0.0. Others have not been tested. |
| **Disk space** | 190 MB. For a copy inside an archive, about 200 MB more on the drive with the temporary folder while it is read |

## Screenshots

<p align="center">
  <img src="docs/media/restaurant_western.png" alt="Diners at wooden tables behind a half-timbered front, with people passing in the street and an order for table 7 in the bottom line" width="100%">
  <br><sub>The Western restaurant in Asakusa during opening hours.</sub>
</p>

<table>
<tr>
<td width="50%" align="center"><img src="docs/media/restaurant_italian.png" alt="A bright dining room with white tablecloths, seen from the street, with an order for table 9 in the bottom line" width="100%"><br><sub>The Italian restaurant in Kichijoji</sub></td>
<td width="50%" align="center"><img src="docs/media/restaurant_french.png" alt="A dining room with a dark floor and round white tables, with a waiter at the entrance and an order for table 6 in the bottom line" width="100%"><br><sub>The French restaurant in Aoyama</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/media/greeting.png" alt="The manager in a dark suit asks &quot;May I take care of it?&quot; with the answers Yes and No" width="100%"><br><sub>The manager offers to arrange everything</sub></td>
<td width="50%" align="center"><img src="docs/media/place.png" alt="An empty restaurant in Asakusa with a text about its location and its clientele" width="100%"><br><sub>Selection of a property</sub></td>
</tr>
</table>

**Management of the restaurant**

<table>
<tr>
<td width="50%" align="center"><img src="docs/media/menu.png" alt="The page &quot;Meat&quot; with two dishes and their stock, cost, price and sales of the day before" width="100%"><br><sub>The menu of the restaurant</sub></td>
<td width="50%" align="center"><img src="docs/media/dish.png" alt="The page of an oven-roasted leg of lamb with a picture, a short text, cost, price, stock and the cook in charge" width="100%"><br><sub>The description of a dish</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/media/tables.png" alt="A floor plan with tables in two colors, one for each waitress, and the menu for table staff" width="100%"><br><sub>Arranging the tables</sub></td>
<td width="50%" align="center"><img src="docs/media/hire.png" alt="An applicant with portrait, age, experience, wage and a short introduction" width="100%"><br><sub>Hiring staff</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/media/wine_choice.png" alt="A sommelier beside the dining room and a list of three wines for a squab dish" width="100%"><br><sub>Recommending a wine for a dish</sub></td>
<td width="50%" align="center"><img src="docs/media/panel.png" alt="A bar above the restaurant with the date, the time, the number of guests, sales, funds and the game speed" width="100%"><br><sub>The panel of the day</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/media/evening.png" alt="A list with Records, Menu, Settings, Staff, Cleaning, Options and Next Day in front of the popular dishes of the day" width="100%"><br><sub>The evening menu</sub></td>
<td width="50%" align="center"><img src="docs/media/ranking.png" alt="A page of a local magazine with the five best restaurants, the own rank of 35 and a comment of the manager" width="100%"><br><sub>The ranking of the local magazine</sub></td>
</tr>
</table>

**Wine school and catalogs**

<table>
<tr>
<td width="50%" align="center"><img src="docs/media/school.png" alt="A classroom with a list of lectures, from 18th-century France to the rules of origin" width="100%"><br><sub>A lecture at the wine school</sub></td>
<td width="50%" align="center"><img src="docs/media/exam.png" alt="The teacher announces a score of 10 out of 10" width="100%"><br><sub>The result of an examination</sub></td>
</tr>
<tr>
<td width="50%" align="center"><img src="docs/media/wine_page.png" alt="A page with a bottle of Aloxe-Corton, its price, its grape and a description" width="100%"><br><sub>An entry in the wine catalog</sub></td>
<td width="50%" align="center"><img src="docs/media/cheese_page.png" alt="A page with a piece of Abondance on a plate, its type of milk and a description" width="100%"><br><sub>An entry in the cheese catalog</sub></td>
</tr>
</table>

**Events**

<table>
<tr>
<td width="33%" align="center"><img src="docs/media/event_1.png" alt="A picture of a camera crew beside a waitress, who announces the visit" width="100%"><br><sub>A television team visits the restaurant</sub></td>
<td width="33%" align="center"><img src="docs/media/event_2.png" alt="A picture of a man with sunglasses and two guards beside a waitress, who hopes for an autograph" width="100%"><br><sub>A star among the guests</sub></td>
<td width="33%" align="center"><img src="docs/media/event_3.png" alt="A picture of a newspaper beside a smiling cook, who reports a fall of 20 percent" width="100%"><br><sub>A newspaper report on falling prices</sub></td>
</tr>
</table>

## Features

<table>
<tr>
<td width="50%" valign="top">

### Translation
Every menu, message, event, dish and conversation is in English, in all three restaurant styles. The descriptions of the dishes, the
introductions of the staff and the remarks of the guests are translated in full.

### Wine and cheese
The wine school with its lectures and examinations, the wine catalog and the cheese catalog are translated in full. Names of
wines, producers and regions are given in their original spelling. Clear factual errors in the original texts are corrected.

### Pictures
Menus, buttons, signs, newspapers and event pictures are lettered in English in the style of the originals.

</td>
<td width="50%" valign="top">

### Lettering
The original displays only full-width Japanese characters. A narrow font drawn for this project, with accented letters, makes room
for complete English sentences in every window.

### Patch program
The program reads six kinds of disc images, also inside archives, and writes four. The copy is verified by checksum, and the English
image is created in one step. No installation and no administrator rights are
required.

### Player's manual
An illustrated manual contains a quick start and a description of each screen, of the events and of the wine school.

</td>
</tr>
</table>

## Playing the game

- **Buttons.** As in most Japanese games, ○ confirms and × cancels.
- **Beginning.** At the start, the manager offers to arrange the entire restaurant. **Yes** leads directly to the first day.
- **Styles.** All three restaurant styles can be selected from the beginning.
- **Saved games.** The game is saved in the evening with **Options** > **Save Data**. A Memory Card with 3 free blocks is required.
- **Wine school and catalogs.** Both are opened from the title screen. Examinations passed in the wine school make further sommeliers
  available in Italian and French restaurants opened afterwards.

Emulators, controls and Memory Cards are described in [Playing](docs/guide/playing.md).

## Known limitations

- The English Edition has not been tested on a console.
- Signs and posters on the buildings in the background and the small covers of magazines remain in Japanese.
- The voices and songs are those of the original. The captions of the movies were already in English in the original.
- The name of a restaurant has at most eight characters, as in the original.
- Saved games of the Japanese original have not been tested with the English Edition.

Solutions to common problems are in [Troubleshooting](docs/guide/troubleshooting.md).

## Technical overview

```mermaid
flowchart LR
    A["Copy of the game<br><sub>any supported form</sub>"] --> B["Verification<br><sub>SHA-1 of every track</sub>"]
    B --> C["Patching<br><sub>English text, pictures,<br>font and program code</sub>"]
    C --> D["Checksums<br><sub>EDC and ECC of every<br>changed sector</sub>"]
    D --> E["English disc image<br><sub>BIN, CHD or IMG</sub>"]
```

The release does not contain the game. The patch of this project (`.patch`, also contained in the Windows program) consists of
instructions for copying from the player's own disc and of the data created by this project. The files in the common formats store the
changed bytes of the data track, so they also hold parts of the changed game files in packed form. A check during the build of the
project's own patch searches the new data for sequences of
32 or more bytes of the original game; only empty areas and a standard sequence of processor instructions are exempt.

<details>
<summary><b>Changes made by the patch</b></summary>
<br>

| Area | Change |
|---|---|
| Text | About 9,000 lines in the data files and in nine programs are replaced with English. |
| Font | A narrow font with accented letters is stored in an unused area of the game's own font file. |
| Text routines | The routines that draw text are replaced, in the same place and size, with versions for letters of different widths. |
| Pictures | The lettering is redrawn in the original palettes and sizes. |
| Disc | Files keep their place where possible. One larger file is accommodated by packing its neighbours more tightly. |
| Name entry | The pages for Japanese characters are removed; letters, digits and signs remain. |
| Layout | A few positions are adjusted by some pixels so that the text stands clear of the frames. |

</details>

<details>
<summary><b>Building from source</b></summary>
<br>

The source of the patch programs and of the build is in `installer/` and `tools/ps1/`. A complete build requires Python 3.12 with
`numpy`, `Pillow` and `capstone`. The following command requires only Python and the .NET Framework C# compiler included in Windows; it
reproduces the published Windows program from the published patch, which must be in the current folder:

```powershell
python -I tools/ps1/release.py --patch TheBistro-PS1-English-1.1.1.patch
```

A complete build from the original disc also requires the translation files and the descriptions of the pictures, which are not
published in this repository.

| Folder | Contents |
|---|---|
| `tools/ps1/` | Disc access, packing, text survey, font, text routines, pictures, build, patch and release |
| `installer/` | The patch program for Windows (C#) |
| `manual/` | The player's manual |
| `docs/` | The guide and the research notes |

No Japanese source text is stored in this repository.

</details>

## Feedback

Feedback, suggestions and bug reports are welcome and are made as issues on this repository, using the
[bug report form](../../issues/new/choose). Results on consoles and on other emulators are of particular interest. Game files, disc images
and BIOS files must not be attached or linked.

## Documentation

<table>
<tr>
<td width="50%" valign="top">

### [Installation Guide](docs/guide/README.md)
- [Creating the English disc image](docs/guide/installing.md)
- [Playing](docs/guide/playing.md): emulators, controls, Memory Cards, consoles
- [Troubleshooting and reporting a problem](docs/guide/troubleshooting.md)
- [Cheat codes](docs/cheats.md): for GameShark and six emulators

### [Changelog](CHANGELOG.md)
The contents of each release.

</td>
<td width="50%" valign="top">

### [Player's Manual](manual/bistro_manual.md)
A guide to playing the game: the first restaurant, staff, tables, menu, opening hours, evening work, rankings, events, wine
school and catalogs.

### Development
- [Research notes](docs/research.md): the methods used to translate the text and to adapt the game
- [Building from source](#technical-overview)

</td>
</tr>
</table>

## FAQ

<details>
<summary><b>Obtaining the game</b></summary>
<br>

The project cannot assist in obtaining the game or a console BIOS, and does not host or link to such files.
</details>

<details>
<summary><b>Use on a console</b></summary>
<br>

The changes follow the rules of the real hardware, but no test on a console has been made so far. Results can be reported on the
[issue page](../../issues).
</details>

<details>
<summary><b>The Windows version of The Bistro</b></summary>
<br>

This project concerns only the PlayStation game. An English edition of the Windows game is available separately:
[*The Bistro*](https://github.com/ShinTP-T/the-bistro-english).
</details>

<details>
<summary><b>Safety and Windows warnings</b></summary>
<br>

The program is not digitally signed, so Windows and web browsers may warn about it, as they do for any unsigned download. It does not
use the network and installs nothing. To verify the download, compare the file's SHA-256 with the value in `SHA256SUMS` on the release
page (`Get-FileHash .\TheBistro-PS1-English-1.1.1.exe` in PowerShell).
</details>

## Credits

JWS led the project and made the translation decisions. The translation, tools, reverse engineering and tests in emulators were
carried out with an AI assistant (Anthropic's Claude, in Claude Code), under the direction and review of JWS. Full credits are in
[CREDITS.md](CREDITS.md).

English editions of related games are also available:
[*The Bistro*](https://github.com/ShinTP-T/the-bistro-english),
[*The Bistro: Challenge Taiwan*](https://github.com/ShinTP-T/challenge-taiwan-english),
[*The Bistro 2*](https://github.com/ShinTP-T/the-bistro-2-english),
[*Only You: Hostess Club King*](https://github.com/ShinTP-T/only-you-english) and
[*3,000-Year Diner*](https://github.com/ShinTP-T/3000-year-diner-english).

## Licence

The game (its program, text, pictures, music and movies) belongs to its owners: *The Bistro: Ryouri & Wine no Shokunintachi* © 2000
Syscom Entertainment Inc. It is not covered by this project's licence. The screenshots show the game and are included only to
illustrate the project. Information for rights holders is in [docs/rights.md](docs/rights.md).

The project's code is under the MIT licence, and its English text and documents under CC BY 4.0. The full text is in
[LICENSE.md](LICENSE.md). This is a non-commercial fan project.
