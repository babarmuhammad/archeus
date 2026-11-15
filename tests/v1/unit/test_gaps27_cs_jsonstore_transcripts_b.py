"""T-2072 - probes for claude_sessions/jsonstore.py, transcripts.py and cluster_spec.py.

Existing coverage this file does not repeat: tests/test_gaps6_claude_sessions_jsonstore.py,
tests/v1/unit/test_gaps27_cs_paths_jsonstore_a.py, tests/test_gaps6_claude_sessions_transcripts.py,
tests/test_primitives.py, tests/test_gaps27_transcript_store_a.py, tests/test_gaps24_cluster_spec_a.py,
tests/v1/unit/test_gaps27_cluster_spec_a.py, tests/test_gaps6_claude_sessions_store_a.py.

jsonstore.py:
 1. :38,:48-49,:80  a NUL byte in the path: load() must return the default, but the
                    quarantine's os.replace raises ValueError out of it (strict xfail)
 2. :38-51          the same NUL path with quarantine=False returns the default and
                    touches nothing
 3. :40-58          two loads of one corrupt file in one process: the second sees it
                    absent, answers the default, adds no event and keeps the first mark
 4. :40-51,:83      a quarantined read is recorded in last_corruption and never in
                    unreadable; a refused move is recorded as '' and is not unreadable
                    either (the contract a diskgc check of last_corruption relies on)
 5. :40,:41         a UTF-16 file (BOM FF FE) is quarantined with its bytes kept, not
                    decoded and not rewritten
 6. :41             NaN and Infinity literals parse; a duplicate key keeps the last value
 7. :41,:48         2e5 nested '[' is a RecursionError caught as corruption, not a crash
 8. :80,:76-79      the quarantine name sits beside the file, also for a relative path

transcripts.py:
 9. :37-48,:55      invalid UTF-8 inside a line becomes U+FFFD; the neighbouring records
                    are untouched
10. :41-48          CRLF through iter_json: every object yields, no trailing CR survives
11. :51-55          scalar and array lines are skipped, and a 100000-deep line is skipped
                    while the line after it still yields
12. :37-38          a NUL byte in the path: a missing transcript is [], not a ValueError
                    (strict xfail)
13. :79-89          session_files on a regular file answers []
14. :89             session_files with a negative limit drops the oldest name silently
                    (strict xfail)
15. store.py:190-191 a NUL or '..' session id is refused with ValueError before any join
16. transcript.py   an ESC/CSI/OSC sequence in a transcript text is inert after
                    render.clean(), so the terminal never acts on it

cluster_spec.py (the module has no spec loader, so there is no cyclic-spec surface):
17. :282-285        a huge finite radius, a huge negative radius and a 400-digit int
                    radius land on the level their sign or size implies
18. :293-295        the same for the seed: a huge int and a huge float read as seed 0
19. :282-285        lod_for(True) answers a level instead of refusing the bool (strict xfail)
20. :293-295        family_for(True) answers violet instead of refusing the bool (strict xfail)

Seams: events.record is replaced so no event store is touched; every file lives under
tmp_path; no subprocess, no network, no real home directory.
"""

import json
import os

import pytest

from claude_sessions import cluster_spec as CS
from claude_sessions import events, jsonstore, render, store, transcript, transcripts


@pytest.fixture(autouse=True)
def quiet_events(monkeypatch):
    log = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: log.append((a, k)) or True)
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()
    yield log
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()


def _key(path):
    return os.path.abspath(str(path))


def _corrupt_names(folder):
    return sorted(n for n in os.listdir(folder) if '.corrupt-' in n)


@pytest.mark.xfail(strict=True, reason=(
    "jsonstore.py:80 os.replace raises ValueError for a NUL byte, and _quarantine catches "
    "only OSError, so load() raises (reached via :40 open and :48-49) instead of returning "
    "the default"))
def test_a_nul_in_the_path_still_returns_the_default(tmp_path):
    bad = str(tmp_path / 'state\x00.json')
    assert jsonstore.load(bad, {'d': 1}, expect=dict) == {'d': 1}


def test_a_nul_in_the_path_without_quarantine_returns_the_default(tmp_path):
    bad = str(tmp_path / 'state\x00.json')
    assert jsonstore.load(bad, {'d': 1}, expect=dict, quarantine=False) == {'d': 1}
    assert _corrupt_names(tmp_path) == []
    assert not jsonstore.last_corruption


def test_two_loads_of_one_corrupt_file_keep_the_first_mark_and_add_no_event(tmp_path, quiet_events):
    p = tmp_path / 'graph.json'
    p.write_text('{"half": ', encoding='utf-8')
    jsonstore.load(str(p), expect=dict)
    first = jsonstore.last_corruption[_key(p)]
    assert len(quiet_events) == 1

    assert jsonstore.load(str(p), {'d': 2}, expect=dict) == {'d': 2}
    assert jsonstore.last_corruption[_key(p)] == first
    assert len(quiet_events) == 1
    assert _corrupt_names(tmp_path) == ['graph.json.corrupt-%s' % first.rsplit('-', 1)[1]]


def test_a_quarantined_read_is_a_mark_and_never_an_unreadable_path(tmp_path):
    p = tmp_path / 'state.json'
    p.write_text('{"half": ', encoding='utf-8')
    jsonstore.load(str(p), expect=dict)
    assert jsonstore.last_corruption[_key(p)] == os.path.join(
        str(tmp_path), _corrupt_names(tmp_path)[0])
    assert _key(p) not in jsonstore.unreadable


def test_a_refused_quarantine_is_recorded_empty_and_is_not_unreadable_either(tmp_path, monkeypatch):
    p = tmp_path / 'state.json'
    p.write_text('{"half": ', encoding='utf-8')

    def refuse(src, dst):
        raise PermissionError(13, 'synthetic denial', src)
    monkeypatch.setattr(os, 'replace', refuse)

    assert jsonstore.load(str(p), expect=dict) == {}
    assert jsonstore.last_corruption[_key(p)] == ''
    assert _key(p) not in jsonstore.unreadable
    assert p.read_text(encoding='utf-8') == '{"half": '


def test_a_utf16_file_is_quarantined_with_its_bytes_kept_and_never_rewritten(tmp_path):
    p = tmp_path / 'settings.json'
    raw = '{"theme": "dark"}'.encode('utf-16')
    p.write_bytes(raw)

    assert jsonstore.load(str(p), {'theme': 'light'}, expect=dict) == {'theme': 'light'}
    assert not p.exists()
    (moved,) = _corrupt_names(tmp_path)
    assert (tmp_path / moved).read_bytes() == raw


def test_nan_and_infinity_literals_parse_and_a_duplicate_key_keeps_the_last(tmp_path):
    p = tmp_path / 'n.json'
    p.write_text('{"a": NaN, "b": Infinity, "c": 1, "c": 2}', encoding='utf-8')
    got = jsonstore.load(str(p), expect=dict)
    assert got['a'] != got['a']
    assert got['b'] == float('inf')
    assert got['c'] == 2


def test_two_hundred_thousand_nested_brackets_are_quarantined_not_raised(tmp_path):
    p = tmp_path / 'deep.json'
    p.write_text('[' * 200_000, encoding='utf-8')
    assert jsonstore.load(str(p), [9], expect=list) == [9]
    assert not p.exists()
    assert len(_corrupt_names(tmp_path)) == 1


def test_the_quarantine_name_sits_beside_a_relative_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'rel.json').write_text('{"x": ', encoding='utf-8')
    dest = jsonstore._quarantine('rel.json')
    assert os.path.dirname(os.path.abspath(dest)) == str(tmp_path)
    assert os.path.basename(dest).startswith('rel.json.corrupt-')


def test_invalid_utf8_inside_a_line_becomes_replacement_text_and_neighbours_survive(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'{"t": "a\xffb"}\n{"t": 2}\n')
    assert list(transcripts.iter_json(str(p))) == [{'t': 'a�b'}, {'t': 2}]


def test_crlf_transcript_through_iter_json_yields_every_object_without_a_cr(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'{"n": 1}\r\n{"n": 2}\r\n\r\n{"n": 3}\r\n')
    got = list(transcripts.iter_json(str(p)))
    assert got == [{'n': 1}, {'n': 2}, {'n': 3}]


def test_scalar_and_array_lines_are_skipped_and_a_deep_line_does_not_stop_the_read(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_text('"s"\n42\nnull\n[1]\n' + '[' * 100_000 + '\n{"k": 1}\n', encoding='utf-8')
    assert list(transcripts.iter_json(str(p))) == [{'k': 1}]


@pytest.mark.xfail(strict=True, reason=(
    "transcripts.py:37 open is caught for OSError only, so a NUL byte in the path raises ValueError "
    "out of iter_json instead of reading as a missing transcript"))
def test_a_nul_in_the_transcript_path_is_a_missing_transcript_not_a_raise(tmp_path):
    assert list(transcripts.iter_json(str(tmp_path / 'x\x00.jsonl'))) == []


def test_session_files_on_a_regular_file_answers_empty(tmp_path):
    f = tmp_path / 'not-a-folder'
    f.write_text('x', encoding='utf-8')
    assert transcripts.session_files(str(f)) == []


@pytest.mark.xfail(strict=True, reason=(
    "transcripts.py:89 names[:limit] with a negative limit slices off the oldest name "
    "silently; it neither answers nothing nor the whole folder"))
def test_a_negative_session_file_limit_does_not_silently_drop_a_name(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    for i, n in enumerate(['a', 'b', 'c']):
        f = folder / (n + '.jsonl')
        f.write_text('{}\n', encoding='utf-8')
        os.utime(f, (1000 + i, 1000 + i))
    names = transcripts.session_files(str(folder))
    assert names == ['c.jsonl', 'b.jsonl', 'a.jsonl']
    assert transcripts.session_files(str(folder), limit=-1) in ([], names)


@pytest.mark.parametrize('sid', ['a\x00b', '../../secret', 'a/b'])
def test_a_nul_or_traversing_session_id_is_refused_before_any_join(tmp_path, sid):
    with pytest.raises(ValueError):
        store.transcript_path(str(tmp_path), sid)


def test_escape_sequences_in_a_transcript_text_are_inert_after_clean(tmp_path):
    p = tmp_path / 's.jsonl'
    text = 'ok\x1b[2J\x1b]0;owned\x07 end'
    p.write_text(json.dumps({'type': 'assistant', 'message': {'role': 'assistant',
                 'content': [{'type': 'text', 'text': text}]}}) + '\n', encoding='utf-8')
    (msg,) = transcript.iter_transcript(str(p))
    assert msg['text'] == text
    assert render.clean(msg['text']) == 'ok end'


def test_huge_finite_and_big_int_radii_land_on_the_level_their_size_implies():
    assert CS.lod_for(1e308) == 2
    assert CS.lod_for(-1e308) == 0
    assert CS.lod_for(10 ** 400) == 2
    assert CS.lod_for(-(10 ** 400)) == 0


def test_huge_finite_and_big_int_seeds_read_as_their_fractional_part_of_zero():
    zero = CS.family_for(0.0)
    assert CS.family_for(10 ** 400) == zero
    assert CS.family_for(1e300) == zero
    assert CS.family_for(-1e300) == zero


@pytest.mark.xfail(strict=True, reason=(
    "cluster_spec.py:282-285 lod_for(True) answers level 2: a bool radius is accepted "
    "where None and '0.5' are refused"))
def test_a_bool_radius_is_refused_like_the_other_wrong_types():
    with pytest.raises((TypeError, ValueError)):
        CS.lod_for(True)


@pytest.mark.xfail(strict=True, reason=(
    "cluster_spec.py:293-295 family_for(True) answers violet: a bool seed is accepted "
    "where None and '0.5' are refused"))
def test_a_bool_seed_is_refused_like_the_other_wrong_types():
    with pytest.raises((TypeError, ValueError)):
        CS.family_for(True)
