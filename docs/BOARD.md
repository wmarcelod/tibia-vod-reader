# The board

`tibia-vod board` writes a page that plays a hunt tile by tile, optionally beside the video. The input is a reading (`.jsonl` or `.jsonl.gz`) or
a hunt folder made by `tibia-vod tables`.

```
tibia-vod board my_hunt.jsonl                      # writes my_hunt.board.html
tibia-vod board my_hunt.tables                     # the same from a hunt folder: writes my_hunt.tables.board.html
tibia-vod board my_hunt.tables --screen druid-1    # only the screen of this person
tibia-vod board my_hunt.jsonl --minutes 10-25      # only this part
tibia-vod board HUNTS -o PAGES                     # a folder with many hunts: a page for each, and a list
tibia-vod board RAW -o PAGES                       # the same for untreated readings, with one folder for each hunt
```

| Option | Meaning |
|---|---|
| `--out FILE` | page to write; default: name of the reading with `.board.html`. The reading itself is refused. For several hunts: a folder |
| `--minutes FROM-TO` | only these minutes, counted from the first picture |
| `--start`, `--end` | the same with times of the video, for example `--start 1:18:00` |
| `--screen PERSON` | hunt folder with more than one screen: show only this one |
| `--anonymous` | roles instead of the names of players and of the file |
| `--lang en`, `--lang pt` | default: language of the system |

The page is one file with a script. It loads nothing, and its rules block every network request.

## Marks

![The board, with the invented hunt of the tests](board.png)

| Mark | Meaning |
|---|---|
| round | player; colour: vocation. Own character: filled. Leader: gold ring (in a hunt folder, the knight) |
| square | monster. The six species that were read most have their own colour, all others are brown |
| six sides | summon |
| grey square | creature of unknown kind |
| bar | health: green from 60 %, yellow from 30 to 60 %, red below. Empty without a number: not read |
| dashed outline | hidden in this picture, but seen before and after; the place was filled in |
| pale outline | not seen again; kept for a moment |
| dotted outline | seen in one picture only |
| pale | confidence below 0.5 |
| line with a dot | step since the picture before |
| cross | last place of a creature that is in no later picture: dead, out of the picture or lost |
| coloured line | way of a player in the last 10 seconds |
| words over a player | spell. A heal has a line to its target |
| coloured tiles | area of a spell, when the reading has `result` records. Creatures with a sign of a hit have the damage: points, or `%` for the change of the bar |
| thin ring | creature in the middle of a strike |
| red frame | target of the own character, when the reading has it |
| four corners | attacked the own character in the last second, when the reading has it |
| grey corner | creature from the other screen |
| dark tiles | tiles where somebody stood: the whole hunt with a place on the map, one minute without it |

"In the area" counts the creatures on the tiles of a spell and is the better count of hits. "With a sign of a hit" counts those whose bar fell or
that got a number; a small hit does not move the bar. "Bars not read": unknown.

The own health and mana can lack a percentage. The page then uses the party list of another screen and says so, or shows only the points. A bar
that is read less often than the pictures stays until the next value is due, at most 2 seconds.

## Page

- Views: 15 x 11 tiles around the own character; "fixed on the map" (23 x 17); "far" (61 x 45); "the whole floor" (all places where somebody
  stood, without those more than 30 tiles from the others). The frame in them is what the game shows.
- Mouse: point at a tile for its details, click on a creature or party member to keep it marked, drag to move, wheel or two fingers to change
  the size. "1:1" resets.
- Keys: space plays; arrows go one picture, with Shift 5 seconds; `+` and `-` change the size; `0` resets the view.
- Speed: 0.25 to 64. Browsers play video at 16 at most.
- Line of time: health of the marked player (or the own character), number of monsters in view, holes, cuts, groups, low health. A thin band at
  the bottom: the game window or its monsters were not read. A grey band above it: something else was not read; "Everybody in this picture"
  says what.
- Actions: last 10 seconds. The current turn (2 seconds, 1 second for a heal) is strong. A click on a time goes there.
- Party: health, mean health so far, mana, damage and healing per second, last spell. "Not read": on the screen, but the reader failed. "Out of
  view": not on the screen. "Not in the data": the hunt has nothing about it.
- Damage and healing per second: mean of the last 10 seconds, from the party panel, or for one player from the game log. At least two values
  of the panel are needed.
- Moments: groups of three or more monsters within three tiles of the leader for 3 seconds or longer, health below 30 %, cuts and holes.
- Everybody in this picture: the same as a table, with the members that only the party list shows.
- Link to a moment: `#t=754.5` at the end of the address opens second 754.5. "Link to this moment" makes one.

Nothing is drawn between two pictures, so creatures jump from tile to tile. When the client was not visible, the last picture stays in grey.

## Limits

Not shown:

- walls and floor of the map, fields and other effects on the floor;
- which monster hit a player, unless the game log or a mark on the screen says it;
- damage and healing of a player without a party panel or game log;
- mana of the others without a party list;
- everything outside of the picture.

A hunt folder has no spell areas, number of creatures struck or damage of each one, and no link to a video. The page says so at the top.

## From a hunt folder

The people have the names of the table `people`, for example `druid-1`. The pictures are those of the screen with the most of them, or of
`--screen`.

### Two screens

The creatures of both screens are joined when their places can be compared: both are on the map, or one of the two players sees the other, now or
less than 3 seconds before.

- When more than one offset is possible, the one that puts the most monsters on their tiles is used. The tiles around it are tried too, and need
  two or more monsters that fit better.
- A monster of the other screen up to two tiles from one of the same name is the same one. A place that was read replaces one that was filled in.
- Doubles can remain: two of the same name on one tile can be two monsters or one that was read twice.
- A broken frame in the larger views is what the other screen shows.
- The head of the page has the number of joined pictures and the share of the monsters in the common part that were on the same tile.

The page checks the clocks of the two screens and leaves the other screen out when they do not fit:

- Players who see each other must be at opposite distances in at least half of the pictures (at least 30). Otherwise the page also says which
  offset would fit.
- With fewer than 30 such pictures and both places on the map, at least a quarter of the monsters in the common part must be on the same tile, and
  no other offset up to 15 seconds away may fit clearly better.
- With too few monsters for this, the screens are joined, and the page says that the clocks were not checked.

### Game log

Its lines are among the actions, with whole seconds. Lines of one second with the same words are added. A spell in the picture and in the log is
shown once; "only in the game log" means that no screen had it. Server log lines of the open chat tab are shown too. A switch hides the lines.

## With the video

Choose the video file with the file button. It stays on your disk. Play, pause, speed and the slider work for both.

The field below the button is the second of the chosen video that is second 0 of the file that was read:

| Video | Value |
|---|---|
| the file that was read, also when only a part was read | 0 |
| a longer copy, for example the whole stream | second at which the other file begins |
| hunt folder | second of the video at time 0 of the hunt, filled in by the page |
| reading of format 1, at 2 pictures per second, with the board ahead of the video | 0.2 |

The page says when the length or the shape of the video does not fit. The board also works without the video, for example when the browser can not
play the format.

## Many hunts

The input can be several files, a folder with hunt folders and readings, or a folder with one folder of readings for each hunt (pages
`h01-screen-1.html` and so on). `-o` is then a folder. It gets a page for each hunt or reading, and an `index.html` with length, screens, share of the
pictures in which each player is seen, number of groups and the most frequent monsters. No server is needed.

A hunt that can not be shown is in the list with a short reason, and the exit code is 1. The full message is only in the console, because it can
contain a path.

## Without names

With `--anonymous`:

- players are roles (`knight`, `druid 2`, `player 3`), or `?` without a role;
- the file name, messages, and words that are neither a known spell nor an item are left out;
- the default page is `reading.board.html`;
- monsters keep their names under the rule of the [analysis](ANALYSIS.md#anonymous-output);
- places on the map stay.

A hunt folder already has pseudonyms. There the option leaves out messages and names of creatures that could be a player.

## Size

Invented hunts, desktop processor at low priority. "Opens" and "One picture" are the time of the script in Node.js, without drawing.

| Hunt | Pictures | Creatures per picture | Results | Page | Making it | Opens | One picture |
|---|---|---|---|---|---|---|---|
| 30 min, 2 pictures per second | 3,600 | 23 | 2,880 | 3.3 MB | 2 s | 0.19 s | 5 ms |
| 30 min, 5 pictures per second | 9,000 | 24 | 1,711 | 4.9 MB | 5 s | 0.29 s | 4 ms |
| 3 hours, 2 pictures per second | 21,600 | 23 | 17,280 | 19.7 MB | 22 s | 0.88 s | 11 ms |
| 90 min, two screens and a log, 2 pictures per second | 10,800 | 21 | 0 | 4.8 MB | 6 s | 0.23 s | 3 ms |
