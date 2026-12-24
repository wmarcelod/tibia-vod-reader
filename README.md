# tibia-vod-reader

*[Leia em português](README.pt-BR.md)*

Reads a recorded Tibia video and writes what is on the screen as data: creatures and players with their tile and health,
own health and mana, spells, cooldowns, item counts, worn items, position on the map, chat and the hunt panels.

It finds the parts of the screen by itself. You do not have to mark anything, and it does not matter where the streamer
put the panels, the webcam or the banners, or if the video is 720p or 1080p.

It only reads video files. It does not touch the game, its memory, the mouse or the keyboard.

## Install

### Windows, ready to use

Download the zip file of the [latest release](../../releases/latest), extract it and
open `tibia-vod-gui.exe`. Python, ffmpeg and yt-dlp are inside. The program is not signed, so Windows can show a warning the
first time: **More info**, then **Run anyway**. The folder also has `tibia-vod.exe`, the command line program.

### With Python

You need [Python](https://www.python.org/) 3.10 or newer and [ffmpeg](https://ffmpeg.org/) on the `PATH`.
Download this repository and, in its folder, run:

```
pip install .
pip install yt-dlp          # only to read a Twitch or YouTube address directly
```

The client writes its text in Verdana Bold. Windows and macOS have this font. On Linux, install it (package
`ttf-mscorefonts-installer`) or give the file in the variable `TIBIA_VOD_FONT`.

## Use

### Window

```
tibia-vod gui
```

![The window](docs/window.png)

Choose a video file or paste an address, give the range, and press **Check the screen** to see what was found or **Read the
video** to write the result. The window is in English and Portuguese and shows a short summary at the end. `tibia-vod-gui`
opens it without a console. It has the usual options; the command line has all of them. On Linux it needs the package `python3-tk`.

If a part is in the wrong place, choose it in the list and draw a box around the right place on the picture. The program
finds the exact border near your box. A part that is not in the video can be marked as **Not on the screen**, and **Undo**
takes back the last correction. **Read the video** then uses the corrected parts.

### Command line

One command does everything:

```
tibia-vod run my_hunt.mp4
```

The result is `my_hunt.jsonl`, one JSON object per line. Read a part of an online video:

```
tibia-vod run https://www.twitch.tv/videos/123456789 --start 1:18:00 --end 1:30:00
```

Check the layout first, and correct it by hand if something is wrong:

```
tibia-vod layout my_hunt.mp4          # writes my_hunt.layout.json and a picture with the parts drawn on it
tibia-vod fix my_hunt.mp4 --layout my_hunt.layout.json --part minimap --box 1750,0,1865,120
tibia-vod read my_hunt.mp4 --layout my_hunt.layout.json
```

`fix` needs only a box near the part (left, top, right, bottom in video pixels) and finds the exact border. `--none` marks a
part that is not in the video, `--exact` uses the box as it is.

Useful options: `--fps 2` (frames read per second), `-j 4` (processes), `--me "Name"` (your character, when it is not
found), `--names "Name One,Name Two"` (players that must be known), `--no-client`. `tibia-vod run -h` shows all of them.

### With your own Tibia client

If Tibia is installed on the computer, the program reads two things from it while it runs: the list of creature names, and
the minimap that you explored. The position on the map needs the second one. Nothing is copied and nothing from the game is
in this repository. Without a client the names are learned from the video, and the position is not available.

## Output

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86},
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99}]}
{"type": "cast", "t": 13.0, "who": "Some Druid", "spell": "exevo gran mas frigo", "x": 0, "y": 0, "conf": 0.97}
{"type": "amount", "t": 13.5, "bar": 2, "slot": 5, "from": 864, "to": 863}
```

`x` and `y` are tiles from the own character. Every value has a confidence, a part that is not on the screen gives no
record, and a value that could not be read is `null`. All fields are in [docs/FORMAT.md](docs/FORMAT.md).

```python
import json
rows = [json.loads(l) for l in open('my_hunt.jsonl', encoding='utf-8')]
casts = [r for r in rows if r['type'] == 'cast' and r['conf'] > .6]
```

## Accuracy

All numbers come from comparisons made by a program, except the check of the layout, which was made by eye on one picture per
video.

### Finding the parts of the screen

17 videos of 13 channels that were not used while the program was written (6 of the videos are 720p). Webcams, banners, donation
bars and QR codes cover parts of most of them. The first four columns are the **first run**, before any correction.

| Part | Right | Wrong place | Missed | Rightly "not available" | After corrections: right / wrong / missed |
|---|---|---|---|---|---|
| Game window and 15 x 11 grid | 15 | 1 | 1 | 0 | 16 / 1 / 0 |
| Own health and mana | 16 | 0 | 1 | 0 | 17 / 0 / 0 |
| Minimap | 10 | 2 | 0 | 5 | 10 / 0 / 0 |
| Equipment | 13 | 1 | 3 | 0 | 13 / 2 / 2 |
| Party list | 10 | 0 | 1 | 6 | 10 / 0 / 1 |
| Battle list | 3 | 8 | 1 | 5 | 5 / 0 / 0 |
| Chat | 5 | 0 | 4 | 8 | 5 / 0 / 4 |
| Cooldown icons | 3 | 3 | 1 | 10 | 3 / 0 / 3 |

In the 7 videos without a right minimap, the client is a modified one with a wide map, which the program does not support.

Action bars: 22 of 27 found in the first run. A video of another game gave no layout, as it should.

The errors of the first run were used to correct the program, so the last column is not an independent test. One of the
17 videos stopped the program in the first run because of a bug at the upper edge of the picture; it is counted after that repair.

### Reading the values

Compared with a log of the same hunts, made by a separate program: 5-player hunts, large groups of monsters, many effects.
These are difficult videos. The first two columns are **independent**: a channel and a day that were not used while the program was
written, read once, with the names found by the program. The other three were used during the work.

| Item | New channel, 1920 x 1080, 6 Mbit/s | New day, 1920 x 1010, 8 Mbit/s | A, 1920 x 1010, 8 Mbit/s | B, 1920 x 1010, 8 Mbit/s | B, 1368 x 720, 3 Mbit/s |
|---|---|---|---|---|---|
| Own position, standing: exact tile | 98 % (47) | 95 % (64) | (1) | (1) | (1) |
| Own position, all: exact / at most 1 tile wrong | 66 % / 97 % (179) | 65 % / 94 % (186) | (1) / 87 % (121) | (1) / 85 % (124) | (1) / 81 % (129) |
| Party members in the picture: found | 94 % (608) | 95 % (626) | 97 % (408) | 93 % (401) | 50 % (420) |
| Party member, standing: exact tile | 87 % (104) | 93 % (122) | 93 % (60) | 85 % (46) | 71 % (28) |
| Party member, all: exact / at most 1 tile wrong | 54 % / 92 % | 56 % / 90 % | 54 % / 86 % | 50 % / 84 % | 43 % / 71 % |
| Party member: health, median error | 1.0 (71) | 1.0 (96) | 2.0 (47) | 1.0 (38) | 4.5 (16) |
| Own health, median error | 1.1 (47) | 0.2 (65) | 0.7 (36) | 0.6 (28) | 1.0 (28) |
| Monsters: found / right | 69 % / 84 % (1749) | 66 % / 88 % (1814) | 71 % / 83 % (1150) | 67 % / 76 % (1000) | 31 % / 80 % (1044) |
| Monster: exact tile / health, median error | 60 % / 2 | 59 % / 1 | 62 % / 1 | 57 % / 2 | 62 % / 4 |
| Own spells: found / right | (2) | (2) | 95 % / 99 % (198) | 93 % / 99 % (139) | 91 % / 99 % (139) |
| Own spells: delay, median | (2) | (2) | 0.2 s | 0.3 s | 0.3 s |

The number of samples is in brackets. Every video is 240 s long, and A is 351 s. Health is in points of a percentage.

* *Standing*: the creature and the character did not move at that moment. In the other moments the log and the video are not
  exactly at the same time, so a part of the error is not from the reader. The constant time difference between a video and its
  log is not known: the value that fits best was used.
* *Found*: part of the true items that the program gives. *Right*: part of the given items that is true. A monster is right when
  the log has the same kind of monster at most 1 tile away.
* (1) The minimap was zoomed out one step. One map pixel is two tiles there, so an exact tile is not possible.
* (2) The log of these videos has no spells. For the others, a spell is right when the log has the same words at most 1.6 s away.
  Their log misses many spells, so "right" is counted only at times without a hole in the log (170, 112 and 111 spells). Over the
  whole time, only 52 % to 56 % of the spells that were read are in the log.

Not measured: worn items, hunt panels, chat text and item counts. The item counts looked right in a check by eye at 1080p.

### Speed

Reading 2 frames per second with 4 processes takes about as long as the video: 240 s of 1080p video took 182 s to
225 s, and 240 s of 720p video took 291 s. This includes 1 to 2 minutes at the start to find the layout and the names. It was
measured at low priority on the efficiency cores of a desktop processor, while other programs were running. A graphics card is
not used.

## What does not work

* **720p.** Letters of 11 pixels become 7 pixels. Position, own health and own spells still work. Half of the creatures that
  are read at 1080p are missed, item counts are not available, and names can have a wrong letter (give them with `--names`).
  Download 1080p when you can.
* **Crowds.** Names that cover each other are not read. A creature that is not in the output can still be there.
* **Spells of other players** are read only when the game shows their text. Many players turn it off.
* **The character stands still.** The game window is found because the picture moves. When the character does not walk in the
  whole range, the game window can be missed, or another window that moves over the game can be taken for it. Read a longer
  range, or draw the game window yourself.
* **Equipment in modified clients.** The slots can be missed, or empty action slots can be taken for them (2 of 17 videos). Look
  at the picture that `tibia-vod layout` writes, and correct it with `tibia-vod fix` or in the window.
* **Without your own client**, creature names are learned from the video only. Some can be cut or wrong.
* **Modified clients with a wide map** ("Map View" over the full side panel): there is no position. The map is not found, or a small box
  in a wrong place is given for it. Mark the minimap as not on the screen.
* **Position** needs a visible minimap and your own map files. The place is unknown in areas that you did not explore. With the
  minimap zoomed out, one map pixel is two or four tiles.
* **Cooldown icons** are the part that is missed most, mainly under overlays and below 1080p.
* **Health and mana only as arcs** around the character: not read. One normal bar must be visible.
* **Players outside the party** in a 720p video get no name when the client list is used.
* **Worn items and hunt panels** are read, but their error was not measured: the reference data has no such events.
* Only Latin letters. Only the client with the grey panels (version 13 and newer) was tested.

## How it works

1. Frames from the whole video are compared to find where the scene changes, and the layout is found once for each scene.
   The game window is the rectangle that holds 15 x 11 square tiles. The other parts are found by their frames, titles and
   text, at the scale of the client, which is measured from the letters.
2. The names of players and creatures are collected from the labels, the party list and the battle list.
3. Frames are read two times per second. Text is read with the letters of the font, not with a trained model.
4. The frames are joined: creatures get a number that stays, the camera movement is removed, and a spell text counts once.

## Tests

```
pip install .[test]
pytest
```

The tests draw small artificial pictures, so no game picture is in this repository.

## Licence and credits

[MIT](LICENSE).

The program uses [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) and
[Pillow](https://python-pillow.org/) (MIT-CMU). It starts ffmpeg and yt-dlp as separate programs and does not contain them.
The spell words and cooldowns are facts from the public spell library of the game.

Tibia is a trademark of CipSoft GmbH. This project is not made, supported or approved by CipSoft. Videos belong to the
people who made them: ask before you publish data or pictures from the video of another person.
