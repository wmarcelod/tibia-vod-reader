# Output format

One JSON object per line (JSON Lines, UTF-8). Every record has `type` and `t` (seconds in the video file). After the first
two kinds of record, the records of each part are sorted by time.

`conf` is a confidence from 0 to 1. It comes from how well the picture fits, it is not a probability. As a first filter,
drop records below 0.5. A value that could not be read is `null`, and a part of the screen that is not visible gives no
record at all. The reader does not fill holes with guesses.

Places in tiles are relative to the own character, who is always in the middle: `x` grows to the right (east), `y` grows
down (south). The game window shows `x` -7..7 and `y` -5..5.

| type | when | fields |
|---|---|---|
| `meta` | first line | `format`, `version`, `video` (file name, size, fps, bit rate, `source` with `address` and `start` when the video came from a web address), `fps` that was read, `start`, `end` |
| `layout` | start of each part with one screen layout | `end`, `me` (own character), `players`, `monsters`, `scale`, `blur`, `available` (which parts of the screen were found) |
| `frame` | every frame that was read | `self`, `position`, `creatures`, `groups`, `party_list`, `battle_list` (see below) |
| `cast` | a spell text appeared over a character | `who`, `spell`, `x`, `y`, `seen` (number of frames with this text), `conf` |
| `cooldown` | a new icon appeared in the row of cooldown icons | `icon` (number of the picture), `left` (part of the time that is left), `spell` (words that always appear together with this icon, or `null`) |
| `use` | the message "Using one of 95 ..." changed | `item`, `left` (items left before this use), `count` (uses since the last message that was read), `conf` |
| `amount` | the number on an action bar slot or on a worn item changed | `bar` and `slot` (place in the layout), or `worn`; `from`, `to`. Not in videos where a client pixel is smaller than 0.8 video pixels (720p of a full HD screen): the digits are lost there |
| `equip` | a worn item changed | `slot` (`necklace`, `ring`, `helmet`, ...), `from`, `to` (numbers of pictures), `empty_before`, `empty_after` |
| `chat` | a new line appeared in the open chat tab | `time` (clock of the client, as text), `who`, `level`, `text`, `conf`; `who` and `level` are `null` for lines of the server log |
| `panel` | every 5 s, when the panel changed | `panel` (title), `values`: `[{label, value, conf}]` |
| `gap` | the client was not visible (menu, other scene) | `end`, `reason` |
| `summary` | last line | number of records of each type, `seconds` of work, `speed` (1 = real time) |

## `frame`

```json
{"type": "frame", "t": 12.5,
 "self": {"hp": 7152, "hp_max": 7152, "hp_pct": 100.0, "mana": 39263, "mana_max": 40605, "mana_pct": 96.7, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86, "error": 2},
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99}],
 "groups": ["attack", "healing"],
 "party_list": [{"name": "Some Knight", "hp": 99.2, "mana": 88.5, "conf": 0.99}],
 "battle_list": [{"name": "Stone Golem", "hp": 80.9, "conf": 0.99}]}
```

* `self`: `null` when no health bar was found. The numbers can be `null` when only the bar is readable (`hp_pct`).
* `position`: needs the map files of your own client and a visible minimap. `error` is the size of one map pixel in tiles:
  the real tile is between `x` and `x + error - 1` (the same for `y`). Zoom in on the minimap to get 1.
  Without the map files only `z` is given, from the floor slider.
* `creatures`: `id` stays the same while a creature is followed. `kind` is `monster`, `player` or `unknown`. `seen: false`
  means that the label was hidden in this frame, but the same creature was there before and after.
* `groups`: active cooldown groups: `attack`, `healing`, `support`, then `group 4` to `group 10` by their place in the row.
* `party_list` and `battle_list`: once per second. Long names are cut by the client ("Rotten Man-m...").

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
