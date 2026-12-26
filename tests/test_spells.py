from tibia_vod_reader import spells


def test_every_line_has_a_group_and_vocations():
    T = spells.spell_table()
    assert len(T) > 180 and all(s.group in spells.GROUP_COOLDOWN and s.cooldown > 0 and s.vocations for s in T.values())
    assert {v for s in T.values() for v in s.vocations} == {'knight', 'paladin', 'sorcerer', 'druid', 'monk'}
    assert T['exori gran'] == spells.Spell(6., 'attack', 2., ('knight',))
    assert T['exura sio'].group == 'healing' and T['utito tempo'].group == 'support'


def test_spells_with_a_second_group_keep_the_cooldown_of_the_main_group():
    T = spells.spell_table()
    for w in ('exevo ulus tera', 'exori max flam', 'exevo max mort', 'exori amp vis'):
        assert (T[w].group, T[w].group_cooldown) == ('attack', 2.), w


def test_the_largest_attack_spells_block_the_group_for_4_seconds():
    T = spells.spell_table()
    assert {w for w, s in T.items() if s.group == 'attack' and s.group_cooldown == 4.} == {f'exevo gran mas {e}' for e in ('flam', 'frigo', 'tera', 'vis')}


def test_own_lines_need_two_columns(tmp_path):
    p = tmp_path / 'my.txt'
    p.write_text('# mine\nexori novo\t12\nexura nova\t3\nutevo novo\nexevo novo\t9\tsupport\t4\tmonk,druid\n', 'utf-8')
    assert spells.spell_table(p) == {'exori novo': (12., 'attack', 2., ()), 'exura nova': (3., 'healing', 1., ()), 'utevo novo': (2., 'support', 2., ()),
                                     'exevo novo': (9., 'support', 4., ('monk', 'druid'))}
    assert spells.spell_book(p)['exori novo'] == 12.


def test_the_target_of_a_spell():
    assert spells.parts('exura sio "Some Knight"') == ('exura sio', 'Some Knight')
    assert spells.parts('exura sio "A "B" <c>"') == ('exura sio', 'A "B" <c>')
    assert spells.parts('exori gran') == ('exori gran', None) == spells.parts('exori gran "')
