# Output format

JSON Lines, UTF-8, format 2 (reader 0.2.0). Every record has `type` and `t` (seconds in the video file, the time of the picture on the
screen). After `meta` and `layout`, the records of each part are sorted by time.

- `conf`: confidence from 0 to 1, from how well the picture fits. It is not a probability. Records below 0.5 are weak.
- `null`: could not be read. A part of the screen that is not visible gives no record.
- A missing record does not mean that nothing happened: a player can be out of view, and not every creature is found. See `cast_visible`.
  [`tibia-vod analyse`](ANALYSIS.md) and [`tibia-vod tables`](TABLES.md) take this into account.
- Tiles are relative to the own character in the middle: `x` grows to the east, `y` to the south. The game window shows `x` -7..7 and `y` -5..5.

## Records

| type | when | fields |
|---|---|---|
| `meta` | first line | `format`, `version`, `video` (file name, size, fps, bit rate, `source` with `address` and `start` for a web address), `fps` that was read, `start`, `end`, `source`, `official`, `vocabulary` |
| `layout` | start of each part with one screen layout | `end`, `me` (own character), `players`, `monsters`, `scale`, `blur`, `labels`, `available` (parts of the screen that were found) |
| `frame` | every frame that was read | `self`, `self_why`, `position`, `floor`, `track`, `step`, `repeated`, `cast_visible`, `creatures`, `groups`, `party_list`, `battle_list` |
| `cast` | a spell text appeared over a character | `t_before`, `who`, `spell`, `x`, `y`, `seen` (frames with this text), `conf`, `known` |
| `result` | effect of an attack or healing spell or an attack rune | `who`, `spell`, `target`, `dir`, `tiles`, `in_area`, `struck`, `damage`, `on`, `conf`, `known` |
| `cooldown` | a new cooldown icon appeared | `icon` (number of the picture), `left` (part of the time that is left), `spell` (words that always appear with this icon, or `null`), `known` |
| `use` | the message "Using one of 95 ..." changed | `item`, `left` (items before this use), `count` (uses since the last message read), `conf` |
| `amount` | the number on an action bar slot or a worn item changed | `bar` and `slot` (place in the layout), or `worn`; `from`, `to`, `known`. Not when a client pixel is smaller than 0.8 video pixels (720p of a full HD screen) |
| `equip` | a worn item changed | `slot` (`necklace`, `ring`, `helmet`, ...), `from`, `to` (numbers of pictures), `empty_before`, `empty_after`, `known`. An animated item gives a few false changes at first |
| `chat` | new line in the open chat tab | `time` (client clock, text), `who`, `level` (both `null` for server log lines), `text`, `conf`; `window` (1 left, 2 right) only with two chat windows side by side |
| `log` | the chat line is a known Server Log sentence | `time`, `kind`, `who`, `by`, `value`, `unit`, `what`, `conf` |
| `message` | sentence in the status line (bottom of the game window) | `text`, `kind` (`exhausted`, `not possible`, `other`), `conf` |
| `member` | Party Hunt panel: a value of a member changed, and at least every 10 s | `name`, `damage`, `healing`, `balance`, `conf`, `known` |
| `panel` | every 5 s, when the panel changed | `panel` (title), `values`: `[{label, value, conf}]` |
| `number` | floating number: damage, healing, mana, experience. Experimental, only with `--numbers` | `at`, `value`, `color`, `kind`, `seen` (pictures), `conf`, `known` |
| `gap` | the client was not visible | `end`, `reason`, `known` |
| `cut` | the video jumps to another moment | `after` (last frame before the jump; `t` is the first one after it), `conf`, `why`, `seconds`, `known` |
| `clock` | the minute of the chat clock changed | `client` (`"17:02"`). `t` is the frame in which the line appeared |
| `summary` | last line; missing when the reader was stopped | `records` (number of each type), `conf`, `seconds` of work, `speed` (1 = real time) |

- `meta.source`: `{platform, id, published, start_utc}`. `platform` is `youtube`, `twitch`, `other` or `file`; `published` is a day; `start_utc` is the
  time at second 0, only for recordings of live streams. Unknown values are `null`.
- `meta.official`: `true` or `false` from `--official yes` or `no`, else `null`.
- `meta.vocabulary`: for `spells`, `creatures` (all names of the client), `players` and `monsters` (of this video), the origin of the names (`from`: `package`, `client`, `video`, `person`,
  `file`), their number (`names`) and the start of a `sha256` of the sorted list. With `--vocabulary FILE` nothing is learned from the video. The
  file is JSON with `me`, `players` and `monsters`, or another output file.
- `layout.me`: name in the middle of the picture. The party list never shows the own character; when the name is in this list, the one member
  of the Party Hunt panel who is not in it is taken, or `null`. `--me` sets the name.
- `summary.conf`: `{n, p10, median}` for each kind of record or value with a `conf`, without filled-in creatures.

## `member`, `log`, `message` and `panel`

`member`: totals since the panel was reset, read every 2 s. `conf` is the lowest one of the values. `balance` is `null` more often. `damage` and
`healing` never go down between two resets; readings that do not fit are left out. Not read when a client pixel is smaller than 0.6 video pixels.

`log`: the text is in the `chat` record with the same time.

| `kind` | sentence | `who` | `by` | `value`, `unit` | `what` |
|---|---|---|---|---|---|
| `hit` | "A loses 40 hitpoints due to an attack by B." | who loses | who attacks, or `null` | 40, `hp` or `mana` | note, such as `critical` or `damage reflection`, or `null` |
| `heal` | "A was healed by B for 40 hitpoints." | who is healed | who heals, or `null` | 40, `hp` or `mana` | note, or `null` |
| `mana` | "A gained 40 mana." | who gets it | `null` | 40, `mana` | note, or `null` |
| `xp` | "A gained 40 experience points." | who gets it | `null` | 40, `xp` | note, or `null` |
| `loot` | "Loot of a B: ..." | `null` | the creature | `null` | the items as read; `nothing` when empty |
| `use` | "Using one of 40 ..." | own character | `null` | 40 (items before this use), no unit | the item |

- "You" becomes the own character, or stays `You` when the name is not known. Names are matched with the known players and creatures; otherwise
  they are as read.
- A sentence without a readable number gives no record. In a fast log, lines that pass between two frames are lost.

`message`: only the first time a sentence is seen. A repetition while it is still on the screen is not detected.

`panel`:

- Input Analyser and Impact Analyser also have one value for each damage type (`Physical`, `Fire`, `Earth`, `Energy`, `Ice`, `Holy`, `Death`,
  `Life Drain`, `Mana Drain`, `Drowning`, `Agony`).
- Input Analyser: percentage of each creature, with its name as label. Its numbers can go down, so they are not totals of the hunt.
- Impact Analyser: `Total` and `All-Time High` are damage, `Healing Total` and `Healing All-Time High` are healing.
- `Balance` is negative when its text is orange. Values with an unclear colour or number are left out, so a label can be missing in one record.
- The list of killed monsters is not read.

## `frame`

```json
{"type": "frame", "t": 12.5,
 "self": {"hp": 7152, "hp_max": 7152, "hp_pct": 100.0, "mana": 39263, "mana_max": 40605, "mana_pct": 96.7,
          "hp_conf": 0.93, "mana_conf": 0.82, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86, "error": 2},
 "track": {"x": 14, "y": -6}, "step": {"dx": 1.0, "dy": 0.0, "conf": 0.97}, "cast_visible": true,
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99},
               {"id": 7, "name": "Cave Rat", "kind": "monster", "x": 3, "y": 0, "hp": null, "conf": 0.4, "seen": false, "since": 0.5,
                "fill": "both", "known": 13.0},
               {"id": 2, "name": "Some Knight", "kind": "player", "x": 1, "y": -2, "hp": 97, "conf": 0.95, "cast_visible": true}],
 "groups": ["attack", "healing"],
 "party_list": [{"name": "Some Knight", "hp": 99.2, "mana": 88.5, "conf": 0.99}],
 "battle_list": [{"name": "Stone Golem", "hp": 80.9, "conf": 0.99}]}
```

- `self`: `null` when no health bar was found. When only the bar is readable, `hp_pct` is given without the numbers. `hp_conf` and `mana_conf`:
  confidence of each; `conf` is the smaller one.
- `self_why`: when the number of health or mana is `null`. `not in this layout`: no bar, or a bar without a number. `covered`: nothing of the two
  bars is visible, and `self` is `null`. `unreadable`: the bar is there, but not the number.
- `position`: needs the map files of your client and a visible minimap. `error` is the size of a map pixel in tiles: the real tile is between
  `x` and `x + error - 1`, the same for `y`. Zoom in on the minimap to get 1. Without the map files only `z` is given.
- `floor`: `true` when `z` changed. Needs the minimap.
- `track`: own place in tiles since the start of the part (`layout`), from the movement of the picture. Errors add up.
- `step`: own way in tiles since the frame before, from the movement of the floor. Not whole while the character walks. `null`: the frame before
  does not show the game, or is the same picture. With a `conf` of 0.5 or more it was at most 1.6 tiles from the map in 95 % (n = 694), `track`
  in 88 % (n = 766), at 2 frames per second. A lower `conf` is not usable (teleport, staircase, big spell, run of more than 3 tiles).
- `repeated`: `true` when the picture is the same as before.
- `creatures`: one row for each health bar, and for each creature that was there a moment ago. See [below](#creatures).
- `cast_visible`: `true` when the words of a spell could be read here, in the frame for the own character and in a row of `creatures` for that
  player. `false` when the label was not read, an overlay (webcam, logo) covers the place, or words of another player stand there.
  - Labels of creatures over the place do not count: the words were read in 233 of 236 cases without a label, 142 of 146 with a small overlap and
    46 of 47 with more than 30 % covered.
  - Covered places are learned while the character walks; without own steps they are not known.
  - When the client hides the words of other players, their `cast_visible` says nothing. The file then has no `cast` of any other player.
- `groups`: active cooldown groups: `attack`, `healing`, `support`, then `group 4` to `group 10` by their place in the row.
- `party_list`, `battle_list`: once per second. The client cuts long names ("Rotten Man-m...").

## `creatures`

A health bar gives a row, also when the name can not be read.

```json
{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99,
 "moved": {"from": [15, -8], "to": [15, -9], "t": 12.0}}
{"id": 9, "name": "Cave Rat", "kind": "monster", "x": 2, "y": 0, "hp": 45, "conf": 0.3, "name_from": "track", "known": 13.0}
{"id": 11, "name": null, "kind": "unknown", "x": -4, "y": 2, "hp": 97, "conf": 0.3, "known": 14.11}
{"id": 7, "name": "Cave Rat", "kind": "monster", "x": 3, "y": 0, "hp": null, "conf": 0.4, "name_from": "track", "seen": false,
 "since": 0.5, "fill": "both", "known": 13.0}
```

| field | meaning |
|---|---|
| `id` | the same while the creature is followed; new after 1.6 s without a sighting. A player in `players` keeps one `id` for the whole part |
| `name` | `null` when no picture showed enough letters |
| `name_from` | missing: read in this frame. `part`: only a piece was visible, and no other name of this video fits as well. `track`: read in another frame with the same `id` |
| `kind` | `monster`, `player`, `summon` or `unknown`. Only familiars (`Knight Familiar`, `Druid Familiar`, ...) are `summon`, by name, not tested on a real video; other summons are `monster`. Without a name, `player` comes from the place of the bar |
| `x`, `y` | tiles from the own character; the nearer tile while the creature walks |
| `hp` | percent, read in this frame, or `null` when the end of the bar is covered or only the name was visible |
| `seen` | `false`: not found in this frame; the row has the last place. `since` is its age in seconds, `conf` is always 0.4 |
| `fill` | only with `seen: false`. `both`: seen again later. `past`: not seen again. Written for 1.6 s |
| `single` | `true`: no second frame showed this creature. Leave these rows out of counts. Never on a player whose whole name was read |
| `moved` | on another tile than at the last sighting: `from`, `to`, `t` (last sighting). Tiles of `track`: `to` is `track` + (`x`, `y`). Add `position` - `track` for the place on the map |
| `cast_visible` | only for a player with a name, see above |
| `known` | time from which the row could be written like this. Missing: `t` |

The `id` of a monster breaks in 3 to 10 % of the pairs of sightings less than 1.6 s apart (6.3 %, n = 479; 5.6 %, n = 556; 8.5 %, n = 528). A
monster that comes back after a longer time gets a new `id`. Party members: no break in 956 pairs.

### How the names were read

`labels` in the `layout` record:

- `way`: `bars` (sharp video: health bars first, then the name over each one), `both` (sharp video in which less than half of the sure bars got a
  name: names are also looked for first, and both results are joined) or `names` (`blur` above 0.45: names first).
- `place`: columns and rows from the usual place of the letters in this client.
- `bars`: number of bars that were compared to find `place`. `named`: share of them with a clear name.

## `cast.t_before`

The cast happened between `t_before` and `t`. `t` is the first frame with the words, and `t_before` the last frame in which this player had
`cast_visible` and no words. `null` when there was none in the last 3 s. `t - t_before` can be longer than the time between two frames.

## `cut`

| `why` | meaning |
|---|---|
| `clock` | the chat clock jumped; `seconds` says how far. `conf` 0.95 |
| `place` | the place on the map is farther away than anybody walks, in the next frame too. `conf` 0.6 or more. A teleport looks the same |
| `picture` | no own step explains the new picture |
| `creatures` | nearly none of the creatures is still there |

`picture` and `creatures` without the map and the clock give a `conf` below 0.5. Without the map, 62 % of 99 inserted jumps were found, with 1
false one in 240 frames; with the map 100 of 101, with none false in 780 frames. A jump that the chat confirms later gets a second record with the same `t` and
`why: ["clock"]`. The clock was tested only with invented chat lines.

## `number`: floating numbers

```json
{"type": "number", "t": 12.5, "at": [1.03, -3.21], "value": 1429, "color": "purple", "kind": "energy", "seen": 4, "conf": 0.86, "known": 13.81}
```

- The game window is read with 4 pictures per second. Numbers seen in one picture only are left out. A counter beside a player can pass while
  the camera moves.
- `t`: first picture with the number. The hit was up to a quarter of a second before, or more when an effect covered it.
- `at`: middle of the text at `t`, in tiles to the right of and below the middle of the game window. It is not the tile of the creature: a number
  starts in the upper part of the tile and rises about a third of a tile, and a second one stands to its right.
- `kind`, from the colour only: `heal` (light red), `mana` (blue, won or lost), `xp` (white), `fire` (orange), `energy` (purple), `ice` (light
  blue), `earth` (green), `holy` (yellow), `unknown` (grey and others). A physical hit can have the colour of the creature's blood (not checked).
- Pure red (physical) and dark red (death) are not read, so sums are too low. Use `member` for sums.
- The attacker and the creature that was hit are not given.
- Accuracy: 109 of 114 numbers from 11 channels were right (96 %), and 32 of 36 in a second check. Many are missing where numbers overlap or the
  game window is scaled down; the share that is found was not measured.

## `result`

One record for each `cast` of an attack or healing spell (same `t`, `who` and `spell`) and each `use` of an attack rune (`spell` is its name). It
is computed from the other records. There is none for basic attacks and support spells. Areas that are not in `data/areas.txt` give a record with
`null`.

```json
{"type": "result", "t": 12.5, "who": "Some Druid", "spell": "exevo tera hur", "target": null, "dir": "e", "dir_conf": 0.94,
 "tiles": [[1, 0], [2, 0], [3, -1], [3, 0], [3, 1], [4, -1], [4, 0], [4, 1], [5, -1], [5, 0], [5, 1]],
 "in_area": 4, "struck": 3, "damage": null, "conf": 0.9, "known": 13.6,
 "on": [{"id": 4, "x": 3, "y": 0, "hp0": 79, "hp1": 72, "value": null, "by": "bar"},
        {"id": 7, "x": 2, "y": 0, "hp0": 66, "hp1": 62, "value": null, "by": "bar", "shared": true},
        {"id": 8, "x": 3, "y": 1, "hp0": 12, "hp1": null, "value": null, "by": "gone"},
        {"id": 9, "x": 4, "y": 1, "hp0": 31, "hp1": 31, "value": null, "by": null}],
 "shared": true}
```

| field | meaning |
|---|---|
| `in_area` | creatures on the tiles of the spell. The better count of hits; misses creatures that were not found |
| `struck` | creatures with evidence of a hit (`by`). Too low: a small hit does not move the bar. `null` when nothing could be read |
| `tiles` | area as `[x, y]` from the own character at `t`. `null` when unknown, and for spells that jump between creatures |
| `outside` | number of these tiles outside of the picture; creatures there are not counted |
| `dir`, `dir_conf` | `n`, `e`, `s` or `w` for waves, beams and other spells to the front: the side that explains best which bars fell. When no side is more likely than the others together, `dir` is `null`, and also `in_area`, `struck` and `on` unless they are the same on every side. A wave never has `in_area` 0 |
| `target` | `id` of the creature in the middle of the area or of a strike; for heals the name of the player. `null` when unknown |
| `on` | creatures in the area, those with evidence first; `null` when `in_area` is. A bar without a name counts when two pictures show it |
| `on.id`, `on.name` | `name` only for players in the area of a heal; `id` is `null` for the own character |
| `on.hp0`, `on.hp1` | health in percent before and after, `null` when not read |
| `on.value` | points of the number over it. Left out when more than 20 % away from the others of its kind, except a lower one over a creature that died |
| `on.by` | `bar`: the bar fell between the last picture before the words and the picture with them. `number`: a number of the element of the spell began over it. `gone`: 50 % health or less before the words and in no picture until `known` (weak: it can be hidden). `null`: no evidence |
| `damage` | sum of the numbers. `null` when a creature has none, or when a spell that jumps has more creatures in reach than it can hit |
| `shared` | another action of the same half second can have made this evidence: another attack, or another heal on the same player. Basic attacks, potions and unseen spells are not known, so a missing `shared` is no proof |
| `most` | spells that jump: the most creatures that they can hit. `in_area` counts all in reach |
| `wide` | the larger area of a Wheel of Destiny perk was used, because bars on the additional tiles fell at the casts before |
| `known` | 1.1 s after the words (1.7 s with floating numbers), or later when the words needed longer |
| `conf` | confidence of the cast times the part of `on` that is expected to be right. Below half, `target`, `dir`, `tiles`, `in_area`, `struck` and `on` are `null` |

Heals: `struck` counts the players whose health rose or who got a number. `hp0` and `hp1` come from the party list, else from the health bar.
Damage of the same half second is included, so `hp1 - hp0` is not the healing.

### Accuracy of `result`

28 minutes of one party hunt (14 parts, 1010p, own character a druid), compared with the Server Log of another member. `hit`: mean number of
creatures that were hit. `in_area` is limited to `most`.

| own spells | casts | hit | `in_area`: mean, right, at most 1 wrong | `struck`: casts, mean, right, at most 1 wrong |
|---|---|---|---|---|
| all | 355 | 5.0 | 4.8, 58 %, 86 % | 349, 3.8, 34 %, 62 % |
| `exevo fur tera` | 179 | 5.3 | 5.3, 73 %, 94 % | 176, 4.4, 44 %, 70 % |
| `exevo tera hur` | 150 | 4.8 | 4.4, 41 %, 77 % | 150, 3.3, 23 %, 53 % |
| `exevo fur frigo` | 19 | 3.0 | 3.3, 53 %, 89 % | 17, 1.9, 29 %, 65 % |

- Parts that were not used to make the rules: `in_area` right in 59 %, at most 1 wrong in 86 % (128 casts).
- Constant guess for comparison: always 5 is right in 12 %, at most 1 wrong in 64 %. For `exevo fur tera`, always 6: 66 % and 78 %.
- Bars that fell: 82 % in the area (n = 2,751), 30 % outside (n = 1,087). `gone`: 17 % in the area (n = 1,193), 12 % outside (n = 217).
- `dir`: right in 109 of 111 waves, `null` in the other 2. `in_area` was `null` in 13 of 368 casts.
- `conf` does not include creatures that the reader missed. With 0.9 or more, 82 % of the creatures were both in the record and in the log (99 casts).
- Other players, with their words taken from the log: `in_area` right in 39 %, at most 1 wrong in 73 % (1,323 casts). Not measured with words read
  from the video.
- Health before a heal: median error 1 point of percent, 98 % at most 10 (n = 248). 72 % of 538 heals of the knight showed as a rise of 2 percent
  or more.
- `value`: 78 % of 153 are points of this cast, 25 % of its 472 hits; 66 % (45 of 68) in the part not used to make the rules. Most of the others are
  points of another player with the same element. Heals: 47 of 267 players got a value; 19 of the 30 with a line in the log are the same.
- `damage`: right in 3 of 6 casts. Do not add it up.
- Not measured: runes, spells on a single creature, mass heals, shared heals, other video sizes.

## What uses later pictures

`known` is the time in the video from which the row could be written with this content; missing: `t`. A program that acts at time T may use the
rows with `known` <= T. They are not changed later (`tests/test_future.py`).

| record | needs |
|---|---|
| `cast` | a second frame with the words. `seen` also counts later frames, so do not learn from it |
| `creatures` | later frames for `single`, `fill`, and `name` and `kind` with `name_from: "track"`. To act at once, take all rows, drop `single`, `fill` and `known`, and ignore names with `name_from: "track"` and a `known` |
| `result` | 1.1 s after the words (1.7 s with floating numbers), or more when these words or another action of the same half second were sure only later |
| `cooldown` | the whole part for `spell`, so `known` is its end. The other fields are known at `t` |
| `number` | the pictures in which it rises: 1.1 to 1.6 s after `t` |
| `member` | the whole part |
| `amount`, `equip` | a second reading |
| `gap` | the first frame after it |
| `cut` | the next frame, or the next lines of the chat |
| `log`, `chat`, `message`, `panel` | nothing |

Learned from a whole part before it is read, without `known`: the layout, the names of `layout`, the numbers of pictures in `equip` and
`cooldown`, and the places that the streamer covers. To avoid it, use fixed files with `--layout` and `--vocabulary`.

## Spell table

`data/spells.txt`, one spell per line, columns separated by tabs: words, cooldown in seconds, group (`attack`, `healing` or `support`), cooldown of
the group, vocations. The first two are enough for your own lines.

## Area table

`data/areas.txt`: area of the attack spells, mass heals and attack runes, as widths of rows of tiles. The columns, the sources and what was checked
are in its first lines. You can add lines.

## Layout file

`tibia-vod layout VIDEO` writes one entry for each part of the video, and a PNG that shows every part on a real frame:

```json
{"layouts": [{"version": 1, "video": {"width": 1920, "height": 1080}, "start": 0.0, "end": 600.0,
  "scale": {"x": 1.0, "y": 1.0, "blur": 0.1},
  "parts": {"game_window": {"found": true, "rect": [462.0, 24.0, 1464.0, 758.0], "confidence": 0.99},
            "minimap": {"found": false, "reason": "the map picture was not found"}}}]}
```

- `rect`: `[left, top, right, bottom]` in video pixels; right and bottom are the first pixel outside.
- `scale`: size of one client pixel in video pixels.
- `by_hand: true`: corrected by a person.

To correct a part, use `tibia-vod fix`, the window, or edit `rect` (and set `found` to `true`). Then run `tibia-vod read VIDEO --layout FILE`.

## Changes since format 1

Format 1 is reader 0.1.0.

- New in `frame`: `track`, `step`, `floor`, `repeated`, `cast_visible`, `self_why`; in `self`: `hp_conf`, `mana_conf`.
- New in `creatures`: `name_from`, `since`, `fill`, `single`, `moved`, `cast_visible`, `known`, the kind `summon`, and `name` can be `null`.
- New in other records: `cast.t_before`, `known`, `meta.source`, `meta.official`, `meta.vocabulary`, `summary.conf`, `chat.window`.
- New records: `member`, `log`, `message`, `result`, `cut`, `clock`, and `number` with `--numbers`.
- `panel`: lines by damage type in the Input and Impact Analyser. In the Impact Analyser the second `Total` and `All-Time High` are now
  `Healing Total` and `Healing All-Time High`. No more values without a label; the numbers under the names in Party Hunt are in `member`.
- `t` is the time of the picture on the screen. Before, the picture was up to half a step later than `t`.
- `hp` of a creature is the health read in this frame, or `null`. Before, it was the last known value, and 100 at the start.
- To get the rows of format 1, skip those with the name `null`, with `single` and with `fill: "past"`.
