# Tables of a hunt

`tibia-vod tables` turns the output file of the reader into nine tables. They open in pandas and in a spreadsheet, and they are made so that a
model can learn from them without looking into the future.

```
tibia-vod tables hunt.jsonl                                  # writes the folder hunt.tables
tibia-vod tables hunt.jsonl --csv --role "Some Player=knight"
tibia-vod tables druid.jsonl knight.jsonl --offset -12.5     # two screens of one hunt
tibia-vod tables hunt.jsonl --anonymous                      # writes hunt.shared, without names
```

The files are Parquet when `pyarrow` is installed (`pip install "tibia-vod-reader[tables]"`), else CSV. The content is the same.

* All times are whole milliseconds of the hunt. The first file gives the clock, `sources.offset_ms` moves the second one to it.
* A thing that was not read is null (an empty cell in CSV). It is never 0.
* People have the numbers 1 to 99, everything else starts at 1000. A number means the same one in all tables of the folder.
* `hunt.json` is written last. A folder without it is not complete.

## Silence

A missing row can mean three things. `coverage` says which one it is, for each person and each channel:

| `state` | Meaning | For a model |
|---|---|---|
| `read` | It was looked at. No row means that it did not happen | a true "nothing" |
| `not_seen` | The person was out of view or hidden, or the game was not on the screen | unknown |
| `not_read` | It was on the screen, but the reader failed | unknown |

Where `coverage` has no row, nobody can say, and that is unknown too.

`miss` is the share that the reader loses while the state is `read`. It is measured only with two screens of the same hunt: the screen of a player
himself is the truth for what the other screen shows of him. With one screen it is null, which means "not measured", not 0.

The spells of the player whose screen it is count as `read` in each picture of the game window. The spells of another player count as `read` when
the place over him was visible and three of his spells were already seen, or between two of his spells that are at most 3 seconds apart. The channels
of `use`, `amount`, `equip`, `target`, `attacker`, `number` and of the lines of the log have no coverage: do not read anything into their silence.
`result` and `in_area` are there for each spell of `cast` that attacks or heals, and `step` depends on `position`.

## `known_ms`

The reader sometimes uses a later picture: it fills the place of a creature that was hidden for a moment, or it accepts a name only when the second
picture shows it again. `known_ms` is the first instant at which a program that runs live could have had the row. An input at the instant `t`
may use only rows with `known_ms <= t`. A row that no live program could have has the value 2147483647.

An event has three times. It happened after `lo_ms` and not later than `hi_ms`. `t_ms` is the best single value. With 2 pictures per second the
interval is 500 ms wide, so an order of two events inside it is not known.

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

One row for each player who was read. `person` is a pseudonym. With `--people FILE` it is the same for the same player in all your hunts.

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

One row for each picture that was read, also when the game was not on the screen.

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

One row for each creature in each picture. The player of the screen is always in the middle (`dx` and `dy` are 0). Places of two pictures can be
compared only when `frames.segment` is the same.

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

Health and mana. When the reader gives a confidence for each of the two, they are two rows.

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

Things that happen at an instant.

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

What the silence means, as intervals. A picture speaks for the time since the picture before it, so a live program knows a state one picture later.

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

A creature of the log has only the name of its species, not a number: the log does not say which one it was.

`result` says what a `cast` or a rune did, with the same `actor`, `name`, `lo_ms` and `hi_ms`. It is made from other rows (`origin` = `derived`), so it is
known about a second after them. `value` is the count of creatures on the tiles of the spell, and `struck` in `detail` the count of those with a sign of a
hit. Both are explained in [FORMAT.md](FORMAT.md#result), with their errors: use `value` as the number of hits, and for a spell that jumps not more than `most`.
An empty `value` means "could not be told", not 0. `in_area` has one row for each of these creatures, with its health before and after and the sign: `by` is
`bar`, `number` or `gone`, and it is missing when there was no sign. `x` and `y` are the middle of the area (the caster or the target) in `result`, and the
tile of the creature in `in_area`. The tiles of an area are not in the tables. This gives them, as steps from its middle:

```python
from tibia_vod_reader.results import shape

print(shape('exevo tera hur', 'e'))                                  # name, side, and True when "wide" is in detail
```

`step` is a walk that was seen between two pictures, not older than `lo_ms`. The movement of the picture is taken out, so it is the walk of the creature
alone. `positions` has the same places. The walk of the player of the screen is in `frames`.

### `hunt.json`

| Key | Meaning |
|---|---|
| `format`, `version`, `tables` | version of the tables, rows and SHA-256 of each file |
| `hunt` | number of the hunt, made from the content of the output files |
| `people` | `hunt`: the pseudonyms count for this hunt only; `data set`: made with `--people` |
| `day`, `place`, `patch` | null. Fill them in yourself; they stay when the tables are written again |
| `party_size` | people of the party who were read; null when no party list and no Party Hunt panel was visible |
| `complete` | false when the reader was stopped before the end |
| `official` | what the output file says: the official game or not |
| `known_errors` | measured errors with their number of cases (with two screens) |
| `left_out` | records that have no place in the tables, counted |
| `may_share` | false. Only a person sets it to true |
| `private` | real names, file names and the start of the output file. Never show it |

## Arrays for training

This makes one file of arrays for each hunt folder. It needs only numpy.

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

`inputs` uses only rows that were already known at `t`, and only places that were seen (`obs` = `seen`). It gives these arrays, one row for each
instant, and `t` and `who` (the numbers of the others, in the order of your `team`, 0: nobody):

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
`attack_ok` is the mask. It is false where nobody could see the player, over a cut of the video, where the time of a spell crosses the border of the
window, and for a spell that is not in your list. `step` is the way in tiles, with its own mask `step_ok`. With `ahead` shorter than the time between
two pictures `labels` stops with an error, because then only the answer "nothing" could be sure.

### Train and test

Two neighbouring instants of a hunt are almost the same. A random split of rows gives a score that means nothing. Divide by day or by person:

1. Make all folders with the same `--people FILE`. This file has the real names, so keep it private.
2. Write a name for the day into `day` in each `hunt.json`. Any word is good, but hunts of the same day need the same one.
   Do not use the date when you want to show the hunt to others.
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

One row for each attack turn and each healing turn in the time in which the player was in the picture. `spell` has the words, the name of a rune, `none` or
`not known`.

* A turn is as long as the action blocks its group: 2 s for most attack spells and for runes, 4 s for the four `exevo gran mas` spells, 1 s for most heals
  and 2 s for the heals of knights (`data/spells.txt`). Time without an action is cut into turns of 2 s (attack) and 1 s (healing).
* `none` needs coverage `read` for the whole turn. Where the words could not be read, or a cut is inside, it is `not known`.
* A rune shows no words. For the player whose screen it is, the message "Using one of ..." gives the rune, and that is his turn. The runes of the other
  players are not visible, so for them `none` means "no words of a spell", not "he did nothing". When the message counts several uses at once, or names a
  rune that `data/areas.txt` does not have, the time in which they can lie is `not known`.
* `late_ms`: time between the end of the turn before and this action. NaN when a part of it could not be read.

How good it is, measured for the attack turns of the own character, a druid, in 30 minutes of one party hunt (1010p, 15 parts of 2 minutes). The truth is
the Server Log of another member. Of the 402 attack spells in the log, 94 % are a turn with the same words, and no turn had other words. In 14 of the 167
turns with `none` the log has a spell. That log has only 6 of 10 spells that were read, so the real number is higher: about 1 in 7. Healing turns, runes,
`late_ms` and the turns of other players were not measured.

## In pandas

The report of `tibia-vod analyse` answers some questions. The tables are for all others. Three examples, a few lines each:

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

For the invented hunt of the tests (30 minutes, with the Party Hunt panel open) this prints:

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

* *Beside* is a monster at most one tile away. Which player a monster attacks is not on the screen, so no table says it.
* The seconds are those in which both were read. Divide them by the seconds in which the player was read (`players.groupby('player').size() / 2`)
  before you compare two players.
* The panel gives what each member healed in total. Single heals are the `cast` rows of `events`, with the healed player in `target` when the words
  name him.
* `x` and `y` are tiles of the game map when `frames.place` is `map` or `carried`. With `local` only the differences inside one `segment` mean something,
  and `dx` and `dy` (tiles from the player of the screen) are always right.

## In a spreadsheet

Use `--csv`. Open one file for each sheet. The text is UTF-8, the separator is a comma and the decimal sign is a point. When your program uses a
decimal comma, import the file instead of a double click, and choose English for the numbers. A sheet of Excel holds 1,048,576 rows, and `positions` of
a long hunt can have more. `positions` can be joined to `frames` by `frame`, and to `entities` by `entity`.

## To show a hunt to others

`--anonymous` writes only what is on a list of allowed things: a new kind of data stays inside until somebody adds it to the list. It takes out names,
levels, points of health and mana (the percentages stay), the chat, the clock and the Skills panel. A creature keeps its name only when two of the
same name were in one picture and no person has a name like it, because a player can be taken for a monster. At the end the result is searched for the names of all people. When one is
found, nothing is written.

`tibia-vod tables FOLDER --anonymous` does the same with a folder. There somebody must first set `"may_share": true` in its `hunt.json`.

A pseudonym is not anonymity. Who was in the hunt can recognize it by the place, the spells and the time. Ask the other players before you show it.
The normal folder has the real names in `hunt.json` under `private`, in the chat lines of `events` and in some labels.

## Limits

* The tables are as good as the reading. [FORMAT.md](FORMAT.md) says how each field is made.
* Names of players and creatures, the icons and the layout of the client are learned from the whole video before the reading. `known_ms` does not
  count this. When it matters, read with fixed ones: `--layout` and `--vocabulary`.
* The totals of the Party Hunt panel have the end of their part as `known_ms`, because later readings decide which of them are wrong. Use them for
  questions about a hunt, not as an input of a model that acts at once.
* Floating numbers (`number`, only with `--numbers`) are experimental. Red ones (physical and death damage) are not read, so do not add them up.
* `known_ms` of an older output file is made from the second sighting. A newer file says it itself. In an older file the confidence of spell words
  also uses all pictures in which the words were visible.
* A tile of the minimap that is zoomed out can be wrong by a few tiles: see `place_err`. Two screens with different zoom do not give the same tile.
* The names of the log are matched with the names of the screen. In a small video a name can be wrong, and then the row has another species or no
  player. The words of the log stay in `detail` when nobody has this name.
* A creature that leaves the view and comes back gets a new number (`id_scope` = `track`).
* The vocation comes from the spells. A player who said none has no role: use `--role`.
* The offset of two screens is found from pictures in which both players see each other. Its error is in `sources.offset_err_ms`, and it is about half
  of the time between two pictures. It is null when they were not together often enough.
* What the screen of one player shows of another one is not complete. Do not count the spells of others without `coverage`.
