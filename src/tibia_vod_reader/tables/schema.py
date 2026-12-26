"""The tables of one hunt: names, types, units and meaning of all columns.  Writer, reader, documentation and checks all use this file."""
from __future__ import annotations

VERSION = '1.1.0'                                                    # of the tables, not of the program
NEVER = 2**31 - 1                                                    # known_ms of a row that no program without the future could have
PEOPLE = 99                                                          # entity numbers 1 to 99 are people, all others start at 1000
ROLES = 'knight', 'paladin', 'druid', 'sorcerer', 'monk'

# table -> [(column, type, unit, may be null, meaning)]
T: dict[str, list[tuple[str, str, str, int, str]]] = {
    'sources': [
        ('source', 'int16', '', 0, 'number of the recording inside this hunt'),
        ('kind', 'str', '', 0, "video: read from a picture; game_log: lines of the game's Server Log and chat, when another program added them"),
        ('viewer', 'int32', 'entity', 1, 'whose screen it is'),
        ('t0_ms', 'int32', 'ms', 0, 'first instant, hunt time'),
        ('t1_ms', 'int32', 'ms', 0, 'last instant, hunt time'),
        ('step_ms', 'int32', 'ms', 1, 'nominal time between two readings; null when irregular'),
        ('offset_ms', 'int32', 'ms', 0, 'hunt time = time in the source + offset'),
        ('offset_err_ms', 'int32', 'ms', 1, 'half width of the error of the offset'),
        ('delay_ms', 'int32', 'ms', 1, 'median time from the game event to its first record in this source, when it was measured'),
        ('made_by', 'str', '', 0, 'program and version')],
    'people': [
        ('entity', 'int32', '', 0, '1 to 99; the same number in all tables of this hunt'),
        ('person', 'str', '', 0, 'pseudonym, the same person in all hunts of the data set'),
        ('role', 'str', '', 1, 'knight | paladin | druid | sorcerer | monk'),
        ('level', 'int32', 'level', 1, 'at the start of the hunt'),
        ('party', 'bool', '', 1, 'member of the party'),
        ('own_source', 'int16', '', 1, 'source that shows his own screen')],
    'entities': [
        ('entity', 'int32', '', 0, '1 to 99 people, 1000 and up all others; a number is never used again in the hunt'),
        ('kind', 'str', '', 0, 'person | monster | summon (creature of a player) | npc | unknown'),
        ('species', 'str', '', 1, 'name of the creature'),
        ('id_scope', 'str', '', 0, 'creature: one number for the whole life; track: one number until it was lost, the same creature can come back '
                                   'with another one; sighting: one number for each picture, no identity')],
    'frames': [
        ('frame', 'int32', '', 0, 'number of the reading'),
        ('source', 'int16', '', 0, ''),
        ('t_ms', 'int32', 'ms', 0, 'hunt time'),
        ('client', 'bool', '', 0, 'the game client was visible'),
        ('view', 'bool', '', 0, 'the game window was read: an empty list of creatures means none was found'),
        ('x', 'int32', 'tile', 1, 'place of the viewer'),
        ('y', 'int32', 'tile', 1, ''),
        ('z', 'int16', 'floor', 1, ''),
        ('place', 'str', '', 1, 'map: read now; carried: last map place plus own steps; local: steps from the start of the segment'),
        ('place_err', 'int16', 'tile', 1, 'the true tile is in x..x+err, y..y+err'),
        ('segment', 'int32', '', 0, 'places of two segments cannot be compared (gap, jump, floor)')],
    'positions': [
        ('frame', 'int32', '', 0, 'row of frames'),
        ('source', 'int16', '', 0, ''),
        ('t_ms', 'int32', 'ms', 0, 'hunt time of the picture'),
        ('entity', 'int32', '', 0, ''),
        ('x', 'int32', 'tile', 1, 'in the system of frames.place'),
        ('y', 'int32', 'tile', 1, ''),
        ('z', 'int16', 'floor', 1, ''),
        ('dx', 'int16', 'tile', 1, 'from the viewer, east is positive'),
        ('dy', 'int16', 'tile', 1, 'from the viewer, south is positive'),
        ('hp_pct', 'float32', '%', 1, 'health bar, null when it was not read'),
        ('facing', 'str', '', 1, 'N | E | S | W'),
        ('obs', 'str', '', 0, 'seen: read in this frame; bridged: hidden here, filled in because it was seen again later; listed: only in a list, '
                              'without a picture, can be old'),
        ('conf', 'float32', '0..1', 1, ''),
        ('known_ms', 'int32', 'ms', 0, 'first instant at which a program without the future could have this row')],
    'vitals': [
        ('t_ms', 'int32', 'ms', 0, ''),
        ('source', 'int16', '', 0, ''),
        ('entity', 'int32', '', 0, ''),
        ('hp', 'int32', 'points', 1, ''),
        ('hp_max', 'int32', 'points', 1, ''),
        ('hp_pct', 'float32', '%', 1, ''),
        ('mana', 'int32', 'points', 1, ''),
        ('mana_max', 'int32', 'points', 1, ''),
        ('mana_pct', 'float32', '%', 1, ''),
        ('via', 'str', '', 0, 'own_bar | party_list | log'),
        ('conf', 'float32', '0..1', 1, ''),
        ('known_ms', 'int32', 'ms', 0, '')],
    'events': [
        ('event', 'int32', '', 0, 'number'),
        ('kind', 'str', '', 0, 'cast | cooldown | use | amount | equip | say | hit | heal | mana | xp | death | loot | number | target | attacker | cut | '
                               'message | result | in_area | step ...'),
        ('t_ms', 'int32', 'ms', 0, 'best estimate'),
        ('lo_ms', 'int32', 'ms', 0, 'it happened after this instant'),
        ('hi_ms', 'int32', 'ms', 0, 'and not later than this one'),
        ('known_ms', 'int32', 'ms', 0, 'first instant at which a program without the future could have this row'),
        ('source', 'int16', '', 0, ''),
        ('actor', 'int32', 'entity', 1, 'who did it; null: not read'),
        ('name', 'str', '', 1, 'spell words, item, slot'),
        ('group', 'str', '', 1, 'attack | healing | support'),
        ('target', 'int32', 'entity', 1, ''),
        ('value', 'float64', '', 1, 'amount: points, items, creatures'),
        ('x', 'int32', 'tile', 1, ''),
        ('y', 'int32', 'tile', 1, ''),
        ('origin', 'str', '', 0, 'observed | derived (made from other rows)'),
        ('conf', 'float32', '0..1', 1, ''),
        ('detail', 'str', '', 1, 'JSON object with the fields of this kind only')],
    'counters': [
        ('t_ms', 'int32', 'ms', 0, ''),
        ('source', 'int16', '', 0, ''),
        ('panel', 'str', '', 0, ''),
        ('name', 'str', '', 0, 'label as on the screen; for the line of a member of Party Hunt: damage | healing | balance, with the member in entity'),
        ('entity', 'int32', '', 1, 'line of a player'),
        ('value', 'float64', '', 1, ''),
        ('text', 'str', '', 1, 'when it is not a number'),
        ('conf', 'float32', '0..1', 1, ''),
        ('known_ms', 'int32', 'ms', 0, '')],
    'coverage': [
        ('entity', 'int32', '', 1, 'null: the whole view'),
        ('channel', 'str', '', 0, 'position | monsters | hp | mana | attack | healing | support | cooldown | party hunt | ...'),
        ('source', 'int16', '', 0, ''),
        ('t0_ms', 'int32', 'ms', 0, 'the interval is t0 < t <= t1'),
        ('t1_ms', 'int32', 'ms', 0, ''),
        ('state', 'str', '', 0, 'read: no row means it did not happen (but see miss); not_seen: the source ran, this one was out of view or hidden; '
                                'not_read: it was on the screen, the reader failed'),
        ('miss', 'float32', '0..1', 1, 'share that the reader misses while the state is read, when it was measured'),
        ('known_ms', 'int32', 'ms', 1, 'null: known as it happens; a number: the state of the whole interval is known only then')],
}


def markdown(table: str) -> str:
    """The rows of docs/TABLES.md for one table."""
    return '\n'.join(['| Column | Type | Unit | Null | Meaning |', '|---|---|---|---|---|',
                      *(f'| `{c}` | {t} | {u} | {"yes" if n else ""} | {m.replace("|", ",").replace(" ,", ",")} |' for c, t, u, n, m in T[table])])
