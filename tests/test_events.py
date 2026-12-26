from tibia_vod_reader import events


def frame(t, talk=(), players=(), labels=(), pos=None):
    return {'t': t, 'talk': [(w, x, y, [(k, .9) for k in L]) for w, x, y, L in talk], 'players': dict(players), 'labels': list(labels), 'pos': pos}


def spells(F, me=None):
    return [(e['t'], e['who'], e['spell']) for e in events.casts(F, me)[0]]


def test_one_cast_is_one_event():
    F = [frame(0), *(frame(t / 2, [('A', 1, 1, ['exori'])], [('A', (1, 1))]) for t in range(1, 6)), frame(3)]
    assert spells(F) == [(.5, 'A', 'exori')]


def test_a_new_line_is_a_new_cast():
    A = [('A', (1, 1))]
    F = [frame(0), frame(.5, [('A', 1, 1, ['exori'])], A), frame(1., [('A', 1, 1, ['exori', 'exori'])], A), frame(1.5, [('A', 1, 1, ['exori', 'exori'])], A)]
    assert spells(F) == [(.5, 'A', 'exori'), (1., 'A', 'exori')]


def test_text_stays_on_the_floor_when_the_camera_moves():
    F = [frame(0), frame(.5, [('me', 0, 0, ['exura'])]), frame(1., [('me', -1, 0, ['exura'])]), frame(1.5, [('me', -2, 0, ['exura'])])]
    assert spells(F, 'me') == [(.5, 'me', 'exura')]
    assert [round(c[1]) for c in events.casts(F, 'me')[1]] == [0, 0, -1, -1]


def test_a_single_sighting_does_not_count():
    assert spells([frame(0), frame(.5, [('A', 1, 1, ['exori'])], [('A', (1, 1))]), frame(1.), frame(1.5)]) == []


def test_the_text_that_hides_the_label_of_its_speaker_counts():
    """The label was read in the picture before and is missing now, under the new text."""
    F = [frame(0, [], [('A', (3, 1))]), frame(.5, [('A', 3, .4, ['exori'])]), frame(1., [('A', 3, .4, ['exori'])], [('A', (3, 1))])]
    assert spells(F) == [(.5, 'A', 'exori')]
    F = [frame(0, [], [('A', (3, 1))]), frame(.5, [('A', -2, 1, ['exori'])]), frame(1., [('A', -2, 1, ['exori'])], [('A', (3, 1))])]
    assert spells(F) == []                                           # an old text, far from him


def test_a_player_can_walk_between_two_labels():
    """His label was not read in every picture: he can be some tiles away from the place that is known."""
    F = [frame(0, [], [('A', (3, 1))]), frame(.5, [('A', 1, 0, ['exori'])]), frame(1., [('A', 1, 0, ['exori'])], [('A', (1, 1))])]
    assert spells(F) == [(.5, 'A', 'exori')]
    F = [frame(0), frame(.5, [('A', 3, 0, ['exori'])], [('A', (4, 1))]), frame(1., [('A', 3, 0, ['exori'])], [('A', (4, 1))])]
    assert spells(F) == [(.5, 'A', 'exori')]


def test_impossible_repeat():
    E = [{'t': t, 'who': 'A', 'spell': 'exori gran'} for t in (0, 1., 7.)]
    assert [e['t'] for e in events.possible(E, {'exori gran': 6.})] == [0, 7.]


def test_when_the_words_were_not_there_yet():
    """``t_before`` is the last picture in which they could be read, not simply the one before."""
    P = [('A', (1, 1))]
    F = [{**frame(t / 2, [('A', 1, 1, ['exori'])] if t > 3 else [], P), 'clear': {'A': t != 3}} for t in range(8)]
    c, = events.casts(F)[0]
    assert (c['t'], c['t_before'], c['known'], c['seen']) == (2., 1., 2.5, 4)
    F = [{**frame(t / 2, [('A', 1, 1, ['exori'])] if t > 9 else [], P), 'clear': {'A': t < 2}} for t in range(14)]
    assert events.casts(F)[0][0]['t_before'] is None                 # too long ago
