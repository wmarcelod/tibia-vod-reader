# Output format

One JSON object per line (JSON Lines, UTF-8). Every record has `type` and `t` (seconds in the video file). After the first
two kinds of record, the records of each part are sorted by time.

`conf` is a confidence from 0 to 1. It comes from how well the picture fits, it is not a probability. As a first filter,
drop records below 0.5. A value that could not be read is `null`, and a part of the screen that is not visible gives no
record at all. The reader does not fill holes with guesses.

**Silence is not zero.** When no spell text of another player was read for more than 3 s, he was not seen or not heard. It
does not mean that he cast nothing. The same is true for creatures: the reader does not find all of them, and one that is
missing in a frame can still be there. Count things per second in which they could be seen, not per second of video.
`tibia-vod analyse` does this: see [ANALYSIS.md](ANALYSIS.md). For tables that open in a spreadsheet, in pandas or for training, see
[TABLES.md](TABLES.md).

This is format 2 (reader 0.2.0). Changes since format 1 (reader 0.1.0):

* new in `frame`: `track`, `step`, `floor`, `repeated`, `cast_visible`, `self_why`, and `hp_conf` and `mana_conf` in `self`
* new in a row of `creatures`: `name_from`, `since`, `fill`, `single`, `moved`, `cast_visible`, `known`, and the kind `summon`. `name` can be `null`:
  a health bar without a readable name
* new in other records: `cast.t_before`, `known`, `meta.source`, `meta.official`, `meta.vocabulary`, `summary.conf`
* new records: `member`, `log`, `message`, `result`, `cut` and `clock`, and `number` with `--numbers`
* `chat.window`, and in the Input and Impact Analyser the lines by damage type. In the Impact Analyser the second `Total` and `All-Time High`
  are now called `Healing Total` and `Healing All-Time High`. `panel` has no more values without a label: the numbers under the names in
  Party Hunt are in `member`
* `t` is the time of the picture that is on the screen at this moment. Before, the picture was up to half a step later than `t` (a quarter of a
  second at 2 pictures per second)
* `hp` of a creature is the health that was read in this frame, and `null` when no bar was read (before: the last value that was
  known, and 100 at the start)
* rows of `creatures` that were left out before are written now. A program that reads format 1 must skip the rows with
  the name `null`, with `single` and with `fill: "past"` to get the same kind of rows as before.

Places in tiles are relative to the own character, who is always in the middle: `x` grows to the right (east), `y` grows
down (south). The game window shows `x` -7..7 and `y` -5..5.

| type | when | fields |
|---|---|---|
| `meta` | first line | `format`, `version`, `video` (file name, size, fps, bit rate, `source` with `address` and `start` when the video came from a web address), `fps` that was read, `start`, `end`, `source`, `official`, `vocabulary` (see below) |
| `layout` | start of each part with one screen layout | `end`, `me` (own character), `players`, `monsters`, `scale`, `blur`, `labels` (how the names over the creatures were read, see below), `available` (which parts of the screen were found) |
| `frame` | every frame that was read | `self`, `self_why`, `position`, `floor`, `track`, `step`, `repeated`, `cast_visible`, `creatures`, `groups`, `party_list`, `battle_list` (see below) |
| `cast` | a spell text appeared over a character | `t_before` (see below), `who`, `spell`, `x`, `y`, `seen` (number of frames with this text), `conf`, `known` |
| `result` | what an attack or healing spell, or an attack rune, did (see below) | `who`, `spell`, `target`, `dir`, `tiles`, `in_area`, `struck`, `damage`, `on`, `conf`, `known` |
| `cooldown` | a new icon appeared in the row of cooldown icons | `icon` (number of the picture), `left` (part of the time that is left), `spell` (words that always appear together with this icon, or `null`), `known` |
| `use` | the message "Using one of 95 ..." changed | `item`, `left` (items left before this use), `count` (uses since the last message that was read), `conf` |
| `amount` | the number on an action bar slot or on a worn item changed | `bar` and `slot` (place in the layout), or `worn`; `from`, `to`, `known`. Not in videos where a client pixel is smaller than 0.8 video pixels (720p of a full HD screen): the digits are lost there |
| `equip` | a worn item changed | `slot` (`necklace`, `ring`, `helmet`, ...), `from`, `to` (numbers of pictures), `empty_before`, `empty_after`, `known`. An item with a moving picture gives a few changes that are none before the reader knows it |
| `chat` | a new line appeared in the open chat tab | `time` (clock of the client, as text), `who`, `level`, `text`, `conf`; `who` and `level` are `null` for lines of the server log. `window` (1 = left, 2 = right) only when two chat windows stand side by side |
| `log` | the new chat line is a Server Log sentence with a meaning | `time`, `kind`, `who`, `by`, `value`, `unit`, `what`, `conf` (see below) |
| `message` | a sentence appeared in the status line (bottom edge of the game window, in the middle) | `text`, `kind` (`exhausted`, `not possible`, `other`), `conf` |
| `member` | Party Hunt panel: a value of a member changed, and at least every 10 s | `name`, `damage`, `healing`, `balance`, `conf`, `known` (see below) |
| `panel` | every 5 s, when the panel changed | `panel` (title), `values`: `[{label, value, conf}]` (see below) |
| `number` | a floating number of the game window: damage, healing, mana, experience. Experimental, only with `--numbers` (see below) | `at` (place of the text), `value`, `color`, `kind`, `seen` (number of pictures), `conf`, `known` |
| `gap` | the client was not visible (menu, other scene) | `end`, `reason`, `known` |
| `cut` | the video jumps to another moment | `after` (last frame before the jump; `t` is the first one after it), `conf`, `why`, `seconds`, `known` (see below) |
| `clock` | the minute of the clock in the chat changed | `client` (time of the client, `"17:02"`). Only with a readable chat, and `t` is the frame in which the line appeared |
| `summary` | last line; missing when the reader was stopped before the end | `records` (number of each type), `conf` (see below), `seconds` of work, `speed` (1 = real time) |

`meta.source` is `{platform, id, published, start_utc}`: `youtube`, `twitch`, `other` or `file`, the number of the video, the day when it
was published, and the time at second 0 of the file (only for the recording of a live stream). What is not known is `null`.
`meta.official` is `true` or `false` when the person said it (`--official yes`), else `null`: the reader can not see it.

`meta.vocabulary` says for `spells`, `creatures` (all names of the client), `players` and `monsters` (of this video) where the names came
`from` (`package`, `client`, `video`, `person`, `file`), how many `names` there are, and the start of a `sha256` of the sorted list. Two files
with the same hashes use the same names. To read many videos with one list use `--vocabulary FILE`: then nothing is learned from the
video. The file is JSON with `me`, `players` and `monsters`, or another output file.

`layout.me` is the name in the middle of the picture. The party list never shows the own character, so a name in this list is never `me`;
then the reader takes the one member of the Party Hunt panel who is not in the list, or `null`. `--me` sets the name.

`summary.conf` has `{n, p10, median}` for each kind of record or value with a `conf`: 10 % of the values are not above `p10`. Compare it
between videos before you put them together. Creatures that were filled in are not counted.

## `member`, `log`, `message` and `panel`

* `member`: the totals of one member since the panel was reset, from the Party Hunt panel, which is read every 2 s. A value that
  was not read is `null`: this happens more often for `balance`, because its colours are weak in a video. `conf` is the lowest
  confidence of the values in the record. `damage` and `healing` only grow, so a reading that does not fit to the readings
  before and after it is left out, and between two resets they never go down. When the panel is reset, they start again near
  zero. The panel is not read when a client pixel is smaller than 0.6 video pixels.
* `log`: what the sentence says. The text itself is in the `chat` record of the same time.

  | `kind` | sentence | `who` | `by` | `value`, `unit` | `what` |
  |---|---|---|---|---|---|
  | `hit` | "A loses 40 hitpoints due to an attack by B." | who loses | who attacks, or `null` | 40, `hp` or `mana` | note, such as `critical` or `damage reflection`, or `null` |
  | `heal` | "A was healed by B for 40 hitpoints." | who is healed | who heals, or `null` | 40, `hp` or `mana` | note, or `null` |
  | `mana` | "A gained 40 mana." | who gets it | `null` | 40, `mana` | note, or `null` |
  | `xp` | "A gained 40 experience points." | who gets it | `null` | 40, `xp` | note, or `null` |
  | `loot` | "Loot of a B: ..." | `null` | the creature | `null` | the items, as they were read; `nothing` when it was empty |
  | `use` | "Using one of 40 ..." | own character | `null` | 40 (items left before this use), no unit | the item |

  "You" is the own character (`me` in `layout`), or `You` when its name is not known. Names are the known names of players and
  creatures when they look alike, or the words as they were read. A sentence whose number was not readable gives no record. Only
  lines that are visible at the moment of a frame are read: in a fast log some lines pass between two frames.
* `message`: only the first time a sentence is seen. When the same sentence is shown again while it is still on the screen, this
  cannot be seen. Other sentences are not read.
* `panel`: the lines "label, value" of the panel. In the Input Analyser and the Impact Analyser there is also one value for each
  damage type (`Physical`, `Fire`, `Earth`, `Energy`, `Ice`, `Holy`, `Death`, `Life Drain`, `Mana Drain`, `Drowning`, `Agony`),
  found by the colour of its small picture, and in the Input Analyser the part of each creature in percent, with the name of the
  creature as label. In the videos of the tests the numbers of the Input Analyser also went down, so do not use them as totals of
  the hunt. In the Impact Analyser `Total` and `All-Time High` are the damage, and `Healing Total` and `Healing All-Time High` the healing.
  A `Balance` is negative when its text is orange; when the colour is not clear, the value is left out. A number that is not sure is
  left out too, so a label can be missing in one record and be there in the next. The list of killed monsters is not read.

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

* `self`: `null` when no health bar was found. The numbers can be `null` when only the bar is readable (`hp_pct`). `hp_conf` and
  `mana_conf` are the confidences of health and mana, and `conf` is the smaller one of the two.
* `self_why`: only when the number of health or mana is `null`. `not in this layout`: the client shows no bar, or a bar without a
  number. `covered`: nothing of the two bars is there; then `self` is `null`. `unreadable`: the bar is there, but not the number.
* `position`: needs the map files of your own client and a visible minimap. `error` is the size of one map pixel in tiles:
  the real tile is between `x` and `x + error - 1` (the same for `y`). Zoom in on the minimap to get 1.
  Without the map files only `z` is given, from the floor slider.
* `floor`: `true` when `z` is not the one that was read before. It needs the minimap. Without it no floor change is reported.
* `track`: own place in tiles, counted from the first frame of the part (`layout`), from the movement of the picture. It works
  without a map and in single tiles, but errors add up: a step that was missed or counted twice stays in all later frames. Use
  it for short ways, and together with `position` when there is one.
* `step`: own way in tiles since the frame before, from the movement of the floor in the picture. It is not a whole number while the
  character walks, and the sum of all steps is the way. `null`: the frame before does not show the game, or it is the same picture.
  It is measured without `track`, and it is better. Two videos with a map of 2 tiles for each pixel were read at 2 frames per second:
  steps with a `conf` of 0.5 or more were at most 1.6 tiles away from the map in 95 % (n = 694), and the way in `track` in 88 % (n = 766).
  A part of the rest is the map, which moves a little later than the picture. Do not use a `step` with a lower `conf`: a teleport,
  a staircase, a big spell and a run of more than 3 tiles between two frames can give one.
* `repeated`: `true` when the video shows the same picture as before: a frozen stream, or a client in which nothing happens.
* `creatures`: one row for each health bar that was seen, and for each creature that was there a moment ago. See [below](#creatures).
* `cast_visible`: could the words of a spell be read here? In the frame it is for the own character, in a row of `creatures` for that player.
  `false` when his label was not read, when something of the streamer (webcam, logo) covers the place, or when words of
  another player stand there. **Use it to tell "he cast nothing" from "nobody could see it".** Labels of creatures over the place do not
  count: words that had to be there were read in 233 of 236 cases without a label there, in 142 of 146 with a small overlap, and in 46 of 47 with
  more than 30 % of the place covered by one (two videos). Covered places are learned from the part of the video in which the character walks;
  without own steps they are not known.
  A client can be set to hide the words of other players. The reader does not see this option: when a file has no `cast` of any other player, their
  `cast_visible` says nothing.
* `groups`: active cooldown groups: `attack`, `healing`, `support`, then `group 4` to `group 10` by their place in the row.
* `party_list` and `battle_list`: once per second. Long names are cut by the client ("Rotten Man-m...").

## `creatures`

A health bar gives a creature, also when its name can not be read. In a crowd names cover each other, but bars do so much less.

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
| `id` | stays the same while the creature is followed, also when two of them cross. It is a new one after 1.6 s without a sighting. A player in `players` keeps one `id` for the whole part, because nobody else has the same name |
| `name` | `null` when no picture showed enough letters. Then only the bar is known |
| `name_from` | missing: the name was read. `part`: only a piece of the letters was visible, and no other name of this video fits as well. A small piece does not name a creature when another frame shows clear letters that fit no known name. `track`: it was not read in this frame, but in another frame with the same `id` |
| `kind` | `monster`, `player`, `summon` or `unknown`. A summon is known by its name only (`Knight Familiar`, `Druid Familiar` and so on); other summons have the kind `monster`. This was not tried on a video with a familiar yet. A creature without a name has the kind `player` when its bar is where the client draws the bars of players (a quarter of a tile higher and more to the left) |
| `x`, `y` | tiles from the own character. In a frame in which the creature walks it is the nearer tile |
| `hp` | percent, read in this frame, or `null`: the end of the bar is covered, or only the name was visible. For the last known value look at an earlier row with this `id` |
| `seen` | `false`: neither the bar nor the name was found in this frame, and the row has the last place. `since` is its age in seconds, `conf` is always 0.4 |
| `fill` | only with `seen: false`. `both`: the creature was seen again later. `past`: it was not, so nobody knows if it was still there. Such rows are written for 1.6 s |
| `single` | `true`: no second frame ever showed this creature: a wrong reading, or a creature that was there for a moment. Leave these rows out when you count. A player whose whole name was read never has it |
| `moved` | the creature is on another tile than when it was seen last: `from`, `to` and the time `t` of the last sighting. These are tiles of `track`, which do not move when the own character walks: `to` is `track` + (`x`, `y`). So the walking of the screen and of the creature are apart. With `position`, add `position` - `track` for the place on the map |
| `cast_visible` | only for a player with a name: could words over him be read here? See above |
| `known` | the time in the video from which the row could be written like this. `name` with `name_from: "track"`, `fill` and `single` can need a later frame. Missing: `t` |

Two frames that are half a second apart show at most a few steps, and a step that is taken back between them is not seen.

How often the `id` of a monster breaks, measured against an independent recording that has its own number for every monster: about 3 to 10 %
of the pairs. A pair is two sightings of the same monster less than 1.6 s apart. The rate depends on how a creature of the video
and one of the recording are matched: with all clear pairs it was 6.3 % (n = 479), 5.6 % (n = 556) and 8.5 % (n = 528) in three
parts, and when only exact tiles count it was 2 to 8 %. A monster that comes back into the picture after a longer time always gets a new
number. A member of the party has one number for the whole part, also after a long time out of the picture: no break in 956 pairs of five
clips.

### How the names were read

`labels` in the `layout` record says it for each part. `way`:

* `bars`: a sharp video. The health bars are looked for first, and the name over each bar is read then.
* `both`: a sharp video in which less than half of the sure bars got a name in the pictures that were used to learn the names. The names are
  looked for first too, and both results are joined.
* `names`: a video whose `blur` is more than 0.45. The bars are not clear enough there, so the names are looked for first.

`place` is where this client puts the letters: columns and rows from the usual place. `bars` is the number of bars that were compared to
find this out, and `named` the share of them with a clear name.

## `cast.t_before`

`t` is the first frame that shows the words. The cast happened between `t_before` and `t`: `t_before` is the last frame in which this player
had `cast_visible` and the words were not there. It is `null` when there was none in the last 3 s. The label of a player can be read
in one frame and missed in the next one, so `t - t_before` can be longer than the time between two frames.

## `cut`

| `why` | what was seen |
|---|---|
| `clock` | the clock in the chat jumped; `seconds` says how far. Conf 0.95 |
| `place` | the own place on the map is farther away than anybody walks, and the next frame is there too. Conf 0.6 or more. A teleport looks the same |
| `picture` | no own step explains the new picture |
| `creatures` | nearly none of the creatures is still there |

`picture` and `creatures` without the map and the clock give a `conf` below 0.5. They are only a hint: in a test with 99 jumps that were put into a real
video without its map, 62 % were found, and there was 1 false one in 240 frames. With the map 100 of 101 were found, and none was false in 780 frames.
When the chat finds a jump that already has a record, a second record with the same `t` and `why: ["clock"]` is written.
The clock was tested with made-up chat lines only, not yet with the chat of a real video.

## `number`: floating numbers

```json
{"type": "number", "t": 12.5, "at": [1.03, -3.21], "value": 1429, "color": "purple", "kind": "energy", "seen": 4, "conf": 0.86, "known": 13.81}
```

* This part is experimental and off without `--numbers`. The game window is read with 4 pictures per second. The pictures vote on each digit, and
  only what rises like a floating number is written. This keeps out the latency text, the counters beside players and spell text; a counter can still
  pass while the camera moves. A number that was seen in one picture only is left out.
* `t` is the first picture with the number. The hit was up to a quarter of a second before, or more when an effect covered the number at first.
* `at`: middle of the text at `t`, in tiles to the right of and below the middle of the game window. This is the place on the screen, not the tile of the
  creature: a number starts in the upper part of the tile and rises about a third of a tile, and a second number of the same tile stands right of the first.
* **Pure red (physical) and dark red (death) are not read.** A video keeps too little of these colours. Sums of `number` are too low: use the counters of the
  Party Hunt panel for sums, and `number` for single hits.
* `kind` comes from the colour only: `heal` (light red), `mana` (blue, won or lost), `xp` (white), `fire` (orange), `energy` (purple), `ice` (light blue),
  `earth` (green), `holy` (yellow), `unknown` (grey and others). A physical hit can have the colour of the blood of the creature, so a grey or green
  number can be physical too (not checked).
* Who made the hit is not on the screen, and the reader does not say which creature was hit.
* How good it is: 109 of 114 numbers from 11 channels were right (96 %), checked by eye on enlarged pictures. Two of the five others could not be
  confirmed. In a second check with 3 new pictures 32 of 36 were right, and none of 13 red numbers was read. Many numbers are missing where
  numbers cover each other, and most of all in videos where the game window is scaled down. The share that is found was not measured.

## `result`

One record for each `cast` of an attack or healing spell (the same `t`, `who` and `spell`), and one for each `use` of an attack rune (`spell` is then the
name of the rune). It is made from the other records, not from the pictures.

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

There are two answers, and they are not the same thing:

* `in_area`: creatures **on the tiles** of the spell. An area spell hits all of them, so this is the better count of hits. It misses creatures that the
  reader did not find.
* `struck`: creatures **with evidence**. `by` says which: their health bar fell between the last picture before the words and the picture with the words
  (`"bar"`), a number of the element of the spell began over them (`"number"`), or they had 50 % health or less right before the words and are in no
  picture from then until `known` (`"gone"`: the hit probably killed them). `"gone"` is the weakest of the three, because a creature that is only hidden for
  a second looks the same. A bar is about 27 pixels wide and one hit is often only one pixel of it, so a hit can be without evidence, and a bar can fall
  because of somebody else. `struck` is `null` when none of this could be read.

The other fields:

* `tiles`: area as `[x, y]` from the own character at `t`. `null` when it is not known, and for spells that jump from creature to creature. `outside`: how
  many of these tiles are not in the picture; creatures there are not counted.
* `dir`: `n`, `e`, `s` or `w` for waves, beams and other spells to the front, with its own confidence `dir_conf`. It is the side whose creatures explain best
  which bars fell. The last step is not used: players step back and turn before they cast. When no side is more likely than all others together, `dir` is
  `null`, and `in_area`, `struck` and `on` too, unless the same creatures are in the area on every side. So a wave never has `in_area` 0: nobody casts it at
  an empty floor, and when no creature was found on any side, the reader missed them.
* `target`: `id` of the creature in the middle of the area or of a strike, from the `target` records of the own character or, without them, the one that
  explains the bars best. For heals it is the name of the player. `null` when it cannot be told.
* `on`: the creatures in the area, those with evidence first, or `null` when `in_area` is. `hp0` and `hp1`: health in percent before and after, `null` when
  the bar was not read then. `value`: points of the number that began over it in this moment. The game takes about the same from all creatures of one kind,
  so a number that is more than 20 % away from the others of its kind is left out, unless it is a lower one over a creature that died. Players in the area of
  a heal also have a `name`; `id` is `null` for the own character. A bar whose name was not read counts when two pictures show it.
* `damage`: sum of the numbers over the creatures that the reader found, `null` when not every one of them has a number, and `null` for a spell that jumps
  when more creatures are in reach than it can hit.
* `shared`: another action of the same half second can have made this evidence, so do not count it twice. For attacks: an attack spell or rune of another
  player or the own one. For heals: another healing spell on the same player, or a mass heal over him; the same number then stands in both records. Nothing
  is divided up. Basic attacks, potions, and spells of players whose words are not on the screen are not known to the reader, so a missing `shared` is no
  proof.
* `most`: for spells that jump, the most creatures that they can hit. `in_area` counts all in reach, so the hits are at most the smaller one of the two.
* `wide`: the larger area that a perk of the Wheel of Destiny gives was used, because the bars on the additional tiles fell at the casts before.
* `known`: the record can be complete only at this time of the video: 1.1 s after the words (1.7 s when floating numbers are read), or later when the words
  themselves needed longer. Nothing that the reader learns after it is used, so a program that must not see the future can wait for this time.
* `conf`: confidence of the cast times the part of the creatures in `on` that is expected to be right. When less than half would be right, `target`, `dir`,
  `tiles`, `in_area`, `struck` and `on` are `null`.

Heals: `struck` counts the players whose health rose or who got a number. `hp0` and `hp1` come from the party list when it was read in that picture, else
from the health bar. Damage of the same half second is in the difference, so `hp1 - hp0` is not the healing.

Not here: basic attacks (nothing on the screen tells them from other damage), support spells, and the areas that `data/areas.txt` does not have (a record
is written, with `null`).

How good it is. Measured in 14 parts of 2 minutes of one party hunt (1010p video, own character a druid); 18 of the 28 minutes stand together, the
others are spread over the rest of the video. The truth is the Server Log of another member of the party, which has one line for each creature that was hit;
it can miss some that were far from him. Creatures of one kind often lose the same points in the same moment, so equal lines are counted as they are. `hit`
is the mean number of creatures that were hit. For `exevo fur tera` and `exevo fur frigo`, which jump, `in_area` is not more than `most`. In the 10 minutes
that were not looked at while the rules were made the result is the same: `in_area` right in 59 %, at most 1 wrong in 86 % (128 casts).

| own spells | casts | hit | `in_area`: mean, right, at most 1 wrong | `struck`: casts, mean, right, at most 1 wrong |
|---|---|---|---|---|
| all | 355 | 5.0 | 4.8, 58 %, 86 % | 349, 3.8, 34 %, 62 % |
| `exevo fur tera` | 179 | 5.3 | 5.3, 73 %, 94 % | 176, 4.4, 44 %, 70 % |
| `exevo tera hur` | 150 | 4.8 | 4.4, 41 %, 77 % | 150, 3.3, 23 %, 53 % |
| `exevo fur frigo` | 19 | 3.0 | 3.3, 53 %, 89 % | 17, 1.9, 29 %, 65 % |

* `in_area` is the better number of hits: right in 58 % of the casts and at most 1 wrong in 86 %. Compare it with a guess that is always the same: always 5
  is right in 12 % and at most 1 wrong in 64 %. For `exevo fur tera` always 6, its limit, is right in 66 % and at most 1 wrong in 78 % (535 of the
  835 casts in the whole log that hit somebody hit exactly 6).
* `struck` is too low: 3.8 of 5.0 hits. Without the creatures that count only because they were gone it is 3.4, right in 23 %, at most 1 wrong in 52 %.
* Between the picture before the words and the picture with the words, 82 % of the bars in the area fell (2,751 bars), and 30 % of the bars outside of it
  (1,087 bars): the party hits everything all the time. So a bar that fell is no proof of this spell. Of the creatures with 50 % health or less, 17 % in the
  area were gone after the words (1,193) and 12 % outside (217), so `"gone"` alone says little.
* `dir` was right in 109 of 111 waves for which the log shows the side clearly, wrong in 0 and `null` in 2. In 13 of 368 casts `in_area` was `null`.
* `conf` says how sure the choice of side and creature is. It knows nothing about creatures that the reader missed: of the creatures named with a `conf` of
  0.9 or more, together with those in the log, 82 % were in both (99 casts; spells that jump are not counted here).
* The words of the other four players were not on this screen. When their words were taken from the log, `in_area` was right in 39 % and at most 1 wrong in
  73 % of 1,323 casts (hit 5.5, `in_area` 5.6). With words read from a video this was not measured.
* Health of a healed member: half of the values before the heal were at most 1 point of percent wrong, 98 % at most 10 (248 values). A heal of the knight
  showed as a rise of 2 percent or more in 72 % of 538 heals; hits of the same moment hide the others.
* With floating numbers (380 seconds of the same video, 92 own casts in the log): 153 creatures got a `value`, and 119 of these values (78 %) are points of
  this cast. That is 25 % of its 472 hits: other numbers were not read, or the picture moved. In the 180 seconds that were not used to make the rules it is
  45 of 68 (66 %). Of the 23 others there 18 are points of another player, whose words were not on the screen: he hit the same creatures with the same
  element in the same second. `damage` was given in 6 casts and is the sum in the log in 3 of them, so do not add it up. For heals 47 of 267 healed players
  got a value; 30 of them have a line in the log, and 19 of these 30 are the same.
* Not measured: runes, spells that hit a single creature (3 casts only), mass heals, heals that two players share, other video sizes.

## What uses later pictures

A program that learns from these records must not see the future. **`known` is the time in the video from which the row could be written with
this content.** When it is missing, that is `t`. A program that acts at time T may use the rows with `known` <= T. Nothing that is known is changed or
taken back later. (`tests/test_future.py` cuts videos at random times and compares.)

* `cast`: needs a second frame with the words. `who`, `spell` and `conf` are those of that moment. Only `seen` counts the later frames too, so do not learn from it.
* `creatures`: `single`, `fill`, a name that was read only later (`name_from: "track"`; the `kind` comes with the name), and rows that wait for them.
  For a program that acts at once, take all rows, drop `single`, `fill` and `known`, and use no name of a row with `name_from: "track"` and a `known`.
  What is left depends only on this frame and earlier ones.
* `result`: everything in it. It is made at `known`, 1.1 s after the words (1.7 s with floating numbers), or later when the words were sure only later or
  another action of the same half second was. It uses nothing that is known after that.
* `cooldown`: `spell` is found from the whole part, so `known` is its end. The other fields are known at `t`.
* `number`: needs the pictures in which it rises, so `known` is about 1.1 to 1.6 s after `t`.
* `member`: all readings of the part decide which of them are wrong, so `known` is its end. `log`, `chat`, `message` and `panel` do not use later pictures.
* `amount` and `equip` need a second reading, `gap` ends with the first frame after it, and `cut` needs the next frame or the next lines of the chat.
* Learned from a whole part before it is read: the layout, the names of `layout`, the numbers of pictures in `equip` and `cooldown`, and the places that
  the streamer covers. They have no `known`. Use `--layout` and `--vocabulary` with fixed files when this matters.

## Spell table

`data/spells.txt` has one line for each spell, with tabs between the columns: words, cooldown in seconds, group (`attack`,
`healing` or `support`), cooldown of the group, vocations. For your own lines the first two columns are enough.

## Area table

`data/areas.txt` has the area of the attack spells, mass heals and attack runes as widths of rows of tiles; its first lines explain the columns, the sources
and what was checked. You can add lines.

## Layout file

`tibia-vod layout VIDEO` writes one entry for each part of the video:

```json
{"layouts": [{"version": 1, "video": {"width": 1920, "height": 1080}, "start": 0.0, "end": 600.0,
  "scale": {"x": 1.0, "y": 1.0, "blur": 0.1},
  "parts": {"game_window": {"found": true, "rect": [462.0, 24.0, 1464.0, 758.0], "confidence": 0.99},
            "minimap": {"found": false, "reason": "the map picture was not found"}}}]}
```

`rect` is `[left, top, right, bottom]` in video pixels; right and bottom are the first pixel outside. To correct a part,
use `tibia-vod fix` or the window, or change `rect` (and set `found` to `true`), then run `tibia-vod read VIDEO --layout FILE`.
A part that a person corrected has `by_hand: true`. The PNG picture beside the file
shows every part on a real frame. `scale` is the size of one client pixel in video pixels.
