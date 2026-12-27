# Analysis of a reading

`tibia-vod analyse` computes the numbers of a hunt from an output file of `tibia-vod run`. It does not need the video or OpenCV.
With the page, a reading of 30 minutes takes about 4 s and one of 3 hours about 11 s.

```
tibia-vod analyse my_hunt.jsonl                                 # text on the screen
tibia-vod analyse my_hunt.jsonl --html my_hunt.report.html      # a page with charts, for the browser
tibia-vod analyse my_hunt.jsonl --json my_hunt.numbers.json     # all numbers, for other programs
tibia-vod analyse monday.jsonl friday.jsonl --html both.html    # comparison, one column for each file
```

| Option | Meaning |
|---|---|
| `--html FILE`, `--json FILE` | page or numbers instead of the text; can be combined. An input file is refused as output. If the write fails, the old file stays |
| `--leader NAME` | player that the party follows: a name, or a vocation such as `knight` |
| `--anonymous` | roles instead of names of players and files (`knight`, `druid 2`, `player 3`, `reading 1`) |
| `--start`, `--end` | part of the video, for example `--start 1:18:00` |
| `--only casts,xp` | only these sections |
| `--lang en`, `--lang pt` | default: language of the system |

In the window, **Analyse** uses the result file and range in the fields, writes `NAME.report.html` beside the file and opens it. Without a
result file it asks for one; several files are compared.

The page is one file without scripts or network requests. It contains the names of the players unless `--anonymous` is
used. The values of a moment appear with the mouse over the timeline.

### Anonymous output

- Players are numbered in each reading: `player 1` can be another person in the next one.
- A monster keeps its name only if two monsters with this name were read in one picture (filled-in places do not count), because a player can
  be read as a monster. The others are `other 1`, `other 2`.
- Words that are no known spell are `other`.

### Comparison

- `*`: the number depends on how often the leader was on the screen, and this share differs by more than 15 points or only some of the videos
  are small.
- A note appears when the filmed characters have different vocations.
- Readings with fewer than 3 laps have no lap.

## Rules for all numbers

- `null`: not measured, never 0. A section that could not be measured has `measured: false` and a note with the reason.
- `n`: sample size.
- Holes in the video (`gap`) do not count as time, and nothing is measured across them.
- Records with a confidence below 0.5 are not used. Health and mana have their own (`hp_conf`, `mana_conf`).
- Without the last record (`summary`), `complete` is `false` and the numbers go up to the last picture. A last line that was cut is ignored.
- Units: seconds, percent for health and mana, shares from 0 to 1, tiles (a diagonal step is 1), rates per hour.
- Distributions: `{n, median, q1, q3}` (middle half) or `{n, median, p10, p90}` (8 of 10 values). Times are interpolated inside the step between
  pictures (0.5 s). Numbers of monsters are whole.
- Intervals between spells also have `of`, the number of all intervals. Intervals of another player with more than 3 s of silence are not used;
  there is no median when less than half can be used. An interval up to one picture shorter than the game allows counts as the shortest
  possible one.

## Vocation and leader

Vocation: at least 3 spells that only one vocation has, with 80 % agreement. Otherwise unknown.

Leader: `--leader`, else the knight, else the player with 60 % or more of the heals with a name (at least 10), else the party member that is
seen most. `coverage.leader_how` has the rule: `option`, `knight`, `healed`, `seen` or `alone`. A guess gives a warning.

## JSON

One input gives one object. Several give `{"analysis": 1, "readings": [...]}`. The keys do not change while `analysis` is 1.

Top level: `analysis`, `file` (without the folder), `me` (own character), `leader`, `vocations` (name to vocation), `seconds` (without holes),
`camera` (`leader_seen`, `small_video`) and one object for each section. Each section has `measured` and `notes` (`[{code, value}]`); the
sentence for a code is `note_CODE` in `analysis/texts.py`.

`NAME` is a player, or the role with `--anonymous`. Records that an older reader did not write are "not measured".

### `coverage`: what the reading covers

- `format`, `fps`, `start`, `end`, `complete`, `minutes`, `holes` (`n`, `minutes`), `frames`, `layouts`, `leader`, `leader_how`
- `own_place`, `own_health`: share of the pictures in which they were read. `health_unsure`: share with a health of too low confidence
- `on_map`: places are map tiles. `chat`: spells were also read in the chat
- `leader_seen`: share of the time on the screen
- `monsters_in_view`
- `players.NAME`: `vocation`, `own`, `on_screen`, `heard`, `casts`

Warnings: `small_video` (many monsters are missed), `leader_hidden` (on the screen less than 60 % of the time; stops and distances come from a
part of the hunt), `others_silent`.

### `casts`: spells per player

A spell text and a chat line with the same words within 1.5 s are one cast. `players.NAME`:

- `vocation`, `own`, `n`, `heard_share`
- `groups`: casts by group (`attack`, `healing`, `support`, `other`)
- `attack_interval`: seconds between attack spells, without breaks longer than 10 s
- `attack_turns_used`: share of the possible turns of 2 s
- `too_fast`: intervals that the game does not allow (wrong readings)
- `spells.WORDS`: `n`, `group`, `low`, `high`
- `minutes_long`, `minutes_short`: time of the two estimates

`low` and `high` are casts per hour, equal for the own spells. For other players one estimate counts silence of up to 8 s as time without a cast,
and the other uses only stretches without a silence of more than 3 s. `low` is the smaller one. They are not strict limits.

### `choice`: which spell when

For players with 40 or more attack spells. `players.NAME`: `vocation`, `n`, `counted` (casts whose surroundings were in view),

- `within_3`, `beside`: share of each attack spell by the number of monsters within 3 tiles and at 1 tile. Groups with fewer than 15 casts are
  left out.
- `slow_spells.WORDS`, cooldowns of 6 s or more: `n`, `cooldown` (`seconds` used, `table`, `observed`), `ready_before_cast` (seconds), `low`,
  `high`, `possible_per_hour`. A shorter cooldown than the table is used when it is usual in the video. `possible_per_hour` is `null` when more
  casts were seen than the cooldown allows.
- `priority`: attack spells as a list, "always cast the first one that is ready", ordered by local search to explain the most casts. `order`,
  `unclear` (neighbours whose order can be chance, `=` in the text), `n`, `hit_rate` (on the half of the video that did not make the list),
  `most_common` (rate of always naming the most common spell). When the two rates are close, the list explains nothing.

### `heals`

`list`, for spells with 5 or more casts: `healer`, `spell`, `target` (`null`: the healer), `n`, `low`, `high` (as in `casts`), `interval`, `hp`
(health of the target before the cast), `below` (share of the casts with the target below 95, 80 and 60 %), `full_share` (95 % or more).

The health is from the last picture without the words, at most 1 s old. For another player it is from the party list or the bar over the player,
whichever is newer. Casts without such a picture, or read only in the chat, have none, so `hp.n` can be smaller than `n`.

### `members`: healing and damage by the Party Hunt panel

- `players.NAME.healing`, `players.NAME.damage`: a growth (see [`xp`](#xp)) with `per_second`, `share` (part of the party) and `minutes` (points per
  second in every whole minute: `n`, `median`, `p10`, `p90`). `null` with fewer than 4 good readings.
- `together`: `members` and `seconds` of the time in which all lines were read. The shares are from this time and need 60 s of it.

Healing is the points that arrived; a heal on a full target gives none. The parts before and after a reset of the panel are added; what came
between the last reading and the reset is lost. The balance is not used.

### `life`: own health and mana

- `health`: `n`, `median`, `p05`, `min`, `min_t` (its time), `min_points` of `full_points`, `below` (share of the time below 70, 50 and 30 %)
- `loss`: percent of the full health, `per_second`, in how many `seconds`. `loss_by_monsters_beside`: the same by monsters at 1 tile
- `largest_loss` within 1, 2 and 5 s: `loss`, `t` (its end)
- `mana`
- `damage`, from the total of the Input Analyser: `points_per_second`, `per_second` (percent of the full health), `n`, `seconds`. `null` when the
  panel was not open
- `reaction`: seconds to the next own heal `after_loss` (15 % or more in one step) and from `any_moment`. When both are the same, the heals do
  not follow the losses

A heal and a hit between two pictures cancel out, so the true loss is higher than `loss`.

A health number without its maximum is used only when the bar agrees within 10 points; otherwise the bar counts. A bar that is 40 points lower
for one picture only is left out, unless the health number or the skills window confirms it.

### `party_health`: health of all members

`players.NAME`: `source` (`own`; `party_list`; `bar`: over the player, when not in the list), `n`, `median`, `below` (share of the readings below
50, 30 and 20 %), `low` (moments below 20 %: `n`, `one_picture`, `left_out`, `list` with `t`, `end`, `seconds`, `lowest`, `pictures`).

- The party list is read once per second; shorter moments can be missed.
- `one_picture`: seen in one picture only, can be a wrong reading.
- `left_out`: the bar over the player showed more than 40 % in the same picture.
- A name that stands twice in the list with two healths has no value.
- In small videos the list has many wrong lines.

### `supplies`

- `items.NAME`, from the message "Using one of ...": `n` (changes read), `used`, `per_hour`.
- `slots`, from the numbers on the action bars: `slots` (bar/slot), `n`, `used`, `per_hour`. The item is not known. Slots with the same number at
  the same time are one item. A number that grows is a refill and does not count.
- `panels.PANEL.LABEL`: loot and supplies of the open panels, as a growth. The balance is loot minus supplies; the one shown by the client is not
  used.

### `xp`

- `gain.PANEL.LABEL`: growth of the XP counters.
- `shown.PANEL.LABEL`: XP per hour shown by the client: `n`, `median`, `first`, `last`.

A growth is the last reading minus the first one, divided by the time between them: `per_hour`, `grown` in `seconds`, `n`, `first`, `last`,
`restarts` (how often the counter began again), `left_out`. Rules:

- Numbers with a point are left out (a comma that was read wrong).
- Readings that do not fit a counter that never falls are left out. More than 40 %: no value.
- A restart is a fall to less than 2 % of the number before, with a rise from there.
- A few readings at an end that are far from the others are left out. A large loot at the very start or end can be lost with them.
- No value when one step multiplies the number and there are many readings on both sides of it.
- Nothing is added across a `cut`.

### `movement`

`seconds`, `tiles_per_minute`, `standing_share` (same tile for 1 s or more), `on_map`, `laps`: `n`, `starts`, `median_s`, `q1_s`, `q3_s`,
`per_hour`.

Lap: time until the character is again within 2 tiles of a place and walks in the same direction, after 60 s or more and after being 25 tiles
away. One start every 5 s (`starts`); `n` is the time divided by the median lap. Without the map, the errors of the movement add up and fewer
laps are found.

### `party`: distance to the leader

- `distance.NAME`, while the leader has been standing for 3 s or more: `n`, `share` of the time at 0, 1, 2, 3, 4 and 5 or more tiles,
  `straight_at_2` (share of the places at 2 tiles that are in line with the leader)
- `distance_while_walking`: the same for the own character while the leader walks
- `monsters_beside.NAME`: `n`, `mean`, `three_or_more`

### `places`: time on the screen and distances

`players.NAME`: `seen` (share of the time on the screen), `seconds`, `to_own`, `to_leader` (tiles: `n`, `median`, `p10`, `p90`). Players far away are
not on the screen, so the true distances are longer.

### `beside`: time with monsters beside a player

Monsters on the 8 tiles around each player, while these tiles were in view. `players.NAME`: `seconds` (in view), `mean`, `species.MONSTER`
(`seconds` and `share` with one or more, `mean`, `longest`: longest stay of one monster, `seconds` and `t`, from 4 s on). A stay ends after more
than 2 s without the monster.

These are lower limits, comparable only between videos of the same kind. Players with less than 60 s in view have no numbers. Which player a
monster attacks is not known.

### `boxes`: stops of the leader (experimental)

A stop: the leader stays within 1 tile of a place for 4 s or more, hidden for at most 3.5 s, with 3 or more monsters within 3 tiles. Two stops
at the same place less than 4 s apart are one. Not measured when the leader was never seen (`leader_seen` is 0).

- `n`, `per_hour`, `leader_seen`, `time_share`, `start_seen` (share of the stops whose start was seen)
- `seconds`, `seconds_start_seen`: length of all stops, and of those whose start was seen
- `monsters_start`, `monsters_most`, `monsters_end`
- `health_left`: sum of the health of the monsters when the leader leaves; 100 is one full monster
- `cycle_s`: from one leave to the next, only pairs without a hole. `left_out`: number of the other pairs
- `own`: `arrival`, `leave`, `first_step` of the own character, in seconds after the leader. `near_tiles`: distance that counts as arrived
- `spells.PLAYER.WORDS`, time since the start of the stop: `within_2s`, `from_2_to_5s`, `later`, `median`
- `left_behind`, living monsters that went out of view after the stop: `per_box`, `boxes_with_some` (share of the stops)
- `list`: every stop with `t`, `end`, `seconds`, `start_seen`, `end_seen`, monsters and health as above, `own_arrival`, `own_leave`,
  `own_first_step`

### `kills`

`n`, `per_hour`, `monsters`. A monster with 35 % health or less that vanishes while its place is in view counts as dead. This is a lower limit.
A name with 3 or more spells is a player, except when two monsters of this name were read in one picture.

## Accuracy

Calculation, tested with an invented hunt of 10 minutes (`tests/synthetic.py`): stops and their length, laps, tiles per minute, kills, own attack
interval, own health lost, XP and healing of a member are within 3 % of the truth. Exceptions:

| Number | Measured | True |
|---|---|---|
| Attack spells of another player per hour | 1,565 (`low`) to 1,800 (`high`) | 1,800 |
| Stops, when the leader is hidden in half of them | 20 | 40 |

Growth of loot in bursts, 400 invented hunts for each length, one reading every 5 s, 9 % of the numbers wrong:

| Length | Median error | 9 of 10 below | More than 10 % away | No value |
|---|---|---|---|---|
| 4 min (n = 397) | 0.1 % | 19 % | 14 % | 12 hunts |
| 10 min (n = 400) | 0.1 % | 8 % | 8 % | 4 hunts |
| 30 min (n = 400) | 0.1 % | 2.6 % | 1 % | 3 hunts |

A wrong number at the start or the end can make the result several times too high. Supplies in 4 minutes: 9 of 10 hunts less than 2.5 % away.

Reading, from [Reading the values](../README.md#reading-the-values):

- 91 % to 95 % of the own spells were found.
- About two thirds of the monsters are found at 1080p and one third at 720p. Monsters in a stop, health left and kills are too low.
- In the 720p video half of the party members in the picture were found. Stops, distances and kills are weak there.

The error of the sections in real videos was not measured. Length and number of stops depend on whose screen it is. `left_behind` is higher than
what is really left. Supplies from "Using one of ..." were tested only with invented data.

## Limits

Not visible in a video:

- damage per spell, and who killed a monster;
- damage and healing per player while the Party Hunt panel is closed;
- which player a monster goes after;
- skills, level, equipment, charms and other effects that are not on the screen;
- which item is on an action bar slot;
- what other players do off the screen, and what they press.

## Records by question

For questions outside the report, use the records ([FORMAT.md](FORMAT.md)) or the tables ([TABLES.md](TABLES.md)).

| Question | Records | In the report |
|---|---|---|
| Monsters beside a player, and how long | `frame`: `creatures` with `name`, `kind`, `x`, `y`, `id` | `beside` |
| Healing and damage of each member | `member`: `healing`, `damage` | `members` |
| Targets of a healer, how often, at which health | `cast` with `t_before`, `party_list` in `frame` | `heals` |
| Where each player was, and who was near | `frame`: `position` or `track`, `x` and `y` in `creatures` | `places`, `party` |
| Who was near death, and what happened before | `frame`: `self`, `party_list`, `creatures`; `cast` | `party_health` (times) |
| Health that each monster took from each player | `log` with `kind` `hit` (Server Log open) | no |
| Size of one hit or heal | `log`, or `number` (with `--numbers`) | no |
| What was used, and when it was low | `use`, `amount`, `log` with `kind` `use` | `supplies` |
| Which loot came, and when | `log` with `kind` `loot`, `panel` | only the growth |
| What a player does after an event | `cast`, `cooldown`, `use`, `equip`, `t` of the event | `life` (`reaction`), `boxes` (`spells`) |

Count only the time in which the thing could be seen, stop at every `gap` and `cut`, and leave out creatures with `single`.

## From Python

```python
from tibia_vod_reader import analysis

reading = analysis.read('my_hunt.jsonl')                     # also: leader='Some Knight', start=60., end=600., anonymous=True
numbers = analysis.measure(reading)                          # or only some sections: measure(reading, ['xp', 'movement'])
print(numbers['movement']['laps']['median_s'])
```
