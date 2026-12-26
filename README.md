# tibia-vod-reader

*[Leia em português](README.pt-BR.md)*

Reads a recorded Tibia video and writes what is on the screen as data: creatures and players with their tile and health,
own health and mana, spells, cooldowns, item counts, worn items, position on the map, chat and the hunt panels.

It finds the parts of the screen by itself. You do not have to mark anything, and it does not matter where the streamer
put the panels, the webcam or the banners, or if the video is 720p or 1080p.

From this data, `tibia-vod analyse` makes a report about the hunt: spells, health, stops, laps and XP per hour. `tibia-vod tables`
writes it as tables, for a spreadsheet, for your own questions, or to train a model.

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

**Analyse** makes a page with tables and charts from the result and opens it in the browser. When there is no result for the
video that is in the fields, it asks for a file; choose more than one to compare them. **Tables** writes the result as CSV files
into a folder and opens it.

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

Useful options: `--fps 2` (frames read per second; 5 takes about twice as long), `-j 4` (processes), `--me "Name"` (your
character, when it is not found), `--names "Name One,Name Two"` (players that must be known), `--no-client`. `tibia-vod run -h`
shows all of them.

`--vocabulary FILE` uses exactly the names in this file and learns none. The file is JSON with `me`, `players` and `monsters`, or
another output file. `--official yes|no` writes into the file if this was the official game; without it the value is null.

`--numbers` also reads the floating numbers of the game window: damage, healing, mana and experience. This part is
**experimental** and off without the option. It makes the reading about 22 to 27 % slower (4 videos, without decoding). Of 114
numbers from 11 channels, 109 were right (96 %, checked by eye), and in a second check with 3 other pictures 32 of 36. Red numbers
(physical and death damage) are not read, and many numbers are missed where they cover each other or where the game window is
scaled down. So use them for single hits, not for sums.

### Analyse a reading

```
tibia-vod analyse my_hunt.jsonl
```

This makes numbers about the hunt from an output file: how often each spell was cast and in which situation, heals and the health
before them, healing and damage of each party member, health of the party, own health and mana, supplies, XP per hour, laps,
where the players were, monsters beside each of them, stops of the leader, and kills. A part of the output, from the invented
hunt that the tests use and not from a real video:

```
Analysis of a recorded hunt
Reading: my_hunt.jsonl
n = how many times it was measured.

Spells per player
=================
  Player       Vocation  Casts  Seconds between attacks                    Attack turns used  Attack / healing / support
  -----------  --------  -----  -----------------------------------------  -----------------  --------------------------
  Some Druid   druid     2,100  2.5 (8 of 10 from 2.3 to 2.7; n = 719)     80 % (n = 720)     720 / 1,380 / 0
  Some Knight  knight    780    2 (8 of 10 from 2 to 2.2; n = 719 of 779)  100 % (n = 719)    780 / 0 / 0

Which spell when
================
  Some Druid: priority list                  exevo ulus tera = exevo fur tera > exevo tera hur > exori frigo
  Some Druid: casts that the list explains   99.9 % of 720 (always the most common spell: 33 %)

Own health and mana
===================
  Health                            median 100 %, lowest 5 % of the time below 99 % (n = 3,600)
  Lowest health                     80.0 %, at 0:04
  Health lost per second            2 % of the full health (1,800 s)

Experience
==========
  XP Analyser: XP Gain, from the counter  36,000,000 per hour (17,950,000 in 29.9 min; n = 360)
  XP Analyser: Raw XP/h, as shown         median 20,000,000 (first 20,000,000, last 20,000,000; n = 360)

Movement
========
  Tiles per minute                       80 (in 30.0 min)
  Lap                                    120 s (half of the times from 120 to 120; about 14 laps), 30 per hour

Stops of the leader (experimental)
==================================
  Stops with 3 or more monsters                       240 per hour (n = 120)
  Length                                              9.7 s (half of the times from 9.5 to 10.0; n = 120)
  Monsters at the start / most / at the end           6 / 6 / 2 (n = 120)
  Health of the monsters that are left, summed        128 % (half of the times from 128 to 128; n = 120), 100 % = one
                                                      full monster
```

`--html my_hunt.report.html` writes a page with charts instead of the text. In the window, the button **Analyse** makes this
page and opens it. With two or more files you get a comparison. `--anonymous` puts roles in the place of the names of the
players, for a page that you want to show. `--json` writes the numbers for other programs.

![The first part of the page, with the invented hunt](docs/report.png)

Some things can not be known from a video. Players who are off the screen are not heard, and silence is not zero. Not all
monsters are read, so kills are a lower limit. Healing and damage of each player are known only while the Party Hunt panel is
open. Which item is on an action bar slot is not visible. The numbers come with the size of their sample or the time that was
read, and what was not visible is "not measured". The methods, their limits and a check with an invented hunt are in
[docs/ANALYSIS.md](docs/ANALYSIS.md).

### Look at a reading

```
tibia-vod board my_hunt.jsonl
```

This writes `my_hunt.board.html`, a page that plays the reading as a board: every creature and player on its tile with the health, steps,
spells, heals, and a list of the actions of each turn. Choose the video file in the page, and it plays beside the board at the same
time, so you see at once where the reader is wrong. The video stays on your computer, and the page loads and sends nothing.
`--anonymous` puts roles in the place of names. What each mark means is in [docs/BOARD.md](docs/BOARD.md).

It also takes the folder of a hunt that `tibia-vod tables` made ([docs/TABLES.md](docs/TABLES.md)): `tibia-vod board
my_hunt.tables`. Two screens of one hunt are joined on one board when their places can be compared, and lines of the game log are
among the actions. `--minutes 10-25` shows only a part. With many hunts, `tibia-vod board HUNTS -o PAGES` writes a page for each
and a list. The folder holds hunt folders, readings, or one folder of readings for each hunt.

To look at the hunt itself, with walls, all floors and your own notes on the map, use
[tibia-hunt-simulator](https://github.com/wmarcelod/tibia-hunt-simulator) with the same folder.

![The board, with the invented hunt](docs/board.png)

### Tables for a spreadsheet or for training

```
tibia-vod tables my_hunt.jsonl
```

This writes a folder with nine tables: people, creatures, places, health, events, numbers of the panels, and what could be
seen at each time. The files are Parquet when `pyarrow` is installed (`pip install "tibia-vod-reader[tables]"`), else CSV, as in the
Windows package. `--csv` always gives CSV. Each row says when a program that does not know the future could have had it, so a model can
learn from it without looking ahead. Two files of the same hunt, from two screens, can be put together. `--anonymous` leaves out
names, levels, chat and clock. All columns are in [docs/TABLES.md](docs/TABLES.md).

The report answers only some questions. With the tables you can ask your own. Three examples, with `pip install pandas`:

```python
import pandas as pd

T = {n: pd.read_csv(f'my_hunt.tables/{n}.csv') for n in ('people', 'entities', 'positions', 'counters')}      # or read_parquet
who = T['people'].set_index('entity').person                         # 1: druid-1, 2: knight-1
seen = T['positions'][lambda p: p.obs == 'seen']
players = seen[seen.entity < 100].assign(player=lambda p: p.entity.map(who))
monsters = seen.merge(T['entities'][lambda e: e.kind == 'monster'][['entity', 'species']])

# Which monsters stood beside each player, and for how long?
near = monsters.merge(players, on='frame', suffixes=('', '_player'))
near = near[((near.dx - near.dx_player).abs() <= 1) & ((near.dy - near.dy_player).abs() <= 1)]
beside = near.groupby(['player', 'species']).agg(seconds=('frame', 'nunique'), different=('entity', 'nunique'))
beside['seconds'] /= 2                                               # two pictures per second
print(beside.reset_index().to_string(index=False), '\n')

# How much did each member heal per minute?
C = T['counters'][lambda c: (c.panel == 'Party Hunt') & (c.name == 'healing')]
step = C.groupby('entity').value.diff()
gain = step.where(step >= 0, C.value)[step.notna()]                  # a smaller number: the panel was reset
print((gain.groupby(C.entity.map(who)).sum() / (C.t_ms.max() - C.t_ms.min()) * 60_000).round().to_string(), '\n')

# Where was everybody at 10:00?
print(players[players.t_ms == 600_000][['player', 'x', 'y', 'z', 'hp_pct']].to_string(index=False))
```

For the invented hunt (30 minutes, with the Party Hunt panel open) this prints:

```
  player     species  seconds  different
 druid-1    Cave Rat    585.0        120
 druid-1 Stone Golem    975.0        210
knight-1    Cave Rat   1095.0        270
knight-1 Stone Golem   1230.0        360

entity
druid-1     119867.0
knight-1     29967.0

  player     x     y  z  hp_pct
 druid-1 32016 31000  7     100
knight-1 32020 31000  7      90
```

A video does not show which player a monster attacks. "Beside" is what can be seen: a monster at most one tile away.

### With your own Tibia client

If Tibia is installed on the computer, the program reads two things from it while it runs: the list of creature names, and
the minimap that you explored. The position on the map needs the second one. Nothing is copied and nothing from the game is
in this repository. Without a client the names are learned from the video, and the position is not available.

## What you get at each instant

By default the video is read two times per second. All fields are in [docs/FORMAT.md](docs/FORMAT.md). "Not measured" means that nobody
compared this item with the truth yet.

| Item | Field | How good it is |
|---|---|---|
| Creatures in the picture: name, tile, health, a number that stays | `creatures` in `frame` | 71 to 78 % of the monsters found at 1080p, 81 to 92 % of the given ones right, without the guesses of `fill: past` (n = 1,000 to 1,814 in each of 4 videos) |
| Players in the picture: the same | `creatures` in `frame` | 95 to 100 % of the party members found at 1080p (n = 401 to 626 in each of 4 videos); health: median error 1 point |
| Steps of creatures and players: from which tile to which | `moved` in a row of `creatures` | monsters: the step between two pictures was the same as in the recording in 71 % (n = 177) and 67 % (n = 196) of the pairs, and in about half of those in which the monster walked (59 of 113), 2 videos. The recording and the video are not at exactly the same time, so a part of this error is not from the reader. Players: not measured |
| Own health and mana | `self` in `frame` | health: median error 0.2 to 1.1 points; mana: not measured |
| Own place on the map | `position` in `frame` | exact tile in 95 to 98 % while standing (n = 111), with the minimap at full zoom |
| Own steps | `step` in `frame` | at most 1.6 tiles away from the map in 95 % (n = 694, 2 videos), with a `conf` of 0.5 or more |
| Health and mana in the party list | `party_list` in `frame` | against the bar over the player: median difference about 1 point, more than 10 points in 5 to 11 % (4 videos, n = 552 to 755) |
| Spells: who, words, place | `cast` | own spells: 91 to 95 % found, 99 % right; other players: not measured |
| What a spell did: tiles, side, creatures in the area, who lost health | `result` | own attack spells: number of creatures in the area right in 58 %, at most 1 wrong in 86 % (n = 355, 1 video); the number with a sign of a hit (`struck`) is too low: 3.8 of 5.0. In 6 minutes of this video, `--fps 5` gave 71 % and 95 % (n = 80), and 2 per second gave 60 % and 88 % (n = 77) |
| Who healed whom, health before and after | `result` | health before the heal: median error 3 points, 91 % within 10 (n = 153); after it: 4 points, 86 % within 10 (n = 166), 1 video |
| Turns: the spell, none, or not known | `turns` with the tables | attack turns of the own character: 94 % of 402 spells in a log are a turn with the same words, but about 1 in 7 turns with `none` has a spell in truth (1 video). Healing turns and other players: not measured |
| Could the words of a player be seen | `cast_visible` in `frame` | words that had to be there were read in 233 of 236 cases with nothing over them |
| Cooldown groups and icons | `groups` in `frame`, `cooldown` | not measured |
| Items that were used, action bar counts | `use`, `amount` | not measured; counts looked right in a check by eye at 1080p |
| Worn items | `equip` | not measured |
| Healing, damage and balance of each member | `member` | all 79 values that were given were right, 17 of the 96 visible ones were left out (8 channels, by eye) |
| Other panels: XP, supplies, damage types | `panel` | compared only between 720p and 1080p copies of the same video |
| Chat, Server Log, status line | `chat`, `log`, `message` | not measured |
| Floating numbers, with `--numbers` | `number` | experimental: 109 of 114 right, no red ones, many missed |
| Jumps of the video, client not visible | `cut`, `gap` | jumps that were made on purpose: 100 of 101 found with the map, 62 % of 99 without it and without the clock |

The tables carry all of this too ([docs/TABLES.md](docs/TABLES.md)). `tibia-vod board` plays it beside the video, so you can see
how good it is for your own video.

## Output

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7,
          "hp_conf": 0.93, "mana_conf": 0.82, "conf": 0.82},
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

## Train a model with it

The tables become arrays with `load.inputs` (what was known at an instant) and `load.labels` (what the player did next). What
nobody could see is a mask, not a zero. This example learns when the druid of the invented hunt casts which spell:

```python
import numpy as np
from sklearn.ensemble import RandomForestClassifier                  # pip install scikit-learn

from tibia_vod_reader.tables import load

SPELLS = ['exevo ulus tera', 'exevo fur tera', 'exevo tera hur', 'exori frigo']
h = load.Hunt('my_hunt.tables')
me, at = h.who('druid'), np.arange(60_000, 1_790_000, 500)           # every half second, in ms
X = load.inputs(h, at, me, SPELLS)                                   # only what was already known at each time
Y = load.labels(h, at, me, 1000, SPELLS)                             # the attack spell of the next second (0: none)
good = Y['attack_ok']                                                # False where nobody could see him
x = np.column_stack([X['since'], X['monsters'].reshape(len(at), -1)])[good]
y, n = Y['attack'][good], good.sum() // 2
model = RandomForestClassifier(random_state=0).fit(x[:n], y[:n])     # learn from the first half, test with the second one
print(f'right: {model.score(x[n:], y[n:]):.0%}. Always the most common answer: {(y[n:] == np.bincount(y[:n]).argmax()).mean():.0%} (n = {len(y) - n:,})')
```

It prints `right: 100%. Always the most common answer: 60% (n = 1,730)`. The invented druid follows a fixed rule, so this is easy.
A real player is not.

* Use many hunts, and keep whole days or whole players for the test. Two instants of the same hunt are nearly the same.
  [docs/TABLES.md](docs/TABLES.md) has the code for many folders, all arrays, and a check of the split.
* `known` in the output file and `known_ms` in the tables are the time from which a row could be written. Read "What uses later
  pictures" in [docs/FORMAT.md](docs/FORMAT.md).
* The layout and the names are learned from the whole video before the reading, and `known` does not count this. Give fixed ones
  with `--layout` and `--vocabulary` when it matters.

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

Compared with an independent recording of the same hunts: 5-player hunts, large groups of monsters, many effects. These are
difficult videos. The first two columns are **independent**: a channel and a day that were not used while the program was
written, read once, with the names found by the program. The other three were used during the work. The rows with (3) were
measured again after a change and are not independent.

| Item | New channel, 1920 x 1080, 6 Mbit/s | New day, 1920 x 1010, 8 Mbit/s | A, 1920 x 1010, 8 Mbit/s | B, 1920 x 1010, 8 Mbit/s | B, 1368 x 720, 3 Mbit/s |
|---|---|---|---|---|---|
| Own position, standing: exact tile | 98 % (47) | 95 % (64) | (1) | (1) | (1) |
| Own position, all: exact / at most 1 tile wrong | 66 % / 97 % (179) | 65 % / 94 % (186) | (1) / 87 % (121) | (1) / 85 % (124) | (1) / 81 % (129) |
| Party members in the picture: found (3) | 96 % (604) | 97 % (626) | 100 % (408) | 95 % (401) | 63 % (396) |
| Party member, standing: exact tile (3) | 88 % (103) | 93 % (124) | 95 % (60) | 87 % (45) | 90 % (31) |
| Party member, all: exact / at most 1 tile wrong (3) | 55 % / 91 % | 55 % / 91 % | 53 % / 86 % | 50 % / 84 % | 40 % / 67 % |
| Party member: health, median error (3) | 1.0 (70) | 1.0 (96) | 1.0 (45) | 1.0 (39) | 4.0 (7) |
| Own health, median error | 1.1 (47) | 0.2 (65) | 0.7 (36) | 0.6 (28) | 1.0 (28) |
| Monsters: found / right (3) (4) | 71 % / 92 % (1733) | 72 % / 91 % (1814) | 78 % / 88 % (1150) | 74 % / 81 % (1000) | 33 % / 80 % (1004) |
| Monsters with the part before the rewrite: found / right (3) | 69 % / 84 % | 66 % / 88 % | 71 % / 83 % | 67 % / 76 % | 31 % / 80 % |
| Monster: exact tile / health, median error (3) | 60 % / 1 | 57 % / 1 | 61 % / 1 | 56 % / 1 | 55 % / 2 |
| Own spells: found / right | (2) | (2) | 95 % / 99 % (198) | 93 % / 99 % (139) | 91 % / 99 % (139) |
| Own spells: delay, median | (2) | (2) | 0.2 s | 0.3 s | 0.3 s |

The number of samples is in brackets. Every video is 240 s long, and A is 351 s. Health is in points of a percentage.

* *Standing*: the creature and the character did not move at that moment. In the other moments the recording and the video are
  not exactly at the same time, so a part of the error is not from the reader. The constant time difference between a video and
  its recording is not known: the value that fits best was used.
* *Found*: part of the true items that the program gives. *Right*: part of the given items that is true. A monster is right when
  the recording has the same kind of monster at most 1 tile away.
* (1) The minimap was zoomed out one step. One map pixel is two tiles there, so an exact tile is not possible.
* (2) The recording of these videos has no spells. For the others, a spell is right when the recording has the same words at most
  1.6 s away. Their recording misses many spells, so "right" is counted only at times without a hole in it (170, 112 and 111
  spells). Over the whole time, only 52 % to 56 % of the spells that were read are in the recording.
* (3) The part that finds creatures was rewritten after the first reading of the new channel and the new day, and both videos were
  looked at for that work. A test on 120 s of each of them that had not been looked at, read once with the final program: monsters
  found / right were 66 % / 86 % (916) with the old part and 72 % / 94 % with the new one for the channel, and 62 % / 88 % (669) and
  70 % / 92 % for the day. The part was changed again after the measurement of this table. With the last version, 120 s of each of the first
  four videos gave 72 % / 95 % (806), 72 % / 89 % (946), 80 % / 84 % (301) and 81 % / 87 % (404).
* (4) Without the rows with `fill: past`. Such a row is a guess: the creature was there less than 1.6 s ago and was not seen
  again. The old part wrote almost no such row (8 of 2,351 rows in one video), so they are not part of the comparison. With them,
  found / right are 80 % / 90 %, 81 % / 90 %, 84 % / 83 %, 78 % / 77 % and 45 % / 77 %. Use them when a missing monster is worse
  than a wrong one.
* The recording keeps a monster in its list for some time after its death, and such a monster counts as missed in the table. Of
  the monsters that were certainly alive in the recording, 82 % (1634), 80 % (1718), 92 % (976) and 88 % (886) were found in the
  first four videos, without guesses. The goal for this part is 85 %: two of the four videos reach it. With the guesses all four
  do (90 % to 95 %), but then more of the given ones are wrong (see (4)). In 41 crowded pictures of these four videos, a count by
  eye gave 455 monsters with a visible bar or name: 427 of them (94 %) were read in the same picture, and none was wrong. Faults
  that were seen in these pictures were corrected before the last count, so this count is not an independent test, and it does not
  hold for other channels (next table).

**Other channels.** There is no recording for them, so these are counts by eye. The clips are 1080p and 30 to 40 s long. The names
were given for C1, C2 and C4 and learned by the program for C3. The clips were used to correct the program, so this is not an
independent test. Another client puts the letters at another place over the bar, and the program now measures this place and the
colours of the bars and letters in each video.

| Channel | In the same picture | Before | Now |
|---|---|---|---|
| C1 | 136 monsters in 10 crowded pictures: right name / wrong rows | 110 (81 %) / 4 | 108 (79 %) / 2 |
| C2, letters 2 columns left and 1 row down | 151 monsters in 10 crowded pictures: right name / wrong rows | 72 (48 %) / 31 | 127 (84 %) / 5 |
| C1, C2, C3 | names of party members that were read, 80 pictures each | 148, 8, 87 | 153, 152, 95 |
| C4, letters 1 column left | names of party members that were read, 60 pictures | 140, at least 32 wrong | 109 |
| C3 | spell texts in 40 s | 107 | 124, with all of the 107 |

With the rows that have `fill: both`, C1 has 117 right and 4 wrong, and C2 has 133 right and 9 wrong. On C1, C3 and C4, 51 names of
party members were read only before, and 7 of them were true: these are lost. 37 are read only now, and 36 of them are true.

Not measured: worn items, chat text and item counts. The item counts looked right in a check by eye at 1080p. The part
"What you get at each instant" says it for each item.

### Speed

Reading 2 frames per second with 4 processes takes about as long as the video: 240 s of 1080p video took 182 s to
225 s, and 240 s of 720p video took 291 s. This includes 1 to 2 minutes at the start to find the layout and the names. It was
measured at low priority on the efficiency cores of a desktop processor, while other programs were running. A graphics card is
not used.

With `--fps 5` a reading takes 2.1 times as long as with `--fps 2` (30 s of video B). In 70 s of the same video it gave 74 spell texts
instead of 65, and creature steps of more than one tile between two frames fell from 138 to 43. When a player walked and cast within
one second, the order was not certain for 37 % of 68 spells, instead of 66 % of 59. Use 5 when the order of actions matters.

## What does not work

* **720p.** Letters of 11 pixels become 7 pixels. Position, own health and own spells still work. Half of the creatures that
  are read at 1080p are missed, item counts are not available, and names can have a wrong letter (give them with `--names`).
  Download 1080p when you can.
* **Crowds.** A creature is found by its health bar, also when other names cover its name. It is missed when its bar and most of
  its name are covered: by a spell text, by numbers or by the arcs around the character. The name of a creature with less than 8
  % health is dark red and sometimes can not be read. A creature that is not in the output can still be there.
* **Soft pictures.** In 720p videos, and in 1080p videos where the client is scaled or the picture is soft, creatures are found by
  their names and not by their bars. The program measures the blur of the letters and decides: bars first up to a
  `blur` of 0.45. The field `labels` of the `layout` record says which way was used.
* **Spells of other players** are read only when the game shows their text. Many players turn it off.
* **The character stands still.** The game window is found because the picture moves. When the character does not walk in the
  whole range, the game window can be missed, or another window that moves over the game can be taken for it. Read a longer
  range, or draw the game window yourself.
* **Equipment in modified clients.** The slots can be missed, or empty action slots can be taken for them (2 of 17 videos). Look
  at the picture that `tibia-vod layout` writes, and correct it with `tibia-vod fix` or in the window.
* **Names that are learned from the video** can have wrong letters at 1080p too. In 60 s of channel C2, read once with this version, all
  three player names that were learned had a wrong letter, and party members were also listed as monsters. Give the names with
  `--me` and `--names`; the table above was made with given names for this channel.
* **Without your own client**, creature names are learned from the video only. Some can be cut or wrong.
* **Modified clients with a wide map** ("Map View" over the full side panel): there is no position. The map is not found, or a small box
  in a wrong place is given for it. Mark the minimap as not on the screen.
* **Position** needs a visible minimap and your own map files. The place is unknown in areas that you did not explore. With the
  minimap zoomed out, one map pixel is two or four tiles.
* **Cooldown icons** are the part that is missed most, mainly under overlays and below 1080p.
* **Health and mana only as arcs** around the character: not read. One normal bar must be visible.
* **Players outside the party** in a 720p video get no name when the client list is used.
* **Worn items** are read, but their error was not measured. **Party Hunt panel**: all 79 values that were given in a check by eye were
  right (8 channels, one moment each), and 17 of the 96 visible values were left out, most of them in soft videos. The other panels
  were compared only between 720p and 1080p copies of the same video.
* **Red floating numbers** (physical and death damage) are not read, and the others are not complete: do not add them up.
* **Whom a monster attacks** is not in the data. The tables say who stood beside whom.
* Only Latin letters. Only the client with the grey panels (version 13 and newer) was tested.

## How it works

1. Frames from the whole video are compared to find where the scene changes, and the layout is found once for each scene.
   The game window is the rectangle that holds 15 x 11 square tiles. The other parts are found by their frames, titles and
   text, at the scale of the client, which is measured from the letters.
2. The names of players and creatures are collected from the labels, the party list and the battle list. In a sharp video, the
   place and the colours of the names over the health bars are measured too.
3. Frames are read two times per second. Text is read with the letters of the font, not with a trained model.
4. The frames are joined: creatures get a number that stays, also when two of them cross, the camera movement is removed, and a
   spell text counts once.

## Tests

```
pip install .[test]
pytest
```

The tests draw small artificial pictures and make up a hunt, so no game picture and no real hunt is in this repository. With `pyarrow`,
`pandas` and `scikit-learn` installed, they also run the examples of this page.

## Licence and credits

[MIT](LICENSE).

The program uses [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) and
[Pillow](https://python-pillow.org/) (MIT-CMU). It starts ffmpeg and yt-dlp as separate programs and does not contain them.
The spell words and cooldowns are facts from the public spell library of the game.

Tibia is a trademark of CipSoft GmbH. This project is not made, supported or approved by CipSoft. Videos belong to the
people who made them: ask before you publish data or pictures from the video of another person.
