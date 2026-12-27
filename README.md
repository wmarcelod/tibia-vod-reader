# tibia-vod-reader

*[Leia em português](README.pt-BR.md)*

Reads a recorded Tibia video and writes what is on the screen as JSON lines: creatures and players with tile and health, own health and
mana, spells, cooldowns, item counts, worn items, map position, chat and the hunt panels. It finds the parts of the screen by itself, at
720p or 1080p, with panels, webcam and banners in any place.

It also makes a report of the hunt, a page that plays the reading beside the video, and tables. It does not interact with the game.

## Install

### Windows

Download the zip file of the [latest release](../../releases/latest), extract it and open `tibia-vod-gui.exe`. Python, ffmpeg and yt-dlp
are included. `tibia-vod.exe` is the command line program.

The program is not signed. If Windows shows a warning, click More info and Run anyway.

### Python

Requires [Python](https://www.python.org/) 3.10 or newer and [ffmpeg](https://ffmpeg.org/) on the `PATH`. In the folder of this repository:

```
pip install .
pip install yt-dlp          # only to read a Twitch or YouTube address directly
```

Linux also needs `python3-tk` for the window and the font Verdana Bold (package `ttf-mscorefonts-installer`, or the path of the font file in
`TIBIA_VOD_FONT`).

## Usage

### Window

```
tibia-vod gui
```

![The window](docs/window.png)

Choose a video file or paste an address, and give the range.

| Button | Function |
|---|---|
| Check the screen | shows the parts that were found |
| Read the video | writes the result and shows a summary |
| Analyse | opens the report in the browser. If the video has no result, asks for one or more files |
| Tables | writes the result as CSV files and opens the folder |

To correct a part, select it in the list and draw a box around it on the picture, or click Not on the screen. The exact border is found
near the box. Undo takes back the last correction.

The window is in English and Portuguese and has the most used options. `tibia-vod-gui` opens it without a console.

### Command line

```
tibia-vod run my_hunt.mp4
```

Writes `my_hunt.jsonl`. Part of an online video:

```
tibia-vod run https://www.twitch.tv/videos/123456789 --start 1:18:00 --end 1:30:00
```

Check and correct the layout before reading:

```
tibia-vod layout my_hunt.mp4          # writes my_hunt.layout.json and a picture with the parts drawn on it
tibia-vod fix my_hunt.mp4 --layout my_hunt.layout.json --part minimap --box 1750,0,1865,120
tibia-vod read my_hunt.mp4 --layout my_hunt.layout.json
```

`--box` is left, top, right, bottom in video pixels, near the part. `--none` marks a part that is not in the video. `--exact` uses the box
as it is.

Main options of `run` and `read` (`-h` shows all):

| Option | Function |
|---|---|
| `--fps 2` | frames read per second |
| `-j 4` | processes |
| `--me "Name"` | own character, when it is not found |
| `--names "Name One,Name Two"` | players that must be known |
| `--vocabulary FILE` | only the names in this file: JSON with `me`, `players` and `monsters`, or another output file |
| `--official yes` or `no` | records if this was the official game. Default: null |
| `--no-client` | ignores the installed client |
| `--numbers` | experimental: also reads floating numbers (damage, healing, mana, experience) |

`--numbers` makes the reading 22 to 27 % slower. By eye, 109 of 114 numbers were right. Red numbers (physical and death damage) are not read
and many others are missed, so sums are wrong.

### Analyse

```
tibia-vod analyse my_hunt.jsonl
```

Reports spells, heals, damage, health and mana, supplies, XP per hour, laps, positions, stops of the leader and kills. Part of the output,
from the invented hunt of the tests:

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

`--html FILE` writes a page with charts, `--json FILE` the numbers for other programs. `--anonymous` uses roles instead of player names. Two
or more files give a comparison.

![The first part of the page, with the invented hunt](docs/report.png)

Kills are a lower limit, because not all monsters are read. Healing and damage of each player need the Party Hunt panel open. Players off
the screen are not measured. Methods and limits: [docs/ANALYSIS.md](docs/ANALYSIS.md).

### Board

```
tibia-vod board my_hunt.jsonl
```

Writes `my_hunt.board.html`, a page that plays the reading tile by tile. Choose the video file in the page to play both at the same time.
The page loads and sends nothing.

- `tibia-vod board my_hunt.tables` uses a folder made by `tibia-vod tables`, also with two screens of one hunt.
- `tibia-vod board HUNTS -o PAGES` writes a page for each hunt in a folder, and a list.
- `--minutes 10-25` shows only this part. `--anonymous` uses roles instead of names.

Marks: [docs/BOARD.md](docs/BOARD.md). [tibia-hunt-simulator](https://github.com/wmarcelod/tibia-hunt-simulator) shows the same folder with
walls, all floors and notes on the map.

![The board, with the invented hunt](docs/board.png)

### Tables

```
tibia-vod tables my_hunt.jsonl
```

Writes the folder `my_hunt.tables` with nine tables: people, creatures, places, health, events, panel numbers and what was visible at each
time. Columns: [docs/TABLES.md](docs/TABLES.md).

- Parquet when `pyarrow` is installed (`pip install "tibia-vod-reader[tables]"`), else CSV. The Windows package and `--csv` write CSV.
- Two files of one hunt, from two screens, can be joined.
- `--anonymous` leaves out names, levels, chat and clock.

Example with `pip install pandas`:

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

Output for the invented hunt (30 minutes, Party Hunt panel open):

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

"Beside" is at most one tile away. A video does not show which player a monster attacks.

### Model training

`load.inputs` gives arrays with what was known at an instant, `load.labels` with what the player did next. What was not visible is masked.
Example: which spell the druid of the invented hunt casts.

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

Output: `right: 100%. Always the most common answer: 60% (n = 1,730)`. This druid follows a fixed rule.

- Split training and test by whole days or players. Instants of one hunt are nearly the same.
  [docs/TABLES.md](docs/TABLES.md) has code for many folders and a check of the split.
- `known` (output file) and `known_ms` (tables) are the time from which a row could be written ([docs/FORMAT.md](docs/FORMAT.md)). They do
  not count the layout and the names, which are learned from the whole video. `--layout` and `--vocabulary` give fixed ones.

### Installed client

If Tibia is installed, the program reads its list of creature names and the minimap that you explored. The map position needs this minimap.
Without the client, creature names are learned from the video. Nothing is copied, and this repository has no game files.

## Output

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7,
          "hp_conf": 0.93, "mana_conf": 0.82, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86},
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99}]}
{"type": "cast", "t": 13.0, "who": "Some Druid", "spell": "exevo gran mas frigo", "x": 0, "y": 0, "conf": 0.97}
{"type": "amount", "t": 13.5, "bar": 2, "slot": 5, "from": 864, "to": 863}
```

`x` and `y` are tiles from the own character. Every value has a confidence. A part that is not on the screen gives no record, and a value
that could not be read is `null`. All fields: [docs/FORMAT.md](docs/FORMAT.md).

## Accuracy

### Finding the parts of the screen

17 videos of 13 channels not used during development, 6 of them at 720p, checked by eye. The errors of the first run were used to correct
the program, so the last column is not an independent test.

| Part | First run: right / wrong place / missed / not in the video | Corrected: right / wrong / missed |
|---|---|---|
| Game window and 15 x 11 grid | 15/1/1/0 | 16/1/0 |
| Own health and mana | 16/0/1/0 | 17/0/0 |
| Minimap | 10/2/0/5 | 10/0/0 |
| Equipment | 13/1/3/0 | 13/2/2 |
| Party list | 10/0/1/6 | 10/0/1 |
| Battle list | 3/8/1/5 | 5/0/0 |
| Chat | 5/0/4/8 | 5/0/4 |
| Cooldown icons | 3/3/1/10 | 3/0/3 |

Action bars, first run: 22 of 27 found.

### Reading the values

Compared with separate reference data for four 1080p videos and one 720p video of 5-player hunts with large groups of monsters. Found is the
share of the true items that is in the output, right is the share of the output that is true.

| Item | Field | Accuracy at 1080p |
|---|---|---|
| Monsters: name, tile, health | `creatures` in `frame` | 71 to 78 % found, 81 to 92 % right. 720p: 33 % and 80 % |
| Players: the same | `creatures` in `frame` | party members: 95 to 100 % found, health with a median error of 1 point. 720p: 63 % and 4 points |
| Steps of monsters | `moved` in `creatures` | 71 % and 67 % right (2 videos) |
| Own health | `self` in `frame` | median error 0.2 to 1.1 points |
| Own position | `position` in `frame` | at most 1 tile wrong in 85 to 97 %, exact while standing in 95 to 98 %. 720p: 81 % at most 1 tile wrong |
| Party list: health and mana | `party_list` in `frame` | median difference from the bar over the player about 1 point, above 10 points in 5 to 11 % |
| Own spells | `cast` | 93 to 95 % found, 99 % right. 720p: 91 % and 99 % |
| Own attack spells: creatures in the area | `result` | number right in 58 %, at most 1 wrong in 86 % (1 video) |
| Heals: health before and after | `result` | median error 3 and 4 points (1 video) |
| Own attack turns | `turns`, from the tables | 94 % of 402 spells right. About 1 in 7 turns with `none` had a spell (1 video) |
| Healing, damage and balance per member | `member` | by eye: 79 of 79 given values right, 17 of 96 visible ones left out |

Own steps, visibility of spell words, floating numbers and jumps of the video: [docs/FORMAT.md](docs/FORMAT.md).

Not measured: own mana, healing turns, steps, spells and turns of other players, cooldowns (`groups`, `cooldown`), used items and counts
(`use`, `amount`), worn items (`equip`), chat and logs (`chat`, `log`, `message`), other panels (`panel`).

- Two of the 1080p videos were not used during development. For them only own position and own health are independent, because the creatures
  were measured again after a change.
- The monster values leave out guesses (`fill: past`, seen less than 1.6 s ago). With guesses: 78 to 84 % found, 77 to 90 % right.
- A later version, in 120 s of each 1080p video: 72 to 81 % of the monsters found, 84 to 95 % right.
- Crowded pictures of two other channels, counted by eye: 108 of 136 (79 %) and 127 of 151 (84 %) monsters with the right name.

### Speed

240 s of video, 2 frames per second, 4 processes: 182 to 225 s at 1080p, 291 s at 720p. This includes 1 to 2 minutes for the layout and the
names. Measured on the efficiency cores of a desktop processor, at low priority. The graphics card is not used.

`--fps 5` takes 2.1 times as long. In 70 s of one video it gave 74 spell texts instead of 65, and the order of walking and casting was
uncertain for 37 % of the spells instead of 66 %.

## Limits

- 720p: half of the creatures that are read at 1080p are missed, item counts are not available and names can have a wrong letter.
  Own position, health and spells work.
- A creature is missed when its health bar and most of its name are covered. Below 8 % health its name is sometimes not readable.
- Spells of other players are read only when the game shows their text.
- The game window can be missed or confused with another one when the character stands still in the whole range. Use a longer range or draw it
  by hand.
- Modified clients: equipment slots can be missed or confused with empty action slots (2 of 17 videos). With a wide map ("Map View" over the
  full side panel, 7 of 17 videos) there is no position. Mark the minimap as not on the screen.
- Names learned from the video can be cut or have wrong letters, and party members can be listed as monsters. Use `--me` and `--names`.
- Position needs a visible minimap and an explored area. With the minimap zoomed out, one map pixel is two or four tiles.
- Cooldown icons are often missed under overlays and below 1080p.
- At 720p, players outside the party have no name when the client list is used.
- Not read: health and mana shown only as arcs around the character, and which item is on an action bar slot.
- Only Latin letters. Tested only with the client with grey panels (version 13 and newer).

## Tests

```
pip install .[test]
pytest
```

The tests use artificial pictures and an invented hunt. With `pyarrow`, `pandas` and `scikit-learn` they also run the examples of this page.

## License

[MIT](LICENSE). Uses [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) and
[Pillow](https://python-pillow.org/) (MIT-CMU). ffmpeg and yt-dlp run as separate programs. Spell words and cooldowns are from the public
spell library of the game.

Tibia is a trademark of CipSoft GmbH. This project is not made, supported or approved by CipSoft. Videos belong to the people who made them:
ask before you publish data or pictures from them.
