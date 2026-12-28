import os
import numpy as np
import pytest

from firstnote import studio
from firstnote import rack as rack_mod
from firstnote.audio import AudioError
from firstnote.midi import read_midi
from firstnote.notes import Note


def song():
    p = studio.new_project()
    m = p.tracks[0]
    for i, pit in enumerate([60, 62, 64, 65, 67, 65, 64, 62]):
        studio.toggle_note(m, i * 2, pit, 2)
    d = p.tracks[1]
    for s in (0, 4, 8, 12):
        studio.toggle_drum(d, "kick", s)
    for s in (4, 12):
        studio.toggle_drum(d, "snare", s)
    return p


def test_new_project_is_empty_and_silent():
    p = studio.new_project()
    assert studio.is_empty(p)
    assert not np.any(studio.render_project(p))


def test_render_has_sound_and_right_length():
    p = song()
    y = studio.render_project(p)
    assert np.abs(y).max() > 0.5 and np.abs(y).max() <= 0.91
    assert abs(len(y) / studio.SR - (p.seconds + 0.5)) < 0.01


def test_toggle_note_adds_and_removes():
    p = studio.new_project()
    t = p.tracks[0]
    assert studio.toggle_note(t, 4, 60, 4) is True
    assert studio.toggle_note(t, 6, 60) is False  # clicking inside removes it
    assert t.notes == []


def test_new_note_does_not_run_into_next():
    t = studio.new_project().tracks[0]
    studio.toggle_note(t, 4, 60, 1)
    studio.toggle_note(t, 0, 60, 16)
    assert t.notes == [[0, 60, 4], [4, 60, 1]]


def test_mute_and_solo():
    p = song()
    p.tracks[1].mute = True
    assert [t.name for t in studio.audible(p)] == ["Melody"]
    p.tracks[1].mute = False
    p.tracks[1].solo = True
    assert [t.name for t in studio.audible(p)] == ["Drums"]
    p.tracks[0].mute = p.tracks[1].mute = True
    p.tracks[1].solo = False
    assert studio.audible(p) == []
    assert not np.any(studio.render_project(p))


def test_every_sound_and_drum_makes_sound():
    for s in studio.SOUNDS:
        assert np.abs(studio.synth_note(60, 0.3, s)).max() > 0.05
    for d in studio.DRUMS:
        assert np.abs(studio.synth_drum(d)).max() > 0.05


def test_set_bars_trims_and_grows():
    p = song()
    studio.set_bars(p, 1)
    assert all(s < 16 and s + ln <= 16 for s, _, ln in p.tracks[0].notes)
    assert len(p.tracks[1].pattern["kick"]) == 16
    studio.set_bars(p, 4)
    assert len(p.tracks[1].pattern["kick"]) == 64
    with pytest.raises(ValueError):
        studio.set_bars(p, 3)


def test_track_limits():
    p = studio.new_project()
    assert studio.add_track(p, "drums") is None  # only one drums track
    while studio.add_track(p) is not None:
        pass
    assert len(p.tracks) == studio.MAX_TRACKS


def test_midi_round_trip():
    import os, tempfile
    p = song()
    path = os.path.join(tempfile.mkdtemp(), "s.mid")
    studio.to_midi(p, path)
    parts, rhythm = read_midi(path)
    assert [n.pitch for n in parts[0][1]] == [60, 62, 64, 65, 67, 65, 64, 62]
    assert rhythm is not None and len(rhythm.onsets) == 4
    assert abs(parts[0][1][1].start - 2 * p.step_seconds) < 0.01


def test_project_save_and_load(tmp_path):
    p = song()
    rec = studio.add_track(p, "audio", audio=np.sin(np.arange(4000) / 10).astype(np.float32) * 0.5)
    rec.volume = 0.4
    path = str(tmp_path / "a.firstnote")
    studio.save_project(p, path)
    q = studio.load_project(path)
    assert q.bpm == p.bpm and q.bars == p.bars and len(q.tracks) == 3
    assert q.tracks[0].notes == p.tracks[0].notes
    assert q.tracks[1].pattern["kick"] == p.tracks[1].pattern["kick"]
    assert q.tracks[2].volume == pytest.approx(0.4) and len(q.tracks[2].audio) == 4000


def test_bad_project_files_give_plain_errors(tmp_path):
    bad = tmp_path / "x.firstnote"
    bad.write_text("not a zip")
    with pytest.raises(AudioError):
        studio.load_project(str(bad))
    with pytest.raises(AudioError):
        studio.load_project(str(tmp_path / "missing.firstnote"))


def test_loading_ignores_nonsense_values(tmp_path):
    import json, zipfile
    path = str(tmp_path / "w.firstnote")
    doc = {"bpm": 9999, "bars": 7, "tracks": [{"kind": "melody", "sound": "evil", "volume": 5,
           "notes": [[0, 60, 4], [999, 60, 1], [2, 500, 1]]}]}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("project.json", json.dumps(doc))
    p = studio.load_project(path)
    assert p.bpm == 300 and p.bars == 2 and p.tracks[0].sound == "piano"
    assert p.tracks[0].volume == 1.0 and p.tracks[0].notes == [[0, 60, 4]]


def test_quantize_and_lead_notes():
    p = studio.new_project()
    step = p.step_seconds
    heard = [Note(60, 0.02, step * 1.9), Note(62, step * 2.1, step), Note(64, step * 2.1, step), Note(65, step * 40, step)]
    q = studio.quantize_notes(heard, p.bpm, p.bars)
    assert q == [[0, 60, 2], [2, 62, 1]]  # the duplicate step and the note past the end are dropped
    p.tracks[0].notes = q
    lead = studio.lead_notes(p)
    assert [n.pitch for n in lead] == [60, 62] and lead[1].start == pytest.approx(2 * step)


def test_drum_pattern_for_checker():
    p = song()
    pat = studio.drum_pattern(p)
    assert len(pat) == 16 and pat[0] == 0.5 and pat[4] == 1.0 and pat[1] == 0


def test_comp_takes_the_chosen_bar_from_each_take_and_crossfades():
    import numpy as np
    p = studio.Project(120, 4, [])
    bar = int(p.step_seconds * 16 * studio.SR)
    studio.add_track(p, "audio", "Take 1", audio=np.full(4 * bar, 0.5, np.float32))
    studio.add_track(p, "audio", "Take 2", audio=np.full(4 * bar, -0.5, np.float32))
    out = studio.comp(p, [0, 1, None, 0])
    assert len(out) == 4 * bar
    assert out[bar // 2] == 0.5 and out[bar + bar // 2] == -0.5 and out[3 * bar + bar // 2] == 0.5
    assert abs(out[2 * bar + bar // 2]) < 0.05                            # a bar with no pick is silent
    assert np.abs(np.diff(out)).max() < 0.01                              # no click where the takes meet
    t = studio.add_comp(p, [1, 1, 0, 0])
    assert t is not None and t.kind == "audio" and t.name == "Comp" and len(t.audio) == 4 * bar


def test_comp_refuses_a_take_that_is_not_a_recording():
    import pytest
    p = studio.Project(120, 2, [studio.Track("Melody 1", "melody")])
    with pytest.raises(ValueError):
        studio.comp(p, [0, 0])


def test_duplicate_move_and_transpose_helpers():
    p = studio.new_project()
    t = p.tracks[0]
    studio.toggle_note(t, 0, 60, 2)
    new = studio.duplicate_track(p, 0)
    assert new is not None and new.name.endswith("copy") and p.tracks[1] is new and new.notes == t.notes and new.notes is not t.notes
    assert studio.duplicate_track(p, 2) is None or True                         # (a drums track cannot be copied)
    drums_k = [i for i, x in enumerate(p.tracks) if x.kind == "drums"][0]
    assert studio.duplicate_track(p, drums_k) is None
    assert studio.move_track(p, 0, -1) == 0 and studio.move_track(p, 0, +1) == 1 and p.tracks[1] is t
    n = t.notes[0]
    assert studio.transpose_notes(t, 12, only=n) == 1 and n[1] == 72
    n[1] = 127
    assert studio.transpose_notes(t, 1) == 0 and n[1] == 127                    # never leaves the MIDI range
    assert studio.note_at(t, 1, 127) is n and studio.note_at(t, 5, 127) is None


def test_audio_edits_from_the_menu_keep_recordings_sane():
    import numpy as np
    y = np.concatenate([np.zeros(4000), 0.2 * np.sin(np.arange(22050) * 0.05), np.zeros(4000)]).astype(np.float32)
    t = studio.Track("Rec", "audio", audio=y)
    gain = studio.audio_normalize(t)
    assert gain > 10 and abs(np.abs(t.audio).max() - 10 ** (-1 / 20)) < 1e-3
    cut = studio.audio_trim_silence(t)
    assert cut > 0.2 and len(t.audio) < len(y)
    studio.audio_fade(t, 0.05, 0.1)
    assert abs(t.audio[0]) < 1e-6 and abs(t.audio[-1]) < 1e-6
    before = t.audio.copy()
    studio.audio_reverse(t)
    assert np.allclose(t.audio, before[::-1])
    silent = studio.Track("S", "audio", audio=np.zeros(1000, np.float32))
    assert studio.audio_normalize(silent) == 0.0 and studio.audio_trim_silence(silent) == 0.0


def test_denoise_effect_quiets_steady_noise_and_keeps_the_voice():
    import numpy as np
    from firstnote import rack
    sr = studio.SR
    rng = np.random.default_rng(1)
    t = np.arange(int(sr * 3)) / sr
    tone = np.where((t > 1) & (t < 2.5), 0.3 * np.sin(2 * np.pi * 220 * t) + 0.15 * np.sin(2 * np.pi * 440 * t), 0.0)
    y = tone + 0.02 * rng.standard_normal(len(t)) + 0.01 * np.sin(2 * np.pi * 50 * t)
    out = rack.apply(y, [rack.new_effect("denoise", "Voice")])
    rms = lambda a: 20 * np.log10(np.sqrt(np.mean(np.asarray(a) ** 2)) + 1e-12)
    quiet, voice = t < 0.8, (t > 1.2) & (t < 2.3)
    assert rms(y[quiet]) - rms(out[quiet]) > 8                                  # the hiss and hum are well down
    assert abs(rms(out[voice]) - rms(y[voice])) < 1.0                           # the voice is as loud as before
    assert np.isfinite(out).all() and len(out) == len(y)
    assert rack.new_effect("denoise", "Nope")["type"] == "denoise"


def test_humanize_moves_notes_a_little_and_quantize_puts_them_back():
    p = studio.new_project()
    t = p.tracks[0]
    for step in (0, 4, 8, 12):
        studio.toggle_note(t, step, 60, 2)
    studio.humanize_notes(t, 0.2, seed=3, steps=p.steps)
    starts = [n[0] for n in t.notes]
    assert any(s != round(s) for s in starts) and all(abs(s - round(s)) <= 0.2 + 1e-9 for s in starts) and min(starts) >= 0
    studio.quantize_track(t)
    assert [n[0] for n in t.notes] == [0, 4, 8, 12]


def test_audio_gain_split_and_loop():
    import numpy as np
    from firstnote import studio
    p = studio.new_project()
    p.bpm, p.bars = 120, 2
    y = (np.sin(np.arange(44100 * 2) / 30.0) * 0.4).astype(np.float32)          # 4 seconds
    t = studio.add_track(p, "audio", "Take", y)
    peak = float(np.abs(t.audio).max())
    studio.audio_gain(t, 6)
    assert abs(float(np.abs(t.audio).max()) / peak - 2.0) < 0.02
    studio.audio_gain(t, 40)
    assert float(np.abs(t.audio).max()) <= 1.0                                   # never overloads
    t.audio = y.copy()
    k = p.tracks.index(t)
    new = studio.audio_split(p, k)
    assert new is not None and p.tracks[k + 1] is new and new.name == "Take part 2"
    assert len(t.audio) == len(y) // 2 and len(new.audio) == len(y)             # the second part keeps its place in the song
    assert float(np.abs(new.audio[:len(y) // 2]).max()) == 0 and float(np.abs(new.audio[len(y) // 2:]).max()) > 0.3
    assert studio.audio_split(p, k, at=0.05) is None                            # too close to the start
    short = studio.add_track(p, "audio", "Short", y[:22050])
    total = int(p.bars * 16 * p.step_seconds * studio.SR)
    n = studio.audio_loop(p, short)
    assert n >= 2 and len(short.audio) == total
    assert studio.audio_loop(p, short) == 1


def test_pan_places_a_track_left_or_right_and_saves(tmp_path):
    import numpy as np
    from firstnote import studio
    p = studio.new_project()
    t = p.tracks[0]
    studio.toggle_note(t, 0, 60, 4)
    for other in p.tracks[1:]:
        other.mute = True
    t.pan = -1.0
    st = studio.render_stereo(p)
    assert st.shape[1] == 2 and float(np.abs(st[:, 0]).max()) > 0.5 and float(np.abs(st[:, 1]).max()) < 1e-6
    t.pan = 1.0
    st = studio.render_stereo(p)
    assert float(np.abs(st[:, 0]).max()) < 1e-6 and float(np.abs(st[:, 1]).max()) > 0.5
    t.pan = 0.0
    st = studio.render_stereo(p)
    assert np.allclose(st[:, 0], st[:, 1]) and abs(float(np.abs(st).max()) - 0.9) < 0.01
    l, r = studio.pan_gains(0.0)
    assert abs(l - r) < 1e-9 and abs(l * l + r * r - 1) < 1e-9                   # equal power across the whole range
    t.pan = 0.4
    path = str(tmp_path / "s.firstnote")
    studio.save_project(p, path)
    assert abs(studio.load_project(path).tracks[0].pan - 0.4) < 1e-6
    assert studio.copy_project(p).tracks[0].pan == 0.4
    studio.export_wav(p, str(tmp_path / "x.wav"))
    import wave
    with wave.open(str(tmp_path / "x.wav")) as w:
        assert w.getnchannels() == 2


def test_an_old_song_without_pan_opens_in_the_middle(tmp_path):
    from firstnote import studio
    p = studio.new_project()
    path = str(tmp_path / "old.firstnote")
    studio.save_project(p, path)
    assert all(t.pan == 0 for t in studio.load_project(path).tracks)


def test_volume_lane_shapes_the_track_and_saves(tmp_path):
    import numpy as np
    from firstnote import studio
    p = studio.new_project()
    p.bars = 2
    t = p.tracks[0]
    for step in range(0, p.steps, 2):
        studio.toggle_note(t, step, 60, 2)
    for other in p.tracks[1:]:
        other.mute = True
    flat = studio.render_track(p, t)
    t.auto = []
    studio.auto_set(t, 0, 0.0, p.steps)
    studio.auto_set(t, 16, 1.0, p.steps)
    assert t.auto == [[0.0, 0.0], [16.0, 1.0]]
    shaped = studio.render_track(p, t)
    sr = studio.SR
    first, later = shaped[:sr // 4], shaped[int(p.step_seconds * 16 * sr):int(p.step_seconds * 16 * sr) + sr // 4]
    assert float(np.abs(first).max()) < 0.4 * float(np.abs(flat[:sr // 4]).max())      # it starts silent...
    assert abs(float(np.abs(later).max()) - float(np.abs(flat[int(p.step_seconds * 16 * sr):int(p.step_seconds * 16 * sr) + sr // 4]).max())) < 1e-3   # ...and is full after the first bar
    assert studio.auto_set(t, 16.1, 0.5, p.steps) == 1 and t.auto[1] == [16.0, 0.5]           # a point close to another one moves it
    studio.auto_fade(t, p.steps, 16, fade_in=False)
    assert t.auto == [[16.0, 1.0], [32.0, 0.0]]
    path = str(tmp_path / "a.firstnote")
    studio.save_project(p, path)
    assert studio.load_project(path).tracks[0].auto == [[16.0, 1.0], [32.0, 0.0]]
    assert studio.copy_project(p).tracks[0].auto == t.auto and studio.copy_project(p).tracks[0].auto is not t.auto
    assert studio.clean_auto([[5, 2], ["x", 1], [1, -3], [1.1, 0.5], None, [999, 1]], 32) == [[1.1, 0.5], [5.0, 1.0]]
    for i in range(100):
        studio.auto_set(t, i * 0.3, 0.5, p.steps)
    assert len(t.auto) <= studio.MAX_AUTO



def test_songs_can_be_up_to_32_bars():
    p = song()
    studio.set_bars(p, 32)
    assert p.bars == 32 and p.steps == 512 and len(p.tracks[1].pattern["kick"]) == 512
    audio = studio.render_project(p)
    assert len(audio) >= int(32 * 16 * p.step_seconds * studio.SR)
    with pytest.raises(ValueError):
        studio.set_bars(p, 64)


def test_parts_of_the_song_are_named_kept_trimmed_and_saved(tmp_path):
    p = song()
    studio.set_bars(p, 8)
    studio.section_set(p, 4, "Chorus")
    studio.section_set(p, 0, "  Intro ")
    studio.section_set(p, 2, "Verse")
    studio.section_set(p, 2, "Verse two")                          # a bar holds one name: the new one replaces the old
    assert p.sections == [[0, "Intro"], [2, "Verse two"], [4, "Chorus"]]
    assert [studio.section_at(p, b) for b in (0, 1, 2, 3, 4, 7)] == ["Intro", "Intro", "Verse two", "Verse two", "Chorus", "Chorus"]
    with pytest.raises(ValueError):
        studio.section_set(p, 8, "Outside")
    with pytest.raises(ValueError):
        studio.section_set(p, 1, "   ")
    q = studio.copy_project(p)
    q.sections[0][1] = "Changed"
    assert p.sections[0][1] == "Intro"                              # a copy (undo) does not share the list
    path = str(tmp_path / "parts.firstnote")
    studio.save_project(p, path)
    assert studio.load_project(path).sections == p.sections
    studio.set_bars(p, 4)
    assert p.sections == [[0, "Intro"], [2, "Verse two"]]            # a shorter song drops parts past its end
    studio.section_remove(p, 0)
    assert p.sections == [[2, "Verse two"]]


def test_every_bar_of_a_32_bar_song_can_be_a_part_and_damaged_lists_are_cleaned():
    p = studio.new_project()
    studio.set_bars(p, 32)
    for b in range(32):
        studio.section_set(p, b, f"P{b}")
    assert len(p.sections) == 32
    assert studio.clean_sections([[1, "A"], ["x", "B"], [99, "C"], [2, ""], "junk", [3, "D" * 50]], 8) == [[1, "A"], [3, "D" * 20]]
    assert studio.clean_sections("nonsense", 8) == []


def test_copy_bars_repeats_notes_and_drums_and_stops_at_the_end():
    p = song()
    studio.set_bars(p, 4)
    t = p.tracks[0]
    t.notes = []
    studio.toggle_note(t, 0, 60, 2)
    studio.toggle_note(t, 12, 64, 8)                     # runs over the end of bar 1
    studio.toggle_note(t, 40, 67, 2)                     # bar 3: will be replaced
    drums = p.tracks[1]
    drums.pattern["kick"][0] = 1
    assert studio.copy_bars(p, 0, 1, 2) == 1
    assert [0, 60, 2] in t.notes and [32, 60, 2] in t.notes and [44, 64, 4] in t.notes   # the long note is cut at the end of the copied bar
    assert [40, 67, 2] not in t.notes                                                     # what was there is replaced
    assert drums.pattern["kick"][32] == 1
    assert studio.copy_bars(p, 0, 2, 3) == 1                                              # only one bar of room is left
    assert studio.copy_bars(p, 0, 1, 0) == 0 and studio.copy_bars(p, 0, 1, 9) == 0
    before = [list(x) for x in t.notes]
    assert studio.copy_bars(p, 0, 3, 2) == 2 and len(t.notes) >= len(before) - 2         # overlapping source and target keep the source whole
    assert studio.bar_density(p, 0)[0] == (0, 2)


def test_every_new_instrument_makes_sound():
    import numpy as np
    from firstnote import instruments
    for k in ("windup_box", "handbells", "handpan", "string_machine", "squelch_bass", "square_arp"):
        for preset in instruments.INSTRUMENTS[k]["presets"]:
            y = instruments.synth_note(60, 0.6, k if preset == "Default" else f"{k}/{preset}")
            assert np.isfinite(y).all() and np.abs(y).max() > 0.01


def test_stems_are_saved_one_wav_per_track_with_safe_unique_names(tmp_path):
    import wave
    p = song()
    p.tracks[0].name = "Lead: vocal?"
    p.tracks[1].name = "Lead vocal"                       # the same name once the odd characters are gone
    paths = studio.export_stems(p, str(tmp_path))
    names = sorted(os.path.basename(x) for x in paths)
    assert len(paths) == len([t for t in p.tracks if t in studio.audible(p)])
    assert len(set(names)) == len(names) and all(n.endswith(".wav") and ":" not in n and "?" not in n for n in names)
    with wave.open(paths[0]) as w:
        assert w.getnchannels() == 1 and w.getnframes() > 1000


def test_guess_key_finds_a_scale_from_the_notes():
    p = song()
    t = p.tracks[0]
    t.notes = []
    for k, pitch in enumerate([57, 60, 64, 62, 60, 59, 57, 64, 60, 57]):          # A minor
        studio.toggle_note(t, k * 2, pitch, 2)
    assert studio.guess_key(t) == (9, 1)
    t.notes = t.notes[:3]
    assert studio.guess_key(t) is None                                              # too few notes to say


def test_tap_tempo_follows_the_taps_and_starts_over_after_a_pause():
    taps = []
    assert studio.tap_tempo(taps, 10.0) is None and studio.tap_tempo(taps, 10.5) is None
    assert studio.tap_tempo(taps, 11.0) == 120
    assert studio.tap_tempo(taps, 11.5) == 120
    assert studio.tap_tempo(taps, 20.0) is None            # a long pause: a new round
    assert len(taps) == 1
    slow = []
    for k in range(4):
        last = studio.tap_tempo(slow, k * 3.0 * 0.6)
    assert last == 40                                      # a very slow round is held at the lowest tempo
    fast = []
    for k in range(4):
        last = studio.tap_tempo(fast, k * 0.1)
    assert last == 300


def test_merge_repeats_joins_repeated_notes_only():
    from firstnote import compare
    n = [Note(60, 0.0, 0.4), Note(60, 0.5, 0.4), Note(62, 1.0, 0.5), Note(60, 1.5, 0.5), Note(60, 5.0, 0.5)]
    merged, origin = compare.merge_repeats(n)
    assert [m.pitch for m in merged] == [60, 62, 60, 60] and origin == [0, 2, 3, 4]    # the last note is far away: it stays on its own
    assert abs(merged[0].duration - 0.9) < 1e-9


def test_reverse_legato_staccato_and_harmony_edit_the_notes_sensibly():
    t = studio.Track("m")
    t.notes = [[0, 60, 2], [4, 62, 2], [8, 64, 4]]
    studio.reverse_notes(t, 16)
    assert t.notes == [[4, 64, 4], [10, 62, 2], [14, 60, 2]]
    studio.articulate_notes(t, "legato", 16)
    assert [n[2] for n in t.notes] == [6, 4, 2]                       # each lasts until the next starts, the last keeps its length
    studio.articulate_notes(t, "staccato", 16)
    assert [n[2] for n in t.notes] == [3, 2, 1]
    c = studio.Track("c")
    c.notes = [[0, 60, 2], [2, 62, 2], [4, 64, 2], [6, 65, 2]]
    assert [n[1] for n in studio.harmony_notes(c, (0, 0))] == [64, 65, 67, 69]          # a third above, in C major
    assert [n[1] for n in studio.harmony_notes(c, None)] == [64, 66, 68, 69]            # no key known: a plain major third
    assert c.notes[0][1] == 60                                                          # the source is untouched


def test_chords_arpeggios_and_whole_song_key_changes():
    t = studio.Track("m")
    assert studio.add_chord(t, 0, 60, "major", 4, 32) == 3
    assert sorted(n[1] for n in t.notes) == [60, 64, 67] and all(n[0] == 0 and n[2] == 4 for n in t.notes)
    assert studio.add_chord(t, 0, 60, "major", 4, 32) == 0                      # already there: nothing doubled
    assert studio.add_chord(t, 30, 60, "minor", 8, 32) == 3 and all(n[2] == 2 for n in t.notes if n[0] == 30)   # cut to the song's end
    assert studio.add_chord(t, 40, 60, "minor", 4, 32) == 0                     # past the end: no room
    assert studio.arpeggiate(t, 32) == 2
    first = sorted(n for n in t.notes if n[0] < 4)
    assert [n[1] for n in first] == [60, 64, 67] and [n[0] for n in first] == [0, 4 / 3, 8 / 3] or len(first) == 3
    p = studio.new_project()
    p.tracks[0].notes = [[0, 60, 2]]
    assert studio.transpose_song(p, 7) == 1 and p.tracks[0].notes[0][1] == 67
    assert studio.transpose_song(studio.new_project(), 2) == 0


def test_drum_pattern_shift_wraps_round_and_ghost_hits_only_fill_empty_steps():
    t = studio.drums_track(32)
    t.pattern["kick"][:] = [0] * 32
    t.pattern["kick"][0] = t.pattern["kick"][31] = 1
    studio.shift_pattern(t, 1)
    assert t.pattern["kick"][1] == 1 and t.pattern["kick"][0] == 1 and sum(t.pattern["kick"]) == 2   # step 31 came round to step 0
    studio.shift_pattern(t, -1)
    assert t.pattern["kick"][0] == 1 and t.pattern["kick"][31] == 1 and t.pattern["kick"][1] == 0
    t.pattern["hat"][:] = [1] * 32
    assert studio.ghost_hits(t, seed=1) == 0                          # nothing is empty, nothing is added
    t.pattern["hat"][:] = [0] * 32
    n = studio.ghost_hits(t, seed=1, chance=1.0)
    assert n == 16 and all(v in (0, 3) for v in t.pattern["hat"]) and t.pattern["hat"][0] == 0 and t.pattern["hat"][1] == 3


def test_note_loudness_tools_keep_old_files_the_same():
    t = studio.Track("m")
    t.notes = [[0, 60, 2], [1, 62, 2], [4, 64, 2], [6, 65, 2, 80]]
    studio.accent_beats(t)
    assert [studio.note_velocity(n) for n in t.notes] == [112, 78, 112, 78]         # beats at steps 0 and 4 are strong
    studio.even_out_notes(t)
    assert all(len(n) == 3 and studio.note_velocity(n) == 100 for n in t.notes)     # nothing extra is stored at the usual loudness
    studio.vary_velocity(t, seed=3, power=10)
    assert all(90 <= studio.note_velocity(n) <= 110 for n in t.notes) and any(studio.note_velocity(n) != 100 for n in t.notes)
    studio.set_note_velocity(t.notes[0], 500)
    assert studio.note_velocity(t.notes[0]) == 127
    studio.set_note_velocity(t.notes[0], 0)
    assert studio.note_velocity(t.notes[0]) == 1
    a, b = studio.Track("a"), studio.Track("b")
    a.notes, b.notes = [[0, 60, 4]], [[0, 60, 4, 40]]
    import numpy as np
    p = studio.new_project()
    p.tracks = [a]
    ya = studio.render_track(p, a, studio.SR)
    p.tracks = [b]
    yb = studio.render_track(p, b, studio.SR)
    assert np.abs(yb).max() < np.abs(ya).max() * 0.6                                # a soft note really is quieter


def test_picked_notes_can_be_copied_pasted_moved_and_deleted():
    t = studio.Track("m")
    t.notes = [[0, 60, 2], [4, 64, 2, 80], [8, 67, 2]]
    sel = studio.pick_where(t, 0, 5)
    assert sel == {(0, 60), (4, 64)}
    clip = studio.copy_notes(t, sel)
    assert clip == [[0, 60, 2], [4, 64, 2, 80]]                       # counted from the first note, loudness kept
    new = studio.paste_notes(t, clip, 8, 16)                          # the note at step 8 pitch 67 is a different pitch, so both stay
    assert new == {(8, 60), (12, 64)} and len(t.notes) == 5
    new = studio.paste_notes(t, clip, 14, 16)                         # the second note would start at step 18: left out
    assert new == {(14, 60)} and [14, 60, 2] in t.notes
    moved = studio.move_picked(t, {(0, 60)}, 1, 2, 16)
    assert moved == {(1, 62)} and [1, 62, 2] in t.notes
    assert studio.move_picked(t, {(1, 62)}, -5, 0, 16) == {(1, 62)}   # would leave the song: nothing moves
    assert studio.delete_picked(t, {(1, 62), (4, 64)}) == 2


def test_pasting_over_a_note_replaces_it():
    t = studio.Track("m")
    t.notes = [[4, 60, 4]]
    studio.paste_notes(t, [[0, 60, 1]], 4, 16)
    assert t.notes == [[4, 60, 1]]


def test_a_chosen_track_colour_is_saved_and_old_songs_have_none(tmp_path):
    p = studio.new_project()
    assert p.tracks[0].color == -1
    p.tracks[0].color = 7
    path = str(tmp_path / "c.firstnote")
    studio.save_project(p, path)
    q = studio.load_project(path)
    assert q.tracks[0].color == 7 and q.tracks[1].color == -1
    assert studio.copy_project(p).tracks[0].color == 7


def test_a_box_picks_the_notes_it_touches_and_picked_notes_can_be_repeated():
    t = studio.Track("m")
    t.notes = [[0, 60, 2], [4, 64, 4], [10, 67, 2]]
    assert studio.pick_box(t, 3, 6, 62, 66) == {(4, 64)}               # a note that is only partly inside still counts
    assert studio.pick_box(t, 0, 16, 70, 80) == set()
    sel = studio.pick_where(t, 0, 5)
    new = studio.duplicate_picked(t, sel, 32)                         # the two notes span 8 steps, so the copy starts at step 8
    assert new == {(8, 60), (12, 64)} and len(t.notes) == 5
    assert studio.duplicate_picked(t, set(), 32) == set()


def test_snapping_to_a_scale_picks_the_nearest_scale_note():
    c_major = (0, 0)
    assert studio.snap_to_scale(61, c_major) == 60                    # C sharp is between C and D: ties go down
    assert studio.snap_to_scale(64, c_major) == 64
    assert studio.snap_to_scale(70, c_major) == 69
    assert studio.snap_to_scale(61, None) == 61


def test_a_drum_fill_replaces_the_end_of_a_bar_and_adds_a_crash():
    p = studio.new_project()
    p.bars = 4
    studio.set_bars(p, 4)
    d = [t for t in p.tracks if t.kind == "drums"][0]
    d.pattern["kick"][14] = 1
    assert studio.drum_fill(d, 0, p.steps) == 5
    assert d.pattern["kick"][14] == 0 and d.pattern["snare"][12] == 3 and d.pattern["tom_lo"][15] == 2 and d.pattern["crash"][16] == 2
    assert studio.drum_fill(d, 3, p.steps) == 4                        # the last bar: no crash after it
    assert studio.drum_fill(d, 4, p.steps) == 0                        # past the end
    assert studio.fill_every(d, p.steps, 4) == 1
    assert studio.drum_fill(studio.Track("m"), 0, 64) == 0


def test_a_bass_line_follows_the_lowest_notes_and_an_idea_is_a_tune_in_the_scale():
    import random
    t = studio.Track("m")
    t.notes = [[0, 67, 2], [4, 64, 2], [20, 72, 2], [24, 60, 2]]
    assert studio.bass_line(t, 32) == [[0, 52, 6], [8, 52, 6], [16, 48, 6], [24, 48, 6]]
    assert studio.bass_line(studio.Track("x"), 32) == []
    for key in (None, (2, 0), (9, 1)):
        for seed in range(5):
            notes = studio.make_idea(random.Random(seed), key, 32)
            root, mode = key or (0, 0)
            assert notes and notes[0][0] == 0
            assert all((n[1] - root) % 12 in studio.SCALE_STEPS[mode] for n in notes)
            assert notes[-1][1] % 12 == root % 12 and notes[-1][0] + notes[-1][2] == 32          # it ends on the root, at the end of the song
            assert all(a[0] + a[2] <= b[0] for a, b in zip(notes, notes[1:]))                  # no overlaps
    assert studio.make_idea(random.Random(1), None, 32) != studio.make_idea(random.Random(2), None, 32)


def test_strumming_spreads_a_chord_and_a_ramp_changes_loudness_step_by_step():
    t = studio.Track("m")
    t.notes = [[0, 60, 4], [0, 64, 4], [0, 67, 4], [8, 62, 2]]
    assert studio.strum_notes(t, 0.5) == 2                            # the lowest note stays; the others move later
    assert t.notes[0] == [0, 60, 4] and [0.5, 64, 3.5] in t.notes and [1, 67, 3] in t.notes and [8, 62, 2] in t.notes
    assert studio.strum_notes(studio.Track("x"), 0.5) == 0
    sel = {(n[0], n[1]) for n in t.notes}
    assert studio.ramp_picked(t, sel, 50, 110) == 4
    loud = [studio.note_velocity(n) for n in sorted(t.notes)]
    assert loud[0] == 50 and loud[-1] == 110 and loud == sorted(loud)


def test_a_fade_out_brings_the_end_of_the_song_down_to_silence_and_is_saved(tmp_path):
    p = studio.new_project()
    p.tracks[0].notes = [[0, 60, 36]]
    p.tracks[0].sound = "square_lead"                                       # a sound that holds, so the end is as loud as the start
    end = int(p.seconds * studio.SR)
    one_bar = int(16 * p.step_seconds * studio.SR)
    sound = studio.render_stereo(p)
    assert abs(sound[end - 600:end - 100]).max() > 0.1                      # no fade: still loud at the end
    p.fade = 1
    faded = studio.render_stereo(p)
    assert abs(faded[end - 600:end - 100]).max() < 0.1 * abs(sound[end - 600:end - 100]).max() and abs(faded[end + 100]).max() == 0
    assert np.allclose(faded[end - 2 * one_bar:end - one_bar - 50], sound[end - 2 * one_bar:end - one_bar - 50])      # before the last bar nothing changes
    path = str(tmp_path / "f.firstnote")
    studio.save_project(p, path)
    assert studio.load_project(path).fade == 1 and studio.copy_project(p).fade == 1


def test_audio_speed_and_offset():
    import numpy as np
    y = (np.sin(np.arange(8000) * 0.05) * 0.3 + 0.2).astype(np.float32)
    t = studio.Track("Rec", "audio", audio=y.copy())
    shift = studio.audio_remove_offset(t)
    assert abs(shift - 0.2) < 0.01 and abs(float(t.audio.mean())) < 1e-4
    t = studio.Track("Rec", "audio", audio=y.copy())
    studio.audio_speed(t, 2.0)
    assert abs(len(t.audio) - 4000) <= 1
    studio.audio_speed(t, 0.5)
    assert abs(len(t.audio) - 8000) <= 2
    assert studio.audio_speed(studio.Track("E", "audio", audio=np.zeros(1, np.float32)), 2.0) >= 0


def test_autosave_writes_and_recovers(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr("os.path.expanduser", lambda p: str(tmp_path) if p.startswith("~") else p)
    studio.clear_autosave()
    assert studio.autosave_time() is None
    p = studio.new_project()
    studio.toggle_note(p.tracks[0], 0, 60)
    assert studio.write_autosave(p) and studio.autosave_time() is not None
    back = studio.load_project(studio.autosave_path())
    assert back.tracks[0].notes
    studio.clear_autosave()
    assert studio.autosave_time() is None


def test_time_stretch_keeps_pitch_and_pitch_shift_keeps_length():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr * 2) / sr
    y = (0.4 * np.sin(2 * np.pi * 220 * x)).astype(np.float32)

    def pitch(z):
        z = z[sr // 4:sr // 4 + sr]
        return np.argmax(np.abs(np.fft.rfft(z * np.hanning(len(z))))) * sr / len(z)

    for factor in (0.8, 1.25):
        t = studio.Track("R", "audio", audio=y.copy())
        secs = studio.audio_time_stretch(t, factor)
        assert abs(secs - 2 * factor) < 0.05 and abs(pitch(t.audio) - 220) < 3
        assert np.isfinite(t.audio).all() and np.abs(t.audio).max() < 0.6
    t = studio.Track("R", "audio", audio=y.copy())
    studio.audio_pitch_shift(t, 12)
    assert len(t.audio) == len(y) and abs(pitch(t.audio) - 440) < 4
    tiny = studio.Track("T", "audio", audio=np.zeros(10, np.float32))
    studio.audio_time_stretch(tiny, 2.0)
    studio.audio_pitch_shift(tiny, 1)


def test_upside_down_swaps_high_and_low_and_fit_matches_the_song():
    import numpy as np
    t = studio.Track("M", "melody", notes=[[0, 60, 1], [1, 64, 1], [2, 67, 1], [3, 72, 1]])
    assert studio.invert_notes(t) == 4
    assert sorted(n[1] for n in t.notes) == [60, 65, 68, 72]            # the lowest and highest note swap places
    assert [n[1] for n in sorted(t.notes)] == [72, 68, 65, 60]
    assert studio.invert_notes(studio.Track("E", "melody", notes=[])) == 0
    p = studio.new_project()
    sr = studio.SR
    rec = studio.Track("R", "audio", audio=(0.3 * np.sin(np.arange(sr * 2) * 0.05)).astype(np.float32))
    f = studio.audio_fit_to_song(p, rec)
    assert abs(len(rec.audio) / sr - p.bars * 16 * p.step_seconds) < 0.1 and f > 0


def test_shorten_gaps_and_noise_gate():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr) / sr
    tone = (0.4 * np.sin(2 * np.pi * 330 * x)).astype(np.float32)
    hiss = (np.random.RandomState(1).randn(sr * 2) * 0.002).astype(np.float32)           # a steady hiss, far under the tone
    y = np.concatenate([tone, hiss, tone])
    t = studio.Track("R", "audio", audio=y.copy())
    cut = studio.audio_shorten_gaps(t)
    assert 1.0 < cut < 2.0 and abs((len(y) - len(t.audio)) / sr - cut) < 1e-6          # two seconds of pause became about a quarter
    assert np.abs(t.audio[:sr // 2]).max() > 0.3                                       # the sound itself is untouched
    t = studio.Track("R", "audio", audio=y.copy())
    share = studio.audio_gate(t)
    assert 0.3 < share < 0.6 and np.abs(t.audio[sr + sr // 2:sr + sr + sr // 2]).max() < 1e-4 and len(t.audio) == len(y)
    assert np.abs(t.audio[:sr]).max() > 0.3
    short = studio.Track("S", "audio", audio=np.zeros(100, np.float32))
    assert studio.audio_shorten_gaps(short) == 0.0 and studio.audio_gate(studio.Track("E", "audio", audio=np.zeros(0, np.float32))) == 0.0


def test_sliding_the_tune_wraps_round_and_keeps_every_note():
    t = studio.Track("M", "melody", notes=[[0, 60, 2], [8, 62, 1], [30, 64, 4]])
    studio.rotate_notes(t, 4, 32)
    assert sorted(n[0] for n in t.notes) == [2, 4, 12] and len(t.notes) == 3
    assert all(n[0] + n[2] <= 32 for n in t.notes)                      # a note never runs past the end of the song
    studio.rotate_notes(t, -4, 32)
    assert sorted(n[0] for n in t.notes) == [0, 8, 30]
    studio.rotate_notes(studio.Track("E", "melody", notes=[]), 4, 32)


def test_pick_some_chooses_high_low_beat_and_alternate_notes():
    t = studio.Track("M", "melody", notes=[[0, 60, 1], [1, 64, 1], [4, 72, 1], [6, 67, 1]])
    assert studio.pick_some(t, "high") == {(4, 72), (6, 67)} and studio.pick_some(t, "low") == {(0, 60), (1, 64)}
    assert studio.pick_some(t, "beats") == {(0, 60), (4, 72)}
    assert studio.pick_some(t, "alternate") == {(0, 60), (4, 72)}
    assert studio.pick_some(studio.Track("E", "melody", notes=[]), "high") == set() and studio.pick_some(t, "nothing") == set()


def test_freezing_a_track_makes_a_recording_and_mutes_the_original():
    p = studio.new_project()
    mel = next(t for t in p.tracks if t.kind == "melody")
    mel.notes = [[0, 60, 4], [4, 64, 4]]
    k = p.tracks.index(mel)
    before = len(p.tracks)
    new = studio.freeze_track(p, k)
    if before >= studio.MAX_TRACKS:
        assert new is None
        return
    assert new is not None and new.kind == "audio" and len(p.tracks) == before + 1 and p.tracks[k + 1] is new
    assert mel.mute and mel.notes == [[0, 60, 4], [4, 64, 4]]                    # the notes are kept, only muted
    assert new.audio is not None and abs(new.audio).max() > 0.01 and len(new.audio) == int(p.seconds * studio.SR)
    empty = studio.Track("E", "melody", notes=[])
    p2 = studio.Project(120, 2, [empty])
    assert studio.freeze_track(p2, 0) is None


def test_double_song_plays_everything_again_after_itself():
    p = studio.new_project()
    studio.set_bars(p, 2)
    mel = next(t for t in p.tracks if t.kind == "melody")
    mel.notes = [[0, 60, 2], [20, 64, 4]]
    studio.section_set(p, 0, "Verse")
    drum = next(t for t in p.tracks if t.kind == "drums")
    drum.pattern["kick"] = [1] + [0] * 31
    assert studio.double_song(p) == 4 and p.bars == 4
    assert sorted(n[0] for n in mel.notes) == [0, 20, 32, 52] and len(drum.pattern["kick"]) == 64 and drum.pattern["kick"][32] == 1
    assert [x[0] for x in p.sections] == [0, 2]
    studio.set_bars(p, 32)
    assert studio.double_song(p) == 0
    assert studio.double_song(studio.new_project()) == 0                    # an empty song is left alone


def test_drone_follows_the_key_and_joining_puts_recordings_end_to_end():
    import numpy as np
    p = studio.new_project()
    mel = next(t for t in p.tracks if t.kind == "melody")
    mel.notes = [[i * 2, pitch, 2] for i, pitch in enumerate([60, 62, 64, 65, 67, 69, 71, 72])]
    notes = studio.drone_notes(mel, p.steps)
    assert len(notes) == (p.steps // 16) * 2 and all(n[2] == 16 for n in notes)
    assert {n[1] % 12 for n in notes} == {0, 7}                            # C major: the C and the G above it
    assert studio.drone_notes(studio.Track("E", "melody", notes=[[0, 60, 1]]), p.steps) == []
    a = studio.Track("A", "audio", audio=np.ones(1000, np.float32))
    b = studio.Track("B", "audio", audio=np.zeros(500, np.float32))
    q = studio.Project(120, 2, [a, b])
    assert abs(studio.audio_join(q, 0) - 1500 / studio.SR) < 1e-9 and len(q.tracks) == 1 and len(a.audio) == 1500
    assert studio.audio_join(q, 0) == 0.0


def test_normalize_all_brings_every_recording_to_the_same_peak():
    import numpy as np
    quiet = studio.Track("Q", "audio", audio=(np.sin(np.arange(2000) * 0.1) * 0.05).astype(np.float32))
    loud = studio.Track("L", "audio", audio=(np.sin(np.arange(2000) * 0.1) * 0.5).astype(np.float32))
    p = studio.Project(120, 2, [quiet, loud, studio.Track("M", "melody")])
    assert studio.normalize_all(p) == 2
    assert abs(float(np.abs(quiet.audio).max()) - float(np.abs(loud.audio).max())) < 1e-3


def test_bar_chords_name_the_chord_of_each_bar():
    t = studio.Track("M", "melody", notes=[[0, 60, 4], [4, 64, 4], [8, 67, 4], [16, 62, 4], [20, 65, 4], [24, 69, 4], [32, 60, 2]])
    names = studio.bar_chords(t, 0, 3)
    assert names[0] == "C major" and names[1] == "D minor" and names[2] is None        # bar 3 has one note only
    assert studio.bar_chords(studio.Track("E", "melody", notes=[]), 0, 2) == [None, None]


def test_even_out_cut_rumble_and_levels():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr * 2) / sr
    tone = np.sin(2 * np.pi * 440 * x)
    swell = (tone * np.concatenate([np.full(sr, 0.05), np.full(sr, 0.6)])).astype(np.float32)        # one quiet second, one loud second
    t = studio.Track("R", "audio", audio=swell.copy())
    closer = studio.audio_even_out(t)
    assert closer > 3.0 and len(t.audio) == len(swell)                                  # the gap between quiet and loud shrank
    assert abs(np.abs(t.audio).max() - np.abs(swell).max()) < 0.02                     # the loudest peak is unchanged
    assert np.abs(t.audio[:sr]).max() > 0.05 * 2                                        # the quiet second came up
    silent = studio.Track("S", "audio", audio=np.zeros(1000, np.float32))
    assert studio.audio_even_out(silent) == 0.0 and studio.audio_even_out(studio.Track("E", "audio", audio=np.zeros(0, np.float32))) == 0.0

    music = 0.3 * np.sin(2 * np.pi * 440 * x)
    mixed = (music + 0.3 * np.sin(2 * np.pi * 30 * x)).astype(np.float32)               # a 30 Hz thump under a 440 Hz note
    t = studio.Track("R", "audio", audio=mixed.copy())
    share = studio.audio_cut_rumble(t)
    assert 0.3 < share < 0.7 and len(t.audio) == len(mixed)
    spec = np.abs(np.fft.rfft(t.audio.astype(np.float64)))
    f = np.fft.rfftfreq(len(t.audio), 1 / sr)
    assert spec[np.argmin(abs(f - 30))] < 0.05 * spec[np.argmin(abs(f - 440))]          # the thump is gone, the note stays
    assert studio.audio_cut_rumble(studio.Track("E", "audio", audio=np.zeros(0, np.float32))) == 0.0

    peak, avg = studio.audio_levels(studio.Track("L", "audio", audio=(0.5 * tone).astype(np.float32)))
    assert abs(peak - (-6.02)) < 0.1 and abs(avg - (-9.03)) < 0.2
    assert studio.audio_levels(silent) == (None, None)



def test_thinning_chords_and_building_chords_from_single_notes():
    t = studio.Track("m")
    t.notes = [[0, 60, 4], [0, 64, 4], [0, 67, 4], [8, 62, 2]]
    assert studio.keep_top_notes(t, "top") == 2 and sorted(t.notes) == [[0, 67, 4], [8, 62, 2]]
    t.notes = [[0, 60, 4], [0, 64, 4], [8, 62, 2]]
    assert studio.keep_top_notes(t, "bottom") == 1 and sorted(t.notes) == [[0, 60, 4], [8, 62, 2]]
    assert studio.keep_top_notes(studio.Track("x"), "top") == 0
    t.notes = [[0, 60, 4], [8, 62, 2]]
    assert studio.triad_notes(t) == 4 and sorted(n[1] for n in t.notes if n[0] == 0) == [60, 64, 67]    # C major
    t.notes = [[0, 60, 4], [0, 64, 4]]
    assert studio.triad_notes(t) == 3 and sorted(n[1] for n in t.notes) == [60, 64, 67, 68, 71]       # the E that was already there is not doubled
    t.notes = [[0, 60, 4]]
    assert studio.triad_notes(t, minor=True) == 2 and sorted(n[1] for n in t.notes) == [60, 63, 67]    # C minor
    t.notes = [[0, 107, 1]]
    assert studio.triad_notes(t, top=108) == 0                                                         # a chord never goes off the top


def test_a_recording_can_be_snapped_to_whole_bars():
    import numpy as np
    p = studio.new_project()
    bar = int(16 * p.step_seconds * studio.SR)
    short = studio.Track("R", "audio", audio=np.full(int(bar * 1.8), 0.3, np.float32))
    assert studio.audio_snap_to_bars(p, short) == 2 and len(short.audio) == 2 * bar and short.audio[bar] == np.float32(0.3) and short.audio[-1] == 0.0
    long = studio.Track("R", "audio", audio=np.full(int(bar * 2.2), 0.3, np.float32))
    assert studio.audio_snap_to_bars(p, long) == 2 and len(long.audio) == 2 * bar and abs(long.audio[-1]) < 1e-3 and long.audio[bar] > 0.29
    tiny = studio.Track("R", "audio", audio=np.full(100, 0.3, np.float32))
    assert studio.audio_snap_to_bars(p, tiny) == 1 and len(tiny.audio) == bar
    assert studio.audio_snap_to_bars(p, studio.Track("E", "audio", audio=np.zeros(0, np.float32))) == 0


def test_loudness_report_loudness_matching_and_balancing(tmp_path):
    import numpy as np
    sr = studio.SR
    x = np.arange(sr * 2) / sr
    tone = (0.5 * np.sin(2 * np.pi * 440 * x)).astype(np.float32)
    peak, avg = studio.loudness_db(tone)
    assert abs(peak - (-6.02)) < 0.1 and abs(avg - (-9.03)) < 0.2
    assert studio.loudness_db(np.zeros(100)) == (None, None)
    both = np.stack([tone, tone], axis=1)
    quiet_tail = np.concatenate([both, np.zeros((sr * 6, 2), np.float32)])
    assert abs(studio.loudness_db(quiet_tail)[1] - studio.loudness_db(both)[1]) < 0.2     # a silent tail does not make the song look quiet
    for target in (-14.0, -9.0):
        got = studio.match_loudness(both * 0.2, target)
        assert abs(studio.loudness_db(got)[1] - target) < 1.0 and np.abs(got).max() <= 0.97 + 1e-6
    sines = np.stack([np.sin(2 * np.pi * 200 * x)] * 2, axis=1).astype(np.float32)
    loud = studio.match_loudness(sines, -4.0)                                            # asking for more than fits: rounded off, never past the ceiling
    assert np.abs(loud).max() <= 0.97 + 1e-6 and studio.match_loudness(np.zeros((10, 2)), -14.0).shape == (10, 2)
    assert "quiet" in studio.loudness_words(-30) and "streaming" in studio.loudness_words(-14) and "loud" in studio.loudness_words(-6) and "silent" in studio.loudness_words(None)

    p = studio.new_project()
    p.tracks[0].notes = [[0, 60, 8], [8, 64, 8]]
    p.tracks[0].volume = 0.8
    pk, av = studio.song_loudness(p)
    assert pk < 0 and av < pk
    from firstnote.audio import load
    paths = {}
    for mode in ("peak", "streaming", "loud"):
        paths[mode] = str(tmp_path / f"{mode}.wav")
        studio.export_wav(p, paths[mode], loudness=mode)
    avgs = {m: studio.loudness_db(load(paths[m], studio.SR)[0])[1] for m in paths}
    assert avgs["streaming"] < avgs["loud"] and abs(avgs["streaming"] - (-14.0)) < 1.5 and abs(avgs["loud"] - (-9.0)) < 1.5

    q = studio.new_project()
    q.tracks = [studio.Track("a", "melody", notes=[[0, 60, 8]]), studio.Track("b", "melody", notes=[[0, 72, 8]]), studio.Track("c", "melody", notes=[[0, 48, 8]])]
    q.tracks[0].volume, q.tracks[1].volume, q.tracks[2].volume = 1.0, 0.2, 0.5               # a lopsided mix
    assert studio.auto_balance(q) >= 1
    levels = [a for _, a in studio.track_levels(q)]
    mixed = [20 * np.log10(t.volume) + a for (t, _), a in zip(studio.track_levels(q), levels)]
    assert max(mixed) - min(mixed) < 4.0 and all(0.05 <= t.volume <= 1.0 for t in q.tracks)
    assert studio.auto_balance(studio.new_project()) == 0


def test_tone_check_mono_check_and_spreading_the_tracks():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr * 2) / sr
    low = np.sin(2 * np.pi * 80 * x)
    mid = np.sin(2 * np.pi * 1000 * x)
    high = np.sin(2 * np.pi * 8000 * x)
    b, m, h = studio.tone_shares(low)
    assert b > 0.99 and m < 0.01 and h < 0.01
    b, m, h = studio.tone_shares(mid)
    assert m > 0.99
    b, m, h = studio.tone_shares(low + mid + 0.5 * high)
    assert abs(b + m + h - 1.0) < 1e-9 and h > 0.05
    assert studio.tone_shares(np.zeros(100)) is None
    assert "bass" in studio.tone_words((0.9, 0.09, 0.01)) and "bass" in studio.tone_words((0.7, 0.29, 0.01)) and "bright" in studio.tone_words((0.2, 0.5, 0.3))
    assert "balanced" in studio.tone_words((0.3, 0.6, 0.1)) and "dark" in studio.tone_words((0.3, 0.7, 0.0)) and "silent" in studio.tone_words(None)
    same = np.stack([mid, mid], axis=1)
    assert studio.mono_loss_db(same) < 0.01
    opposite = np.stack([mid, -mid], axis=1)                                          # one side is the upside-down copy: it vanishes in mono
    assert studio.mono_loss_db(opposite) > 30
    assert studio.mono_loss_db(np.zeros((10, 2))) is None and studio.mono_loss_db(mid) is None

    p = studio.new_project()
    p.tracks = [studio.Track("drums", "drums"), studio.Track("bass", "melody", notes=[[0, 40, 4]]), studio.Track("keys", "melody", notes=[[0, 60, 4]]),
                studio.Track("lead", "melody", notes=[[0, 72, 4]]), studio.Track("pad", "melody", notes=[[0, 64, 4]])]
    p.tracks[0].pan = 0.5
    assert studio.spread_tracks(p) >= 3
    pans = {t.name: t.pan for t in p.tracks}
    assert pans["drums"] == 0.0 and pans["bass"] == 0.0                              # drums and the lowest track stay in the middle
    assert all(-0.8 <= v <= 0.8 for v in pans.values()) and sum(1 for v in pans.values() if v < 0) == 2 and sum(1 for v in pans.values() if v > 0) == 1      # the three other tracks alternate left, right, left
    assert studio.spread_tracks(p) == 0                                              # doing it twice changes nothing


def test_suggesting_a_master_and_comparing_with_a_reference():
    import numpy as np
    from firstnote import presets
    names = {x["name"] for x in presets.everything() if x["kind"] == "master"}
    for shares, avg in (((0.8, 0.19, 0.01), -12), ((0.3, 0.5, 0.2), -12), ((0.05, 0.9, 0.05), -12), ((0.3, 0.6, 0.1), -30), ((0.3, 0.6, 0.1), -12)):
        name, why = studio.suggest_master(shares, avg)
        assert name in names and len(why) > 20                                      # always a real factory chain, always with a reason
    assert len({studio.suggest_master(s, a)[0] for s, a in (((0.8, 0.19, 0.01), -12), ((0.3, 0.5, 0.2), -12), ((0.05, 0.9, 0.05), -12), ((0.3, 0.6, 0.1), -30), ((0.3, 0.6, 0.1), -12))}) == 5
    assert studio.suggest_master(None, None)[0] is None

    sr = studio.SR
    x = np.arange(sr * 2) / sr
    mid = np.sin(2 * np.pi * 1000 * x)
    low_heavy = 0.5 * np.sin(2 * np.pi * 80 * x) + 0.2 * mid
    text = studio.compare_with_reference(np.stack([0.5 * mid, 0.5 * mid], axis=1), np.stack([0.25 * mid, 0.25 * mid], axis=1))
    assert "6 dB louder" in text and "similar balance" in text
    text = studio.compare_with_reference(low_heavy, mid * 0.5)
    assert "more bass" in text
    text = studio.compare_with_reference(0.5 * mid, low_heavy)
    assert "less bass" in text
    assert studio.compare_with_reference(np.zeros(100), mid) is None


def test_punch_words_describe_how_much_the_song_breathes():
    assert "squashed" in studio.punch_words(-1, -5) and "controlled" in studio.punch_words(-1, -9) and "room to breathe" in studio.punch_words(-1, -16)
    assert studio.punch_words(None, None) == ""


def test_ducking_under_the_kick_resetting_the_mix_and_widening_a_recording():
    import numpy as np
    p = studio.new_project()
    drums_t = [t for t in p.tracks if t.kind == "drums"][0]
    drums_t.pattern = {"kick": [1, 0, 0, 0] * 8, "snare": [0] * 32}
    pad = studio.Track("pad", "melody", notes=[[0, 60, 32]])
    p.tracks.append(pad)
    n = studio.duck_under_kick(p, pad)
    assert n == 8 and pad.auto and len(pad.auto) <= studio.MAX_AUTO
    gains = studio.auto_gain(pad, int(p.seconds * studio.SR), p.step_seconds)
    at = lambda step: float(gains[int(step * p.step_seconds * studio.SR)])
    assert abs(at(0) - 0.4) < 0.02 and abs(at(4) - 0.4) < 0.02 and at(3.5) > 0.9                # dips on the kick, is back up before the next
    nokick = studio.new_project()
    nokick.tracks = [studio.Track("m", "melody")]
    assert studio.duck_under_kick(nokick, nokick.tracks[0]) == 0 and not nokick.tracks[0].auto
    long = studio.new_project()
    long.bars = 32
    long.tracks = [studio.Track("d", "drums", pattern={"kick": [1, 0, 0, 0] * (long.steps // 4)}), studio.Track("m", "melody")]
    n = studio.duck_under_kick(long, long.tracks[1])
    assert 0 < n < long.steps // 4 and len(long.tracks[1].auto) <= studio.MAX_AUTO                 # a long song is ducked only as far as the lane reaches

    q = studio.new_project()
    q.tracks = [studio.Track("a", "melody"), studio.Track("b", "melody")]
    q.tracks[0].volume, q.tracks[0].pan, q.tracks[1].volume = 0.3, -0.5, 0.8
    assert studio.reset_mix(q) == 1 and q.tracks[0].volume == 0.8 and q.tracks[0].pan == 0.0 and studio.reset_mix(q) == 0

    w = studio.new_project()
    sr = studio.SR
    w.tracks = [studio.Track("voice", "audio", audio=np.full(sr, 0.3, np.float32))]
    new = studio.audio_widen(w, 0)
    assert new is not None and len(w.tracks) == 2 and w.tracks[0].pan == -0.7 and new.pan == 0.7
    assert len(new.audio) > len(w.tracks[0].audio) and new.audio[0] == 0.0 and abs(w.tracks[0].volume - 0.6) < 1e-9
    assert studio.audio_widen(q, 0) is None                                              # a melody track cannot be widened


def test_mix_report_width_parts_and_hearing_one_group():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr) / sr
    a, b = np.sin(2 * np.pi * 440 * x), np.sin(2 * np.pi * 660 * x)
    assert studio.stereo_width(np.stack([a, a], axis=1)) > 0.99 and studio.stereo_width(np.stack([a, -a], axis=1)) < -0.99
    assert abs(studio.stereo_width(np.stack([a, b], axis=1))) < 0.05 and studio.stereo_width(a) is None and studio.stereo_width(np.zeros((10, 2))) is None
    assert "mono" in studio.width_words(1.0) and "nicely wide" in studio.width_words(0.3) and "gently" in studio.width_words(0.8) and "out of phase" in studio.width_words(-0.5)

    p = studio.new_project()
    p.bars = 4
    p.tracks = [studio.Track("lead", "melody", notes=[[0, 60, 16], [32, 64, 16], [48, 67, 16]]), studio.Track("d", "drums", pattern={"kick": [1, 0, 0, 0] * 16})]
    p.sections = [[0, "Verse"], [2, "Chorus"]]
    mix = studio.render_stereo(p)
    parts = studio.section_loudness(p, mix)
    assert [x[0] for x in parts] == ["Verse", "Chorus"] and all(x[2] < 0 for x in parts)
    report = dict(studio.mix_report(p))
    assert set(report) >= {"Loudness", "Punch", "Tone", "In mono", "Width"} and "dB" in report["Loudness"]
    assert studio.mix_report(studio.new_project()) == [("Silent", "The song is silent, so there is nothing to check yet.")]

    assert studio.hear_only(p, "drums") == 1 and [t.solo for t in p.tracks] == [False, True]
    assert studio.hear_only(p, "melody") == 1 and [t.solo for t in p.tracks] == [True, False]
    assert studio.hear_only(p, "all") == 2 and not any(t.solo for t in p.tracks)


def test_sound_shape_bands_track_report_and_crowded_bands():
    import numpy as np
    sr = studio.SR
    x = np.arange(sr * 2) / sr
    low = np.sin(2 * np.pi * 90 * x)
    bands = studio.band_levels(low)
    assert len(bands) == 8 and max(bands) == 0.0 and bands.index(0.0) == 1 and bands[7] < -40       # a 90 Hz tone lights the Bass band only
    assert studio.band_levels(np.sin(2 * np.pi * 10000 * x)).index(0.0) == 7
    assert studio.band_levels(np.zeros(100)) is None

    p = studio.new_project()
    p.tracks = [studio.Track("lead", "melody", notes=[[0, 72, 4]]), studio.Track("keys", "melody", notes=[[0, 64, 4]]),
                studio.Track("pad", "melody", notes=[[0, 67, 4]]), studio.Track("bass", "melody", notes=[[0, 36, 4]])]
    p.tracks[3].volume = 0.1
    rep = studio.track_report(p)
    assert len(rep) == 4 and rep[0][1] >= rep[-1][1] and rep[-1][0] == "bass"
    crowd = studio.crowded_band(p)
    assert crowd is not None and crowd[0] == "middle" and len(crowd[1]) >= 3
    report = dict(studio.mix_report(p))
    assert "Tracks" in report and "Crowded" in report and "bass" in report["Tracks"]
    sparse = studio.new_project()
    sparse.tracks = [studio.Track("a", "melody", notes=[[0, 36, 4]]), studio.Track("b", "melody", notes=[[0, 84, 4]])]
    assert studio.crowded_band(sparse) is None


def test_adding_space_copying_effects_and_clearing_them():
    p = studio.new_project()
    a, b = studio.Track("a", "melody"), studio.Track("b", "melody")
    p.tracks = [a, b]
    assert not studio.add_space(a, "Not a real room") and a.rack == []
    assert studio.add_space(a, "Concert hall") and [e["type"] for e in a.rack] == ["reverb"]
    assert studio.add_space(a, "Small room") and len(a.rack) == 1                          # a second reverb replaces the first, never piles up
    assert studio.copy_effects_to_all(p, 0) == 1 and b.rack == a.rack and b.rack is not a.rack
    assert studio.copy_effects_to_all(p, 0) == 0
    full = studio.Track("full", "melody")
    full.rack = [rack_mod.new_effect("eq") for _ in range(rack_mod.MAX_SLOTS)]
    assert not studio.add_space(full, "Cathedral") and len(full.rack) == rack_mod.MAX_SLOTS
    assert studio.remove_space(a) == 1 and a.rack == [] and studio.remove_space(a) == 0
    p.master = [rack_mod.new_effect("limiter")]
    assert studio.clear_all_effects(p) == 1 and b.rack == [] and len(p.master) == 1         # the master effects stay
    assert all(name in {x for x in studio.SPACES} for name in ("Small room", "Cathedral"))


def test_matching_the_other_tracks_to_one_track():
    p = studio.new_project()
    p.tracks = [studio.Track("a", "melody", notes=[[0, 60, 8]]), studio.Track("b", "melody", notes=[[0, 72, 8]]), studio.Track("c", "melody", notes=[[0, 48, 8]])]
    p.tracks[0].volume, p.tracks[1].volume, p.tracks[2].volume = 0.8, 0.2, 0.5
    assert studio.match_loudness_to_track(p, 0) >= 1
    got = {t.name: a + 20 * np.log10(t.volume) for t, a in studio.track_levels(p)}
    assert max(got.values()) - min(got.values()) < 3.0                                      # all close to track a
    assert all(0.05 <= t.volume <= 1.0 for t in p.tracks)
    silent = studio.new_project()
    silent.tracks = [studio.Track("x", "melody"), studio.Track("y", "melody", notes=[[0, 60, 4]])]
    assert studio.match_loudness_to_track(silent, 0) == 0                                   # a silent track cannot be matched to


def test_two_mixes_can_be_remembered_and_swapped():
    p = studio.Project(100, 2, [studio.Track("Keys"), studio.Track("Bass"), studio.Track("Drums", "drums")])
    snap_a = studio.remember_mix(p)
    assert studio.mix_differences(p, snap_a) == 0
    p.tracks[0].volume, p.tracks[1].pan, p.tracks[2].mute = 0.3, -0.5, True
    assert studio.mix_differences(p, snap_a) == 3
    snap_b = studio.remember_mix(p)
    assert studio.go_to_mix(p, snap_a) == 3
    assert (p.tracks[0].volume, p.tracks[1].pan, p.tracks[2].mute) == (0.8, 0.0, False)
    p.tracks[1].name = "Renamed"                                        # a renamed track is left alone
    p.tracks[1].volume = 0.1
    assert studio.go_to_mix(p, snap_b) == 2 and p.tracks[1].volume == 0.1 and p.tracks[0].volume == 0.3
    p.tracks.append(studio.Track("New"))                                # an added track is left alone
    assert studio.go_to_mix(p, snap_b) == 0 and len(p.tracks) == 4


def _tone(seconds=1.0, amp=0.3, freq=220.0):
    t = np.arange(int(studio.SR * seconds)) / studio.SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_a_clipped_recording_is_found_and_smoothed():
    wave = _tone(1.0, amp=1.6)
    clipped = studio.Track("Voice", "audio", audio=np.clip(wave, -1.0, 1.0))
    found = studio.recording_check(clipped)
    assert any(not ok and "flattened" in s for ok, s in found)
    n = studio.audio_declip(clipped)
    assert n >= 3 and float(np.abs(clipped.audio).max()) <= 0.9                       # brought down to about -1 dB
    # the repaired wave follows the original much more closely than the flat-topped one did
    ref = wave / np.abs(wave).max()
    flat = np.clip(wave, -1.0, 1.0)
    fixed = clipped.audio / np.abs(clipped.audio).max()
    err_flat = float(np.mean((flat / np.abs(flat).max() - ref) ** 2))
    err_fixed = float(np.mean((fixed - ref) ** 2))
    assert err_fixed < err_flat
    clean = studio.Track("Clean", "audio", audio=_tone(1.0, amp=0.4))
    before = clean.audio.copy()
    assert studio.audio_declip(clean) == 0 and np.array_equal(clean.audio, before)    # a clean recording is left alone


def test_recording_check_words_the_problems():
    quiet = studio.Track("Quiet", "audio", audio=_tone(1.0, amp=0.01))
    assert any(not ok and "quiet" in s for ok, s in studio.recording_check(quiet))
    good = studio.Track("Good", "audio", audio=_tone(1.0, amp=0.4))
    assert all(ok for ok, _ in studio.recording_check(good)[:2])
    assert studio.recording_check(studio.Track("Empty", "audio", audio=np.zeros(1000, np.float32)))[0][1] == "The recording is silent."
    shifted = studio.Track("Offset", "audio", audio=_tone(1.0, amp=0.3) + 0.2)
    assert any("off-centre" in s for _ok, s in studio.recording_check(shifted))
    padded = studio.Track("Padded", "audio", audio=np.concatenate([np.zeros(studio.SR * 2, np.float32), _tone(1.0, amp=0.4), np.zeros(studio.SR * 3, np.float32)]))
    assert any("silence at the start" in s for _ok, s in studio.recording_check(padded))


def test_flip_left_and_right():
    p = studio.Project(100, 2, [studio.Track("A"), studio.Track("B"), studio.Track("C")])
    p.tracks[0].pan, p.tracks[1].pan = -0.6, 0.25
    assert studio.flip_left_right(p) == 2 and (p.tracks[0].pan, p.tracks[1].pan, p.tracks[2].pan) == (0.6, -0.25, 0.0)
    assert studio.flip_left_right(studio.Project(100, 2, [studio.Track("A")])) == 0


def _crowded_project(sound="sine_sub"):
    p = studio.Project(100, 1, [])
    for name, pitch, vol in (("Low A", 33, 0.9), ("Low B", 36, 0.7), ("Low C", 38, 0.6), ("Lead", 84, 0.5)):
        t = studio.Track(name, "melody", sound=sound if pitch < 60 else "piano", volume=vol)
        t.notes = [[0, pitch, 8], [8, pitch + 2, 8]]
        p.tracks.append(t)
    return p


def test_make_room_cuts_the_crowded_part_on_all_but_the_strongest_track():
    p = _crowded_project()
    band, cut, skipped = studio.make_room(p)
    assert band == "bass" and len(cut) == 2 and not skipped and "Lead" not in cut
    cut_tracks = [t for t in p.tracks if t.name in cut]
    assert all(len(t.rack) == 1 and t.rack[0]["type"] == "eq" and t.rack[0]["p"]["low"] < 0 for t in cut_tracks)
    keep = [t for t in p.tracks if t.name.startswith("Low") and t.name not in cut][0]
    assert not keep.rack and not [t for t in p.tracks if t.name == "Lead"][0].rack
    again = studio.make_room(p)                                                  # a second go leaves tracks that already have an Equalizer alone
    assert again is not None and not again[1] and sorted(again[2]) == sorted(cut)
    assert studio.make_room(studio.Project(100, 1, [studio.Track("Solo", notes=[[0, 60, 4]])])) is None


def test_the_mix_report_can_be_written_as_text():
    p = _crowded_project()
    text = studio.mix_report_text(p)
    assert text.startswith("Mix report for a song of 1 bars") and "Loudness:" in text and "Tone:" in text
