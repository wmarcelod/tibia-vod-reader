# Tables of a hunt

`tibia-vod tables` writes an output file of the reader as nine tables.

```
tibia-vod tables hunt.jsonl                                  # writes the folder hunt.tables
tibia-vod tables hunt.jsonl --csv --role "Some Player=knight"
tibia-vod tables druid.jsonl knight.jsonl --offset -12.5     # two screens of one hunt
tibia-vod tables hunt.jsonl --anonymous                      # writes hunt.shared, without names
```

- Parquet when `pyarrow` is installed (`pip install "tibia-vod-reader[tables]"`), else CSV. Same content.
- Times are whole milliseconds of the hunt, on the clock of the first file. `sources.offset_ms` moves the second file to it.
- null (an empty cell in CSV): not read, never 0.
- Entity numbers: 1 to 99 for people, 1000 and up for the rest. The same number in all tables of the folder.
- `hunt.json` is written last. A folder without it is not complete.

## Missing rows

`coverage` gives the reason for each person and channel:

| `state` | Meaning | For a model |
|---|---|---|
| `read` | it was looked at; no row means that it did not happen | a true "nothing" |
| `not_seen` | out of view or hidden, or the game was not on the screen | unknown |
| `not_read` | on the screen, but the reader failed | unknown |

Without a row in `coverage` it is unknown too.

- `miss`: share that the reader loses while the state is `read`. It needs two screens of the hunt: a player's own screen is the truth for the other
  one. With one screen it is null, not measured.
- Spells of the player of the screen: `read` in each picture of the game window.
- Spells of another player: `read` when the place over the player was visible and three of their spells were already seen, or between two of their
  spells at most 3 seconds apart.
- No coverage: `use`, `amount`, `equip`, `target`, `attacker`, `number` and the lines of the log. A missing row there says nothing.
- `result` and `in_area` exist for each spell of `cast` that attacks or heals. `step` depends on `position`.

## `known_ms`

First instant at which a live program could have had the row. It is later than `t_ms` when the reader needed a later picture. An input at the
instant `t` may use only rows with `known_ms <= t`. 2147483647: no live program could have it.

An event happened after `lo_ms` and not later than `hi_ms`; `t_ms` is the best single value. With 2 pictures per second the interval is 500 ms
wide, and the order of two events inside it is not known.

## Tables

### `sources`

One row for each recording.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `source` | int16 |  |  | number of the recording inside this hunt |
| `kind` | str |  |  | video: read from a picture; game_log: lines of the game's Server Log and chat, when another program added them |
| `viewer` | int32 | entity | yes | whose screen it is |
| `t0_ms` | int32 | ms |  | first instant, hunt time |
| `t1_ms` | int32 | ms |  | last instant, hunt time |
| `step_ms` | int32 | ms | yes | nominal time between two readings; null when irregular |
| `offset_ms` | int32 | ms |  | hunt time = time in the source + offset |
| `offset_err_ms` | int32 | ms | yes | half width of the error of the offset |
| `delay_ms` | int32 | ms | yes | median time from the game event to its first record in this source, when it was measured |
| `made_by` | str |  |  | program and version |

### `people`

One row for each player who was read. With `--people FILE` the pseudonym is the same in all your hunts.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `entity` | int32 |  |  | 1 to 99; the same number in all tables of this hunt |
| `person` | str |  |  | pseudonym, the same person in all hunts of the data set |
| `role` | str |  | yes | knight, paladin, druid, sorcerer, monk |
| `level` | int32 | level | yes | at the start of the hunt |
| `party` | bool |  | yes | member of the party |
| `own_source` | int16 |  | yes | source that shows his own screen |

### `entities`

One row for each number, people included.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `entity` | int32 |  |  | 1 to 99 people, 1000 and up all others; a number is never used again in the hunt |
| `kind` | str |  |  | person, monster, summon (creature of a player), npc, unknown |
| `species` | str |  | yes | name of the creature |
| `id_scope` | str |  |  | creature: one number for the whole life; track: one number until it was lost, the same creature can come back with another one; sighting: one number for each picture, no identity |

### `frames`

One row for each picture that was read, also without the game on the screen.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `frame` | int32 |  |  | number of the reading |
| `source` | int16 |  |  |  |
| `t_ms` | int32 | ms |  | hunt time |
| `client` | bool |  |  | the game client was visible |
| `view` | bool |  |  | the game window was read: an empty list of creatures means none was found |
| `x` | int32 | tile | yes | place of the viewer |
| `y` | int32 | tile | yes |  |
| `z` | int16 | floor | yes |  |
| `place` | str |  | yes | map: read now; carried: last map place plus own steps; local: steps from the start of the segment |
| `place_err` | int16 | tile | yes | the true tile is in x..x+err, y..y+err |
| `segment` | int32 |  |  | places of two segments cannot be compared (gap, jump, floor) |

### `positions`

One row for each creature in each picture. The player of the screen has `dx` and `dy` 0. Places of two pictures can be compared only with the same
`frames.segment`.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `frame` | int32 |  |  | row of frames |
| `source` | int16 |  |  |  |
| `t_ms` | int32 | ms |  | hunt time of the picture |
| `entity` | int32 |  |  |  |
| `x` | int32 | tile | yes | in the system of frames.place |
| `y` | int32 | tile | yes |  |
| `z` | int16 | floor | yes |  |
| `dx` | int16 | tile | yes | from the viewer, east is positive |
| `dy` | int16 | tile | yes | from the viewer, south is positive |
| `hp_pct` | float32 | % | yes | health bar, null when it was not read |
| `facing` | str |  | yes | N, E, S, W |
| `obs` | str |  |  | seen: read in this frame; bridged: hidden here, filled in because it was seen again later; listed: only in a list, without a picture, can be old |
| `conf` | float32 | 0..1 | yes |  |
| `known_ms` | int32 | ms |  | first instant at which a program without the future could have this row |

### `vitals`

Health and mana, in two rows when each has its own confidence.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `t_ms` | int32 | ms |  |  |
| `source` | int16 |  |  |  |
| `entity` | int32 |  |  |  |
| `hp` | int32 | points | yes |  |
| `hp_max` | int32 | points | yes |  |
| `hp_pct` | float32 | % | yes |  |
| `mana` | int32 | points | yes |  |
| `mana_max` | int32 | points | yes |  |
| `mana_pct` | float32 | % | yes |  |
| `via` | str |  |  | own_bar, party_list, log |
| `conf` | float32 | 0..1 | yes |  |
| `known_ms` | int32 | ms |  |  |

### `events`

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `event` | int32 |  |  | number |
| `kind` | str |  |  | cast, cooldown, use, amount, equip, say, hit, heal, mana, xp, death, loot, number, target, attacker, cut, message, result, in_area, step ... |
| `t_ms` | int32 | ms |  | best estimate |
| `lo_ms` | int32 | ms |  | it happened after this instant |
| `hi_ms` | int32 | ms |  | and not later than this one |
| `known_ms` | int32 | ms |  | first instant at which a program without the future could have this row |
| `source` | int16 |  |  |  |
| `actor` | int32 | entity | yes | who did it; null: not read |
| `name` | str |  | yes | spell words, item, slot |
| `group` | str |  | yes | attack, healing, support |
| `target` | int32 | entity | yes |  |
| `value` | float64 |  | yes | amount: points, items, creatures |
| `x` | int32 | tile | yes |  |
| `y` | int32 | tile | yes |  |
| `origin` | str |  |  | observed, derived (made from other rows) |
| `conf` | float32 | 0..1 | yes |  |
| `detail` | str |  | yes | JSON object with the fields of this kind only |

### `counters`

Numbers and words of the panels, of the cooldown bar and of the battle list.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `t_ms` | int32 | ms |  |  |
| `source` | int16 |  |  |  |
| `panel` | str |  |  |  |
| `name` | str |  |  | label as on the screen; for the line of a member of Party Hunt: damage, healing, balance, with the member in entity |
| `entity` | int32 |  | yes | line of a player |
| `value` | float64 |  | yes |  |
| `text` | str |  | yes | when it is not a number |
| `conf` | float32 | 0..1 | yes |  |
| `known_ms` | int32 | ms |  |  |

### `coverage`

Intervals. A picture counts for the time since the picture before it, so a live program knows a state one picture later.

| Column | Type | Unit | Null | Meaning |
|---|---|---|---|---|
| `entity` | int32 |  | yes | null: the whole view |
| `channel` | str |  |  | position, monsters, hp, mana, attack, healing, support, cooldown, party hunt, ... |
| `source` | int16 |  |  |  |
| `t0_ms` | int32 | ms |  | the interval is t0 < t <= t1 |
| `t1_ms` | int32 | ms |  |  |
| `state` | str |  |  | read: no row means it did not happen (but see miss); not_seen: the source ran, this one was out of view or hidden; not_read: it was on the screen, the reader failed |
| `miss` | float32 | 0..1 | yes | share that the reader misses while the state is read, when it was measured |
| `known_ms` | int32 | ms | yes | null: known as it happens; a number: the state of the whole interval is known only then |

### Kinds of events

| `kind` | `actor` | `target` | `name` | `value` | Keys of `detail` |
|---|---|---|---|---|---|
| `cast` | who said the words | player named in the words | spell words | | `dx`, `dy`, `via` (`words` over the head, or `chat`) |
| `cooldown` | player of the screen | | spell, or `icon` and its number | | `icon`, `left` (seconds) |
| `use` | who used it | | item | how many | `left` (items before this use), `via` |
| `amount` | player of the screen | | bar and slot, or the worn slot | how many fewer | `from`, `to` |
| `equip` | player of the screen | | slot | | `from`, `to`, `empty_before`, `empty_after` |
| `say` | who said it | | | | `who`, `text`, `clock`, `level`, `window` |
| `hit` | who struck | who lost | | points | `actor_species`, `target_species`, `unit`, `clock`, `via` |
| `heal` | who healed | who was healed | | points | the same |
| `mana`, `xp` | who gave it | who got it | | points | the same |
| `loot` | | creature | items | | the same |
| `number` | | | kind of the number | the number | `right`, `down` (tiles from the middle of the game window to the text), `color`, `seen` (pictures) |
| `target` | player of the screen | marked creature | | | `via`, `none` (true: nothing is marked) |
| `attacker` | creature that attacks | player of the screen | | | `none` |
| `message` | player of the screen | | kind of the message | | `text` |
| `cut` | | | | | `why` |
| `result` | who cast the spell or used the rune | creature in the middle of the area, or the healed player | spell words or rune | creatures (for a heal: players) in the area | `dx`, `dy`, `dir`, `dir_conf`, `struck`, `damage`, `most`, `outside`, `wide`, `shared` |
| `in_area` | the same | one creature or player in the area | the same | points of the number over it | `dx`, `dy`, `hp0`, `hp1`, `by`, `shared` |
| `step` | creature or player that walked | | | | `dx`, `dy` (tiles from the last place to this one) |

- Creatures of the log have only a species, not a number.
- `result` is derived from other rows and known about a second after them. It has the `actor`, `name`, `lo_ms` and `hi_ms` of its `cast` or rune.
  `value` is the number of creatures on the tiles of the spell (use it as the number of hits, at most `most` for a spell that jumps), and `struck`
  the number of those with a sign of a hit. Empty `value`: unknown, not 0. `x`, `y`: middle of the area. Errors: [FORMAT.md](FORMAT.md#result).
- `in_area` has one row for each of these creatures, with its tile and its health before and after. `by` is `bar`, `number` or `gone`, and is missing
  without a sign.
- `step` is the walk of a creature between two pictures, not older than `lo_ms`, without the movement of the screen. The walk of the player of the
  screen is in `frames`.

The tiles of an area are not in the tables. This gives them, as steps from its middle:

```python
from tibia_vod_reader.results import shape

print(shape('exevo tera hur', 'e'))                                  # name, side, and True when "wide" is in detail
```

### `hunt.json`

| Key | Meaning |
|---|---|
| `format`, `version`, `tables` | version of the tables, rows and SHA-256 of each file |
| `hunt` | number of the hunt, made from the content of the output files |
| `people` | `hunt`: pseudonyms of this hunt only; `data set`: made with `--people` |
| `day`, `place`, `patch` | null; fill them in yourself. They stay when the tables are written again |
| `party_size` | party members who were read; null without a party list or Party Hunt panel |
| `complete` | false when the reader was stopped before the end |
| `official` | from the output file: the official game or not |
| `known_errors` | measured errors with their number of cases (with two screens) |
| `left_out` | number of records that have no place in the tables |
| `may_share` | false; only a person sets it to true |
| `private` | real names, file names and the start of the output file. Do not publish |

## Arrays for training

One file of arrays for each hunt folder. Needs only numpy.

```python
import glob

import numpy as np

from tibia_vod_reader.tables import load
from tibia_vod_reader.tables.schema import ROLES

SPELLS = ['exevo ulus tera', 'exevo fur tera', 'exevo tera hur', 'exori frigo', 'exura sio', 'exura vita']
AHEAD = 1000                                                         # ms

for folder in sorted(glob.glob('hunts/*/')):
    h = load.Hunt(folder)
    me = h.who('druid')
    team = [next((e for e in h.people if h.role[e] == r and e != me), 0) for r in ROLES]
    source = h.of('sources', source=h.source(me))
    at = np.arange(source['t0_ms'][0], source['t1_ms'][0] - AHEAD, 500)
    X = load.inputs(h, at, me, SPELLS, team)
    Y = load.labels(h, at, me, AHEAD, SPELLS)
    good = Y['attack_ok'] & (X['me'][:, 1] > 0)
    np.savez_compressed(folder.rstrip('/\\') + '.npz', x_monsters=X['monsters'][good], x_people=X['people'][good], x_since=X['since'][good],
                        y_attack=Y['attack'][good])
```

`inputs` uses only rows that were known at `t`, and only places with `obs` = `seen`. One row for each instant. `t` and `who` (numbers of the
others in the order of `team`, 0: nobody) are also in the result.

| Array | Columns | Meaning |
|---|---|---|
| `me` | age, mask | how old the last own place is, in seconds |
| `people` | dx, dy, health %, age, mask | one line for each number in `who`; tiles from `me`; health -1: not read |
| `monsters` | dx, dy, health %, age, mask | the nearest 40, nearest first |
| `count` | | all monsters around `me`, also those beyond the 40 |
| `others` | | creatures that are no monster and no person, or that were not read |
| `view` | | the game window was read in the last picture before `t` |
| `own` | health %, mask, mana %, mask | bars of the player of the screen |
| `list` | health %, mask | party list, one line for each number in `who` |
| `since` | | seconds since the last use of each spell, at most 60 |
| `history` | | seconds without a hole before `t`, at most 60; `since` is sure only up to this value |

`labels` gives for each group (`attack`, `healing`) the first spell in `(t, t + ahead]`: 0 for nothing, 1 for the first of your list, and so on.

- `attack_ok`: mask. False where the player could not be seen, over a cut, where the time of a spell crosses the border of the window, and for a
  spell that is not in the list.
- `step`: way in tiles, with the mask `step_ok`.
- `ahead` shorter than the time between two pictures is an error.

### Train and test

Neighbouring instants are almost the same, so split by day or by person, not by row.

1. Make all folders with the same `--people FILE`. It has the real names; keep it private.
2. Write a name for the day into `day` in each `hunt.json`, the same for hunts of one day. Do not use the date if the hunt will be published.
3. Write a CSV file with the columns `hunt,role,side`. `side` is `train`, `validation` or `test`. An empty `role` means all roles.

```python
from tibia_vod_reader.tables import check, load

rows = check.read_splits('splits.csv')
hunts = {name: load.Hunt('hunts/' + name) for name in {r['hunt'] for r in rows}}
for note in check.splits(hunts, rows, protocol='new_day'):
    print(note)
```

It stops when a day is on two sides, when a hunt is there twice, and with `protocol='new_person'` when a person of the test is also in the training.
`check.folder(path)` checks one folder: numbers, times, states, and that no file was changed after it was written.

## Turns

```python
from tibia_vod_reader.tables import load
from tibia_vod_reader.tables.turns import turns

h = load.Hunt('hunt.tables')
t = turns(h, 1)                      # person 1: columns group, t0_ms, t1_ms, spell, late_ms
```

One row for each attack turn and each healing turn while the player was in the picture.

- `spell`: the words, the name of a rune, `none` or `not known`.
- Length: 2 s for most attack spells and runes, 4 s for the four `exevo gran mas` spells, 1 s for most heals, 2 s for the heals of knights
  (`data/spells.txt`). Time without an action is cut into turns of 2 s (attack) and 1 s (healing).
- `none` needs coverage `read` for the whole turn. Otherwise, or with a cut inside, it is `not known`.
- Runes come from the message "Using one of ...", only for the player of the screen. For the others `none` means "no words of a spell". When the
  message counts several uses at once, or the rune is not in `data/areas.txt`, the time is `not known`.
- `late_ms`: time between the end of the turn before and this action. NaN when a part of it could not be read.

Accuracy, attack turns of the own character (druid), 30 minutes of one party hunt at 1010p, compared with the Server Log of another member: 94 % of
402 attack spells are a turn with the same words, and no turn had other words. About 1 in 7 turns with `none` had a spell (14 of 167 in a log that has
6 of 10 spells). Healing turns, runes, `late_ms` and other players were not measured.

## In pandas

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

Output for the invented hunt of the tests (30 minutes, with the Party Hunt panel open):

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

- Beside: at most one tile away. Which player a monster attacks is not known.
- The seconds are those in which both were read. To compare players, divide by the seconds in which each one was read
  (`players.groupby('player').size() / 2`).
- The panel has the total healing of each member. Single heals are the `cast` rows of `events`, with the healed player in `target` when the words
  name one.
- `x` and `y` are tiles of the game map when `frames.place` is `map` or `carried`. With `local` only differences inside one `segment` are valid.
  `dx` and `dy` are always valid.

## In a spreadsheet

Use `--csv`: UTF-8, comma as separator, point as decimal sign. In a program with a decimal comma, import the file and choose English for the numbers.
Excel holds 1,048,576 rows per sheet; `positions` of a long hunt can have more. Join `positions` to `frames` by `frame` and to `entities` by
`entity`.

## Sharing a hunt

`--anonymous` writes only data from a fixed list. It removes names, levels, points of health and mana (percentages stay), the chat, the clock and
the Skills panel. A creature keeps its name only when two of the same name were in one picture and no person has a similar name. Nothing is
written when the name of a person is found in the result.

`tibia-vod tables FOLDER --anonymous` does the same with a folder, after `"may_share": true` is set in its `hunt.json`.

People can still be recognized by the place, the spells and the time. The normal folder has real names in `hunt.json` (`private`), in the chat lines
of `events` and in some labels.

## Limits

- Errors of the reading stay in the tables. See [FORMAT.md](FORMAT.md).
- Names, icons and the layout of the client are learned from the whole video, and `known_ms` does not count this. To avoid it, read with
  `--layout` and `--vocabulary`.
- Totals of the Party Hunt panel have the end of their part as `known_ms`, so they are no input for a model that acts at once.
- `number` (only with `--numbers`) is experimental, and red ones (physical and death damage) are not read. Do not add them up.
- In output files of older readers `known_ms` comes from the second sighting, and the confidence of spell words uses all pictures with the words.
- With the minimap zoomed out a place can be wrong by a few tiles (`place_err`). Two screens with different zoom do not give the same tile.
- Names of the log are matched with those of the screen. In a small video a row can have a wrong species or no player; the words of the log are then in
  `detail`.
- A creature that leaves the view and comes back gets a new number (`id_scope` = `track`).
- The vocation comes from the spells. For a player without spells use `--role`.
- The offset of two screens comes from pictures in which both players see each other. Its error (`sources.offset_err_ms`) is about half of the time
  between two pictures, or null when they were not together often enough.
- One screen does not show all spells of another player. Do not count them without `coverage`.
