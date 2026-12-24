from tibia_vod_reader import layout, pipeline, video
from tibia_vod_reader.reader import Known
from tibia_vod_reader.text import Scale


def test_names_of_a_long_video_are_learned_in_windows(monkeypatch):
    asked = []

    def fake(path, lay, o, a, b, known, n=40):
        asked.append((a, b, known['players']))
        return {'creatures': ['Rat'] if a < 1200 else ['Dragon', 'Aya'], 'players': known['players'] + (['Aya'] if a < 1200 else ['Bo']),
                'me': 'Aya' if a < 1200 else None, 'client': False}
    monkeypatch.setattr(pipeline, 'learn_names', fake)
    info = video.VideoInfo('x.mp4', 100, 50, 30., 3600., 'h264', None)
    lay = layout.Layout(100, 50, Scale(1., 1., .1), {})
    k = pipeline.all_names(info, lay, pipeline.Options(), 0., 3600., Known())
    assert [e for e, _ in k] == [1200., 2400., 3600.] and len(asked) == 3 and asked[1][2] == ['Aya']
    assert all(w.me == 'Aya' and w.players == ['Aya', 'Bo'] for _, w in k)
    assert [w.creatures for _, w in k] == [['Rat'], ['Dragon'], ['Dragon']]


def test_records_of_a_covered_client():
    frames = [{'t': 0., 'ok': 1., 'vitals': {'hp': 50, 'hp_max': 100, 'hp_pct': 50., 'mana': None, 'mana_max': None, 'mana_pct': None, 'conf': .9}},
              {'t': .5, 'ok': 0.}, {'t': 1., 'ok': 0.}, {'t': 1.5, 'ok': 1., 'vitals': None}]
    out = pipeline.records(frames, Known(), {'empty': {}, 'looks': {}}, pipeline.Options())
    assert [r['type'] for r in out] == ['frame', 'gap', 'frame'] and out[1]['end'] == 1.
    assert out[0]['self']['hp'] == 50 and out[2]['self'] is None
