# Analysis of a reading

`tibia-vod analyse` makes numbers about the hunt from an output file of `tibia-vod run`. It needs only that file, not the
video, and no OpenCV. With the page, 30 minutes of the invented hunt of the tests took about 4 s and 3 hours about 11 s (2 runs
each, one process at low priority on the efficiency cores of a desktop processor, while other programs were running).

```
tibia-vod analyse my_hunt.jsonl                                 # text on the screen
tibia-vod analyse my_hunt.jsonl --html my_hunt.report.html      # a page with charts, for the browser
tibia-vod analyse my_hunt.jsonl --json my_hunt.numbers.json     # all numbers, for other programs
tibia-vod analyse monday.jsonl friday.jsonl --html both.html    # comparison, one column for each file
```

| Option | Meaning |
|---|---|
| `--html FILE`, `--json FILE` | write a page or the numbers instead of the text; both can be used together. A file that is also read is refused, and an old report stays as it is when the new one can not be written |
| `--leader NAME` | the player that the party follows: a name, or a vocation such as `knight` |
| `--anonymous` | roles instead of the names of players and files (`knight`, `druid 2`, `player 3`, `reading 1`). See below |
| `--start`, `--end` | use only this part of the video, for example `--start 1:18:00` |
| `--only casts,xp` | only these sections |
| `--lang en` or `--lang pt` | language; without it, the one of the system |

The window has a button **Analyse**. It takes the result file of the video and the range that are in the fields, writes
`NAME.report.html` beside it and opens the page in the browser. When there is no such file, it asks for one. Choose more than
one to compare them.

The page is one file. It loads nothing from the net and has no script, so it can be kept or sent. The names of the players are
in it: use `--anonymous` before you show it to other people. Hold the mouse over the timeline to see the values of a moment.
Every chart has its numbers beside it as text.

**Without names.** `--anonymous` changes every name before anything is measured. The players are counted in each reading alone, so
`player 1` can be another person in the next reading. The reader can take a player for a monster. So a monster keeps its name only
when two monsters of this name were read in one picture. A place that was filled in does not count. The others are `other 1`,
`other 2`, and words that are no known spell are `other`.

**Comparison.** Numbers with `*` depend on how often the leader was on the screen. The star is there when he was not seen for a similar
part of the time (more than 15 points apart), or when only some of the videos are small, also with `--only`. There is also a note when the filmed characters
have different vocations. A reading with fewer than 3 laps has no lap in the comparison.

**A reading that was stopped.** A file without its last record (`summary`) is not complete: `complete` is false, and the numbers are for the
time up to the last picture. A last line that was cut is left out.

## Rules for all numbers

* **`null` is "not measured", never 0.** A section that could not be measured has `measured: false` and a note with the
  reason.
* **Silence is not zero.** A player who is off the screen is not heard. A creature that was not read can still be there.
* Every number has the size of its sample (`n`), or the time that it comes from. A small `n` is a weak number.
* Holes in the video (`gap` records) do not count as time, and nothing is measured across them.
* Records with a confidence below 0.5 are not used. Health and mana have their own confidence (`hp_conf`, `mana_conf`).
* Units: seconds, percent (0 to 100) for health and mana, shares from 0 to 1, tiles (a diagonal step is 1 tile), rates per
  hour.
* A distribution is `{n, median, q1, q3}` with the middle half, or `{n, median, p10, p90}` with 8 of 10 values. Times come
  from pictures every 0.5 s. A value inside this step is found from how many intervals fall on each side of it. Numbers of
  monsters are whole.
* An interval between spells has also `of`: how many there were in all. An interval of another player is not used when he was silent for
  more than 3 s in it, because he can have cast the spell there without being heard. When less than half can be used, there is no
  median: the long ones are lost first. An interval up to one picture shorter than the game allows counts as the shortest
  possible one.

## Who is who

**Vocation.** Spells that only one vocation has are votes. It needs 3 of them, and 80 % must agree. Otherwise it is not known.

**Leader.** The player of `--leader`. Without it: the knight, or else the player that gets 60 % or more of the heals with a
name (at least 10), or else the party member that is seen most. `coverage.leader_how` says which rule was used (`option`,
`knight`, `healed`, `seen`, `alone`), and there is a warning when it is a guess.

## JSON

One file gives one object. Several files give `{"analysis": 1, "readings": [...]}` with one object for each. The keys stay the
same as long as `analysis` is 1.

`analysis`, `file` (name without the folder), `me` (own character), `leader`, `vocations` (name to vocation), `seconds` (time
without the holes), `camera` (`leader_seen` and `small_video`, for the comparison), and one object for each section. Every section has `measured` and `notes`: `[{code, value}]`. The sentence
for a code is in `analysis/texts.py` (`note_CODE`).

The sections `casts`, `choice`, `members`, `party_health`, `party`, `places`, `beside` and `boxes` have the names of the players as keys, or their roles
with `--anonymous`.

A file of an older reader does not have every record. What it does not have is "not measured".

### `coverage`: what the reading covers

`format`, `fps`, `start`, `end`, `complete`, `minutes`, `holes` (`n`, `minutes`), `frames`, `layouts`, `own_place` and `own_health`
(share of the pictures in which they were read), `health_unsure` (share in which the health was read but not surely enough), `on_map` (places are map tiles), `chat` (spells were also read in the chat),
`leader`, `leader_how`, `leader_seen` (share of the time on the screen), `monsters_in_view`, `players.NAME`: `vocation`,
`own`, `on_screen`, `heard`, `casts`.

Look at this section first. The most important warnings are `small_video` (many monsters are missed), `leader_hidden` (the
leader was on the screen less than 60 % of the time, so stops and distances come from a part of the hunt) and `others_silent`.

### `casts`: spells per player

A spell text and a chat line with the same words within 1.5 s are one cast. `players.NAME`: `vocation`, `own`, `n`,
`minutes_long`, `minutes_short` (time of the two estimates below), `heard_share`, `groups` (casts by group: `attack`, `healing`, `support`, `other`),
`attack_interval` (seconds between two attack spells, longer breaks than 10 s left out), `attack_turns_used` (share of the
possible turns of 2 s), `too_fast` (intervals that the game does not allow: a sign of wrong readings), `spells.WORDS`: `n`,
`group`, `low`, `high`.

`low` and `high` are casts per hour. The own spells are always on the screen, so both are the same. Other players are heard
only for a part of the time, so there are two estimates. One counts silence of up to 8 s as time without a cast. The other uses
only the stretches without a silence of more than 3 s. `low` is the smaller one. They are not strict limits.

### `choice`: which spell when

For players with 40 or more attack spells. `players.NAME`: `vocation`, `n`, `counted` (casts whose surroundings were in view),

* `within_3` and `beside`: share of each attack spell by the number of monsters within 3 tiles and at 1 tile of the caster.
  Groups with fewer than 15 casts are left out.
* `slow_spells.WORDS`, for cooldowns of 6 s or more: `n`, `cooldown` (`seconds` that is used, `table`, `observed`),
  `ready_before_cast` (how long the spell was ready before it was used), `low` and `high` as above, `possible_per_hour`.
  Characters can have shorter cooldowns than the table. When a shorter interval is usual, that one is used. When more casts were
  seen than the cooldown allows, `possible_per_hour` is `null`.
* `priority`: the attack spells as a list, "always cast the first one that is ready". `order`, `unclear`, `n`, `hit_rate` and
  `most_common`. The list starts with the spell that is used most often when it is ready, and spells are moved as long as the
  list then explains more casts. `unclear` has the neighbours that can stand in either order, because chance also gives so small a
  difference; the text shows `=` between them. The hit rate is measured on the half of the video that did not make the list. Compare it with `most_common`,
  the rate of always naming the most common spell. When both are near each other, the list explains nothing.

### `heals`

`list`: `healer`, `spell`, `target` (`null`: himself), `n`, `low` and `high` (casts per hour, the two estimates of `casts`), `interval`, `hp` (health of the
target before the cast), `below` (share of the casts with the target below 95, 80 and 60 %) and `full_share` (at 95 % or more). Only for spells
with 5 or more casts.

The health comes from the last picture without the words, because the picture with the words already shows the healed bar. For another player it
is the health in the party list or in the bar over him, whichever is in the newest picture. The picture must not be older than 1 s. When there is none, or when the heal was
read only in the chat, the cast has no health, so `hp.n` can be smaller than `n`.

### `members`: healing and damage by the Party Hunt panel

This panel of the client shows a total for each member. `players.NAME.healing` and `players.NAME.damage`: a growth (see `xp`) with `per_second`, `share` (part
of the party) and `minutes` (points per second in every whole minute: `n`, `median`, `p10`, `p90`). `null` when there were fewer than 4 good
readings. `together`: `members` and `seconds` of the time in which the lines of all of them were read. The shares are from this time only, and they
need 60 s of it.

* The healing is the points that arrived. A heal on a full target gives none, so this number does not show heals that were not needed.
* When the panel is reset, the parts before and after it are added. What came between the last reading and the reset is lost.
* The range of the minutes shows how the play changes. It is not an error of the reading.
* The balance of a member is not used: it goes up and down, so a wrong number in it can not be found.

### `life`: own health and mana

`health` (`n`, `median`, `p05`, `min`, `min_t`: when, `min_points` of `full_points`, `below`: share of the time below 70, 50 and
30 %), `loss` (percent of the full health: `per_second`, in how many `seconds`), `loss_by_monsters_beside` (the same by the number
of monsters at 1 tile), `largest_loss` within 1, 2 and 5 s (`loss`, and `t`: when it ended), `mana`.

A heal and a hit between two pictures cancel out, so the true loss is clearly higher. `damage` is what the client counted itself:
`points_per_second`, and `per_second` in percent of the full health, from the total of the Input Analyser (`n`, `seconds`). It is
`null` when that panel was not open.

A health number without its maximum is used only when the bar beside it says about the same (10 points). Otherwise the bar counts.

A bar that is 40 points lower for one picture only is a reading error and is left out. It stays when the number of the health was
read too, or when the skills window had the same number.

`reaction`: seconds to the next own heal `after_loss` (15 % or more in one step), and from `any_moment`. When both are the
same, the heals do not follow the losses.

### `party_health`: health of all members

`players.NAME`: `source` (`own`: the own bar; `party_list`; `bar`: the bar over him, when he is not in the list), `n`, `median`, `below` (share of the readings
below 50, 30 and 20 %), and `low`: the moments below 20 %, with `n`, `one_picture` (how many were seen in one picture only), `left_out` and
`list`: `t`, `end`, `seconds`, `lowest`, `pictures`.

The party list is read once per second, so a shorter moment can be missed. A moment in one picture can be a wrong reading: look at the video at
this time. A name that stands twice in the list with two healths has no value in this picture. A moment is left out (`left_out`) when the bar over
the player showed more than 40 % in the same picture: then a line of the list was read wrong. In small videos the list has many wrong lines.

### `supplies`

`items.NAME` comes from the message "Using one of ...": `n` (changes that were read), `used`, `per_hour`. `slots` comes from
the numbers on the action bars: `slots` (bar/slot), `n`, `used`, `per_hour`. The number is known, but not which item it is.
Slots that show the same number at the same time are one item. A number that grows is a refill and does not count.

`panels.PANEL.LABEL`: loot and supplies from the open panels of the client, as a growth (see below). The balance is always loot minus supplies,
and it is missing when one of them is missing. The balance that the client shows goes up and down, so a wrong number in it can not be found.

### `xp`

`gain.PANEL.LABEL`: growth of the XP counters. `shown.PANEL.LABEL`: the XP per hour that the client itself shows, for example
raw XP: `n`, `median`, `first`, `last`.

A growth is `per_hour`, `grown` in `seconds`, `n`, `first`, `last`, `restarts` (how often the counter began again) and `left_out`. It
is the last reading minus the first one, divided by the time between them, because loot comes in bursts. These rules keep wrong numbers out:

* A counter is a whole number. One with a point in it is a comma that was read wrong.
* A counter never falls. Readings that do not fit to the others are left out. When more than 40 % do not fit, there is no value.
* A new start is only a fall to less than 2 % of the number before, with a rise from there. A number that is misread in the same way for a
  while also falls and comes back, and that is no new start.
* A few readings at an end that are far from the others are left out. A large loot at the very start or end can be lost with them.
* When one step multiplies the number and there are many readings on both sides, one side is wrong and nobody can tell which: no value.
* Nothing is added across a `cut` of the video.

### `movement`

`seconds`, `tiles_per_minute`, `standing_share` (time on the same tile for 1 s or more), `on_map`, `laps`: `n`, `starts`,
`median_s`, `q1_s`, `q3_s`, `per_hour`.

A lap: every 5 s, how long until the character is within 2 tiles of this place again and walks in the same direction, after 60
s or more and after he was 25 tiles away. These laps overlap (`starts`), so `n` is the time divided by the median lap.

The own place is the place on the map, and the movement of the picture fills its holes. Without the map it is only the
movement of the picture. Its errors add up, so laps are found less often.

### `party`: distance to the leader

`distance.NAME`: `n`, `share` of the time at 0, 1, 2, 3, 4 and 5 or more tiles, while the leader stands since 3 s or more, and
`straight_at_2`: share of the places at 2 tiles that are in line with him. `distance_while_walking`: the same for the own
character while the leader walks. `monsters_beside.NAME`: `n`, `mean`, `three_or_more`.

### `places`: time on the screen and distances

`players.NAME`: `seen` (share of the time on the screen), `seconds`, and `to_own` and `to_leader`: tiles from the own character and from the leader (`n`,
`median`, `p10`, `p90`), always, not only while the leader stands. A player who is far away is not on the screen, so the true distances are
longer.

### `beside`: time with monsters beside a player

Counted, for each player: monsters on the 8 tiles around him, while these tiles were in view. `players.NAME`: `seconds` (his time in view), `mean` (monsters
beside him on average) and `species.MONSTER`: `seconds` and `share` (time with one or more of them), `mean`, and `longest`: the longest stay of one
monster (`seconds`, `t`), when it was 4 s or more. A stay ends when the monster was not beside him for more than 2 s.

All of these are lower limits, because the reader does not find every monster and can lose one that it followed. Say "at least", and compare only
readings of videos of the same kind. A player with less than 60 s in view has no numbers. A monster beside a player does not always
attack him: who it attacks is not on the screen, and this program does not guess it.

### `boxes`: stops of the leader (experimental)

The section is not measured when the leader was never seen on the screen: `leader_seen` is 0 then.

A stop: the leader stays within 1 tile of a place for 4 s or more. He can be hidden for up to 3.5 s. It counts when 3 or more
monsters were within 3 tiles. Two stops at the same place with less than 4 s between them are one.

`n`, `per_hour`, `leader_seen`, `time_share`, `start_seen` (share of the stops whose start was seen), and

* `seconds` (length) and `seconds_start_seen` (length of the stops whose start was seen);
* `monsters_start`, `monsters_most`, `monsters_end`, and `health_left`: sum of the health of the monsters when he leaves, 100
  is one full monster;
* `cycle_s`: from one leave to the next, only pairs without a hole. `left_out` is the number of the other pairs;
* `own`: `arrival`, `leave` and `first_step` of the own character in seconds after the leader. `near_tiles` is the distance
  that counts as arrived;
* `spells.PLAYER.WORDS`: time since the start of the stop, as `within_2s`, `from_2_to_5s`, `later` and `median`;
* `left_behind`: living monsters that went out of view after the stop: `per_box` and `boxes_with_some` (share of the stops
  with one or more);
* `list`: every stop with `t`, `end`, `seconds`, `start_seen`, `end_seen`, the monsters and the health as above,
  `own_arrival`, `own_leave`, `own_first_step`.

### `kills`

`n`, `per_hour`, `monsters`. A monster with 35 % health or less that vanishes while its place is still in view is dead. This
is a lower limit: a monster that was not read, or that died from more health in one hit, is missing. A name with 3 or more spells is a
player and no kill, except when two monsters of this name were read in one picture.

## How good is it

**The calculation.** The tests draw up an invented hunt with a known truth (`tests/synthetic.py`) and compare every section
with it. In a hunt of 10 minutes:

| Number | Measured | True |
|---|---|---|
| Stops of the leader | 40 | 40 |
| Length of a stop | 9.7 s (n = 40) | 10 s |
| From one leave to the next | 15.0 s | 15 s |
| Lap | 120 s | 120 s |
| Tiles per minute | 79.7 | 80 |
| Kills | 160 | 160 |
| Seconds between own attacks | 2.50 | 2.50 |
| Own health lost per second | 2.0 % | 2.0 % |
| XP per hour, 1 of 11 numbers wrong | 36.0 M | 36.0 M |
| Healing per second of a member, panel reset once | 2,000 | 2,000 |
| Attack spells of another player per hour | 1,565 (`low`) to 1,800 (`high`) | 1,800 |
| Stops, when the leader is hidden in half of them | 20 | 40 |

This shows that the calculation is right. It does not show that the reading is right: a real reading has missing creatures and
wrong names. The last row is a known error. A leader that is not on the screen makes the stops per hour too low, not the
length of a stop.

**Loot in bursts.** 400 invented hunts for each length, one reading every 5 s. In 9 % of the numbers a digit was too much, missing or wrong, and the same
number was wrong in the same way as long as it did not change. The difference to the true growth:

| Length | Half of the hunts below | 9 of 10 below | More than 10 % away (of those with a value) | No value |
|---|---|---|---|---|
| 4 min (n = 397, 3 had no loot) | 0.1 % | 19 % | 14 % | 12 hunts |
| 10 min (n = 400) | 0.1 % | 8 % | 8 % | 4 hunts |
| 30 min (n = 400) | 0.1 % | 2.6 % | 1 % | 3 hunts |

When the hunts have no wrong numbers, the growth is exact in all of them. A wrong number at the start or the end can still be used, and then the
result can be several times too high. So loot per hour from a few minutes is rough. Supplies grow evenly: 9 of 10 hunts of 4 minutes were less than 2.5 %
away, and 3 of 398 more than 10 %.

**The reading.** The numbers take over the errors of the reading. They were measured by themselves: see
[Reading the values](../README.md#reading-the-values) in the README. What follows from that table:

* Own spells per hour are a little low: 91 % to 95 % of the own spells were found.
* Monsters in a stop, health left and kills are too low, because about two thirds of the monsters are found at 1080p and about
  one third at 720p. Use them to compare two videos of the same kind, not as true numbers.
* In the 720p video half of the party members in the picture were found. Stops of the leader, distances and kills from such a
  video are weak.

There is no measured error here for the sections themselves in real videos. Some limits are known:

* The length of a stop and the stops per hour depend on whose screen it is. Compare only videos of the same player.
* The number of living monsters that went out of view is more than what is really left behind.
* Supplies from the message "Using one of ..." were tested only with invented data.

## What a video can not tell

* Damage per spell, and who killed a monster. Damage and healing per player only while the Party Hunt panel is open.
* Which player a monster goes after. The distance is only a hint.
* Skills, level, equipment, charms and other effects that are not on the screen.
* Which item is on an action bar slot.
* What the other players do when they are off the screen, and what they press: only the result is visible.
* Why a player does something. The tables show what happened together, not the reason.

## Questions that the records can answer

The report has only some examples. The records of the reading ([FORMAT.md](FORMAT.md)) hold more, one line for each moment, and `tibia-vod tables`
puts them into columns ([TABLES.md](TABLES.md) has the code for three such questions). Which records a question needs:

| Question | Records | In the report |
|---|---|---|
| Which monsters stood beside the druid, and for how long? | `frame`: `creatures` with `name`, `kind`, `x`, `y`, `id` | `beside` |
| How much does each member heal and hit per hour? | `member`: `healing`, `damage` | `members` |
| Whom does a healer heal, how often, and at which health? | `cast` with `t_before`, and `party_list` in `frame` | `heals` |
| Where was each player, and who was near him? | `frame`: `position` or `track`, plus `x` and `y` in `creatures` | `places`, `party` |
| Who was near death, and what happened just before? | `frame`: `self`, `party_list`, `creatures`; `cast` | `party_health` gives the times |
| Which monster took how much health from whom? | `log` with `kind` `hit` (the Server Log must be open) | no |
| How large is one hit or one heal? | `log`, or `number` (with `--numbers`) | no |
| What was used, and when was it low? | `use`, `amount`, `log` with `kind` `use` | `supplies` |
| Which loot came, and when? | `log` with `kind` `loot`, `panel` | only the growth |
| What does a player do in the seconds after something happens? | `cast`, `cooldown`, `use`, `equip`, and `t` of the event | `life` (`reaction`), `boxes` (`spells`) |

Three rules for your own analysis: count only the time in which the thing could be seen, stop at every `gap` and `cut`, and leave out creatures with
`single`, which were read only once.

## From Python

```python
from tibia_vod_reader import analysis

reading = analysis.read('my_hunt.jsonl')                     # also: leader='Some Knight', start=60., end=600., anonymous=True
numbers = analysis.measure(reading)                          # or only some sections: measure(reading, ['xp', 'movement'])
print(numbers['movement']['laps']['median_s'])
```
