# The board

`tibia-vod board` makes one page that plays a hunt like the game: tile by tile, picture by picture. It takes a reading, or the hunt
folder that `tibia-vod tables` made. If you have the video on your computer, it can play beside the board at the same time. This is
the fastest way to see what the reader found, and where it is wrong.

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
| `--out FILE` | the page to write. Without it, the name of the reading with `.board.html`. The reading itself is refused. For several hunts: a folder |
| `--minutes FROM-TO` | only these minutes, counted from the first picture |
| `--start`, `--end` | the same with times of the video, for example `--start 1:18:00` |
| `--screen PERSON` | only for a hunt folder with more than one screen: show this one alone |
| `--anonymous` | roles instead of the names of players and of the file. See below |
| `--lang en` or `--lang pt` | language; without it, the one of the system |

A reading can also be packed (`.jsonl.gz`). Open the page with a browser. It is one file with a script in it. It loads nothing from
the net, and its rules block every request to an address.

## What is on it

![The board, with the invented hunt of the tests](board.png)

* **The board**: 15 x 11 tiles around the own character, as in the game. The view "fixed on the map" stands still while he walks,
  and shows 23 x 17 tiles; "far" shows 61 x 45; "the whole floor" shows all places of this floor where somebody stood. Places that
  are more than 30 tiles from the others are another area, or were read wrong, so they do not make this view larger. The frame in
  them is what the game shows. Point at a tile to see everything about it. Click on a creature or on a member of the party to keep
  it marked. The wheel, two fingers or + and − change the size of the tiles, dragging moves the view, and "1:1" goes back.
* **Players** are round, with the name above and the health in the middle. The colour is the vocation, when it is known. The own
  character is filled, and the leader has a gold ring. The leader of a hunt folder is its knight, when there is one. **Monsters**
  are square, **summons** have six sides, and a grey square is a creature whose kind is not known. The six species that were read
  most have a colour each, and the key under the board has their names. All others are brown. The bar is the health: green from 60 %
  on, yellow from 30 to 60 %, and red below it. When it is empty and has no number, it was not read.
* **The own health and mana** can come without a percentage, because some sources know the points and not how many are full. Then the
  page takes the percentage from the party list on another screen and says so, or shows the points alone. A bar that is read less
  often than the pictures stays until the next value is due, for 2 seconds at most.
* **Dashes**: hidden in this picture, but seen before and after, so the place was filled in. **A pale outline**: not seen again. The
  reader keeps it for a moment, and nobody knows if it was still there. **Dots**: seen in one picture only. **Pale**: read with a
  confidence below 0.5.
* **A line with a dot** at its end is the step since the picture before. **A cross** is the last place where a creature was read
  that is in no later picture. It can be dead, out of the picture or lost by the reader. **A coloured line** is the way of a player
  in the last 10 seconds.
* **Spells**: the words stand above the player. A heal is a line to its target. When the reading has the results of the actions, the
  tiles of the area are coloured, and each creature with a sign of a hit has its damage: points when they were read, `%` for the
  change of its health bar. A thin ring is on the creature in the middle of a strike.
* **"In the area"** counts the creatures on the tiles of a spell. This is the better count of hits. **"With a sign of a hit"** are
  those of them whose bar fell or that got a number. A small hit does not move the bar. "Bars not read" means that nothing can be
  said.
* **A red frame** is the target of the own character, and **four corners** are on each creature that attacked him in the last
  second, when the reading has these records.
* **Dark tiles** are those where somebody stood. With a place on the map they come from the whole hunt. Without it, a place is a sum
  of steps and gets wrong with time, so only those within one minute are dark. This is a help for the eye and not a map.
* **The line of time** has the health of the marked player (or of the own character), the number of monsters in view, holes, cuts,
  groups and low health. Where a thin band is at the bottom, the game window or its monsters were not read: this is not the same as
  an empty window. A grey band above it says that something else was not read, for example the loot. What it was is written under
  "Everybody in this picture".
* **Actions** has the last 10 seconds. The current turn is strong: 2 seconds, or 1 second for a heal. Click on a time to go there.
* **Party** has each member with the health now, the mean of the health so far, mana, damage and healing per second, the last spell
  and what is not known at this moment. "Not read": it was on the screen and the reader failed. "Out of view": it was not on the
  screen. "Not in the data": this hunt has nothing about it.
* **Moments** is a list that the page makes, with buttons to jump: groups of three or more monsters within three tiles of the leader
  for 3 seconds or longer, health below 30 %, cuts and holes. They come from the places and the health, not from the screen.
* **Everybody in this picture** has the same as a table, with the members that only the party list shows.
* **A link to a moment**: `#t=754.5` at the end of the address opens the page at second 754.5. "Link to this moment" makes one, and
  the times in the list of moments are such links.

Damage and healing per second are means over the last 10 seconds. They come from the party panel, or for one player from his game
log. A panel shows sums, so two of its values are needed. When it shows nothing, there is no number.

One picture of the reading is one state. The board shows nothing between two pictures, so a creature jumps from tile to tile. When
the client was not visible, the board says so and keeps the last picture in grey.

Speeds go from 0.25 to 64. A browser plays no video faster than 16. Keys: space plays, the arrows go one picture on or back, with
Shift 5 seconds; + and − change the size of the tiles, and 0 resets the view.

## What a video cannot show

* Walls and the floor of the map. The program has no map, so the dark tiles are all there is.
* Fields and other effects on the floor.
* Which monster hit a player, when neither the game log nor a mark on the screen says it.
* Damage and healing of a player when neither a party panel nor his game log shows them. The bars of the monsters fall, but they do
  not tell who hit.
* Mana of the others when no party list is on the screen.
* Everything outside of the picture. Another player who is out of view can still be there.

A hunt folder has the spells, but not their areas, how many creatures they struck, or the damage of each one: these records are in a
reading only. The page of a folder says this at its top. It has no link to a video either. You choose the file yourself.

## From a hunt folder

The people have the names of the table `people`, for example `druid-1`. The pictures are those of the screen with the most of them,
or the one of `--screen`. Holes and pictures without a game window stay what they are.

**Two screens.** The creatures of the other screen are put on the same board, with a grey corner, when the two places can be
compared. This is so when both places are on the map, or when one of the two players sees the other: then one picture says how many
tiles are between them. A place that was read less than 3 seconds before is used too. When more than one place is possible, the one
that puts the most monsters on their tiles is taken. A place can also be one tile wrong, because the two pictures are of slightly
different instants. So the tiles around it are tried too, and one of them is taken when it fits two or more monsters better. A
monster of the other screen that stands on the same tile as one of the same name, or up to two tiles beside it, is the same one and
is there once. When one of the screens only filled a monster in and the other one read it, what was read is shown. In the views
with more tiles a broken frame is what the other screen shows. The head of the page says in how many pictures the screens were
joined, and how many of the monsters in the common part were on the same tile. Not all doubles go away: two of the same name on one
tile can be two monsters, or one that a reader has twice, and the page does not decide it.

The clocks of the two screens must fit for this. The page checks it: A sees B three tiles to the east when B sees A three tiles to
the west. When this is true in less than half of the pictures (at least 30), the other screen is left out, and the page says so and
which other offset would fit. When they see each other in fewer than 30 pictures and both places are on the map, the monsters are
compared: with a wrong offset they are not on the same tiles. The other screen is left out when less than a quarter of its monsters
in the common part is on the same tile, or when another offset up to 15 seconds away fits clearly better. When too few monsters are
there for this, the screens are joined, and the page says that nobody could check the clocks.

**The game log.** Its lines are among the actions, those of one second with the same words together, with their sum. They have whole
seconds. A spell that is in the picture and in the log is there once; "only in the game log" says that no screen had it. A reading
that has lines of the server log from the open chat tab shows them too. A switch hides the lines.

## With the video

Press the file button and choose the video file of this reading. The browser opens it from your disk. The board then follows the
video: play, pause, speed and the slider work for both.

The times of a reading are seconds of the file that was read, also when you read only a part of it. So for this same file the field
below the button stays 0. If you have a longer copy, for example the whole stream, write in the field at which second of it the
other file begins. For a hunt folder the field has another meaning: it is the second of the video at which the hunt has its time 0.
The page fills it in for the screen that it shows, so leave it as it is for that video. The page says when the length or the shape of
the video does not fit. If the browser cannot play the format, the board works without it.

Older versions of the reader took each picture up to half a step too late. If the board is a little ahead of the video with such a
reading, write 0.2 for 2 pictures per second.

## Many hunts

Give several inputs, or a folder that holds hunt folders and readings. It can also hold one folder with readings for each hunt; then
the pages are called `h01-screen-1.html` and so on. `-o` is then a folder too. It gets one page for each hunt, or for each reading,
and an `index.html` with the hunt, its length, the screens, who is seen in which share of the pictures, the number of groups and the
names of most monsters. Open the list by a double click; no server is needed. A hunt that cannot be shown is in the list with a
short reason, and the program ends with 1. The full message is only in the console, because it can have a path in it.

## Without names

With `--anonymous` the players are roles (`knight`, `druid 2`, `player 3`), and the name of the file, messages and words that are
neither a known spell nor an item are left out. The page is then written as `reading.board.html`, because the name of the reading
can have a name in it. A monster keeps its name under the same rule as in the [analysis](ANALYSIS.md). A name that got no role is
`?`. The places on the map stay, so other people can see where the hunt was. The video that you choose is not a part of the page. A
hunt folder has pseudonyms already; there `--anonymous` leaves out the messages, and names of creatures that could be a player.

## Size

Measured with invented hunts. The readings have a result (37 tiles, 9 creatures) for every spell, which is more than a real hunt has. The
hunt folder has two screens and a game log, and no results. Desktop processor at low priority, while other programs were running. "Opens"
is the time of the script in Node.js without a screen, the middle one of 3 runs, and "One picture" the mean of some 1,080 pictures there.
No browser was measured; it needs some time more to draw the page.

| Hunt | Pictures | Creatures per picture | Results | Page | Making it | Opens | One picture |
|---|---|---|---|---|---|---|---|
| 30 min, 2 pictures per second | 3,600 | 23 | 2,880 | 3.3 MB | 2 s | 0.19 s | 5 ms |
| 30 min, 5 pictures per second | 9,000 | 24 | 1,711 | 4.9 MB | 5 s | 0.29 s | 4 ms |
| 3 hours, 2 pictures per second | 21,600 | 23 | 17,280 | 19.7 MB | 22 s | 0.88 s | 11 ms |
| 90 min, two screens and a log, 2 pictures per second | 10,800 | 21 | 0 | 4.8 MB | 6 s | 0.23 s | 3 ms |
