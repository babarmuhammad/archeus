"""Gap probes for claude_sessions/worklog.py (T-1818).

Probes the branches no existing worklog test pins: transcript lines that are truncated,
malformed, CRLF, BOM-prefixed or of the wrong type (worklog.py:150-173, transcripts.py:48-54);
the 120-character summary boundary and carriage returns in titles (worklog.py:153, 183);
the digest budget, file-list, placeholder and n boundaries (worklog.py:266-289); the
timestamp paths of _ago, _fresh and apply_ttl, including epoch zero, future and invalid
dates (worklog.py:58-90, 252-261); quarantine of a corrupt or wrong-typed worklog.json
(worklog.py:38-41, jsonstore.py:39-54); the CAP boundary of add_entry and save_worklog
(worklog.py:44-55); empty session ids and an in-process interleaved writer
(worklog.py:48-54, worklog_hook.py:49); the partial-stats try block (worklog.py:227-246).
Seams: worklog.worklog_path and events.record are redirected under tmp_path; the clock is
frozen for time.time and time.mktime where a boundary depends on it; transcripts are real
files under tmp_path; sessions.get_session_stats and stats._sum_usage are replaced in one
probe. No subprocess, no socket, no real home.
"""

import calendar
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import events, sessions, stats, worklog

NOW = 1_800_000_000
HEADER = '## Recent work (archeus — last sessions)'


@pytest.fixture
def wl(monkeypatch, tmp_path):
    path = tmp_path / 'worklog.json'
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(path))
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    return path


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(worklog.time, 'time', lambda: float(NOW))
    monkeypatch.setattr(worklog.time, 'mktime', lambda st: calendar.timegm(st))


@pytest.fixture
def clock_utc_plus_two(monkeypatch):
    monkeypatch.setattr(worklog.time, 'time', lambda: float(NOW))
    monkeypatch.setattr(worklog.time, 'mktime', lambda st: calendar.timegm(st) - 7200)


def _stamp(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def _user(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text}}


def _edit(path):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': path}}]}}


def _result(content=None, error=True):
    block = {'type': 'tool_result'}
    if content is not None:
        block['content'] = content
    if error:
        block['is_error'] = True
    return {'type': 'user', 'message': {'role': 'user', 'content': [block]}}


def _transcript(tmp_path, *records):
    tp = tmp_path / 't.jsonl'
    tp.write_text('\n'.join(json.dumps(r) for r in records), encoding='utf-8')
    return str(tp)


def _write_log(path, entries):
    path.write_text(json.dumps(entries), encoding='utf-8')


def test_truncated_last_line_is_skipped_and_summary_survives(tmp_path):
    """Leans on worklog.py:150-161 (first good user text) and transcripts.py:52-54
    (a line that fails json.loads is skipped, not raised)."""
    tp = tmp_path / 't.jsonl'
    tp.write_text(json.dumps(_user('Refactor the loader module')) + '\n'
                  '{"type":"assistant","mess', encoding='utf-8')
    summary, files, marks = worklog.summarize_transcript(str(tp), str(tmp_path))
    assert summary == 'Refactor the loader module'
    assert files == []
    assert marks['outcome'] == ''


def test_malformed_line_in_middle_does_not_stop_later_edits(tmp_path):
    """Leans on transcripts.py:52-54 (bad line skipped) and worklog.py:167-173 (the
    Edit after the bad line still records its file, relative to root)."""
    root = tmp_path / 'proj'
    tp = tmp_path / 't.jsonl'
    tp.write_text('\n'.join([
        json.dumps(_user('Refactor the loader module')),
        'not json {',
        json.dumps(_edit(str(root / 'src' / 'a.py'))),
    ]), encoding='utf-8')
    summary, files, marks = worklog.summarize_transcript(str(tp), str(root))
    assert summary == 'Refactor the loader module'
    assert files == ['src/a.py']
    assert marks['outcome'] == 'ok'


def test_crlf_and_bom_transcript_parses_like_lf(tmp_path):
    """Leans on transcripts.py:48 (leading BOM stripped per line) and text-mode
    universal newlines, so CRLF rows parse; worklog.py:150-173 reads the rows."""
    root = tmp_path / 'proj'
    tp = tmp_path / 't.jsonl'
    body = (json.dumps(_user('Refactor the loader module')) + '\r\n'
            + json.dumps(_edit(str(root / 'a.py'))) + '\r\n')
    tp.write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    summary, files, _marks = worklog.summarize_transcript(str(tp), str(root))
    assert summary == 'Refactor the loader module'
    assert files == ['a.py']


def test_missing_and_empty_transcript_give_empty_result(tmp_path):
    """Leans on transcripts.py:36-39 (an unopenable file yields nothing) and
    worklog.py:122-192 (no rows leaves every field at its default)."""
    empty = tmp_path / 'empty.jsonl'
    empty.write_text('', encoding='utf-8')
    expected = ('', [], {'tool_errors': 0, 'last_error': '', 'outcome': ''})
    assert worklog.summarize_transcript(str(tmp_path / 'missing.jsonl'), '') == expected
    assert worklog.summarize_transcript(str(empty), '') == expected


def test_failed_result_with_no_content_has_empty_last_error(tmp_path):
    """Leans on worklog.py:177-182 (is_error counted with no content key) and
    worklog.py:195-205 (_err_text returns '' for a missing value)."""
    tp = _transcript(tmp_path, _user('Refactor the loader module'), _result(None))
    _summary, _files, marks = worklog.summarize_transcript(tp, '')
    assert marks == {'tool_errors': 1, 'last_error': '', 'outcome': 'error'}


@pytest.mark.parametrize('length, expected', [
    (120, 'a' * 120),
    (121, 'a' * 117 + '…'),
])
def test_summary_boundary_at_120_characters(tmp_path, length, expected):
    """Leans on worklog.py:183-185 (a summary of exactly 120 is kept whole; 121 is cut
    to 117 characters plus an ellipsis)."""
    tp = _transcript(tmp_path, {'type': 'ai-title', 'title': 'a' * length})
    assert worklog.summarize_transcript(tp, '')[0] == expected


def test_user_text_as_block_list_is_the_summary(tmp_path):
    """Leans on worklog.py:157-161 with sessions.py:21-32: the real Claude Code shape
    keeps its text in a list of blocks, not a string."""
    record = {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'text', 'text': 'Refactor the loader module'}]}}
    tp = _transcript(tmp_path, record)
    assert worklog.summarize_transcript(tp, '')[0] == 'Refactor the loader module'


def test_message_given_as_a_string_yields_no_summary(tmp_path):
    """Leans on worklog.py:155-164: a message that is not a dict contributes no role,
    no content and no summary, and does not raise."""
    tp = _transcript(tmp_path, {'type': 'user', 'message': 'Refactor the loader module'})
    assert worklog.summarize_transcript(tp, '')[0] == ''


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:153 keeps a whitespace-only ai-title truthy, and worklog.py:183 then strips it to an empty summary instead of falling through to the first user text")
def test_whitespace_only_title_falls_through_to_first_user_text(tmp_path):
    """Leans on worklog.py:153 (a whitespace title is kept as the title) and :183
    (title or first_user picks it, then strip leaves an empty summary)."""
    tp = _transcript(tmp_path, _user('Fix the parser bug now'),
                     {'type': 'ai-title', 'title': '   '})
    assert worklog.summarize_transcript(tp, '')[0] == 'Fix the parser bug now'


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:183 replaces only newline characters, so a carriage return survives into the digest line")
def test_carriage_return_in_title_is_collapsed(tmp_path):
    """Leans on worklog.py:183: only \\n is replaced, so a \\r survives into a digest
    line that render_digest builds one line at a time."""
    tp = _transcript(tmp_path, {'type': 'ai-title', 'title': 'line one\r\nline two'})
    assert worklog.summarize_transcript(tp, '')[0] == 'line one line two'


@pytest.mark.xfail(strict=True, raises=AttributeError, reason="defect: worklog.py:168-170 calls .get on tool input with no dict check, so a string input raises out of the summary pass")
def test_tool_input_given_as_a_string_does_not_crash_capture(tmp_path):
    """Leans on worklog.py:168-170: the input is read with .get() and no dict check,
    so a string input raises AttributeError out of the whole summary pass."""
    record = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': 'src/a.py'}]}}
    tp = _transcript(tmp_path, _user('Refactor the loader module'), record)
    assert worklog.summarize_transcript(tp, '')[1] == []


def test_root_with_trailing_separator_still_relativises(tmp_path):
    """Leans on worklog.py:110-113: a root ending in a separator is stripped before the
    prefix test, so the file is still shown relative to the project."""
    root = tmp_path / 'proj'
    tp = _transcript(tmp_path, _user('Refactor the loader module'),
                     _edit(str(root / 'src' / 'a.py')))
    assert worklog.summarize_transcript(tp, str(root) + os.sep)[1] == ['src/a.py']


def test_digest_budget_is_inclusive_at_the_exact_fit(wl, tmp_path):
    """Leans on worklog.py:286-288: a line that brings the total to exactly the budget
    is kept, and one character less drops it."""
    _write_log(wl, [{'session_id': 's', 'summary': 'x'}])
    line = '- x'
    exact = len(HEADER) + 1 + len(line)
    assert worklog.render_digest(str(tmp_path), budget=exact) == HEADER + '\n' + line
    assert worklog.render_digest(str(tmp_path), budget=exact - 1) == ''


def test_digest_five_files_has_no_ellipsis(wl, tmp_path):
    """Leans on worklog.py:273: the ellipsis is added only past five files."""
    files = ['m/f%d.py' % i for i in range(5)]
    _write_log(wl, [{'session_id': 's', 'summary': 'did X', 'files': files}])
    text = worklog.render_digest(str(tmp_path))
    assert 'm/f0.py, m/f1.py, m/f2.py, m/f3.py, m/f4.py' in text
    assert '…' not in text


def test_digest_none_summary_and_files_render_as_placeholder(wl, tmp_path):
    """Leans on worklog.py:272-274: a None files value becomes an empty list and a
    None summary shows the placeholder."""
    _write_log(wl, [{'session_id': 's', 'summary': None, 'files': None}])
    lines = worklog.render_digest(str(tmp_path)).splitlines()
    assert lines == [HEADER, '- (no summary)']


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:272-273 trusts the shape of files, so a string is sliced and joined per character")
def test_digest_string_files_renders_the_string_whole(wl, tmp_path):
    """Leans on worklog.py:272-273: a files value that is a string is sliced and joined
    character by character, so the path never appears intact."""
    _write_log(wl, [{'session_id': 's', 'summary': 'x', 'files': 'm/a.py'}])
    assert 'm/a.py' in worklog.render_digest(str(tmp_path))


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:270 entries[-n:] with n=0 returns every entry")
def test_digest_n_zero_shows_nothing(wl, tmp_path):
    """Leans on worklog.py:270: entries[-n:] with n == 0 is the whole list, not an
    empty one, so a zero count still injects every episode."""
    _write_log(wl, [{'session_id': 'a', 'summary': 'one'}, {'session_id': 'b', 'summary': 'two'}])
    assert worklog.render_digest(str(tmp_path), n=0) == ''


def test_digest_lists_most_recent_append_first(wl, tmp_path):
    """Leans on worklog.py:266-270: the digest walks the file tail in reverse, so the
    last appended episode is the first bullet."""
    _write_log(wl, [{'session_id': 'a', 'summary': 'first'},
                    {'session_id': 'b', 'summary': 'second'},
                    {'session_id': 'c', 'summary': 'third'}])
    assert worklog.render_digest(str(tmp_path)).splitlines()[1:] == [
        '- third', '- second', '- first']


def test_ago_flips_at_exactly_60_seconds_and_one_hour(clock):
    """Leans on worklog.py:252-261: each unit starts at its exact threshold."""
    assert worklog._ago(_stamp(NOW - 59)) == 'just now'
    assert worklog._ago(_stamp(NOW - 60)) == '1m ago'
    assert worklog._ago(_stamp(NOW - 3599)) == '59m ago'
    assert worklog._ago(_stamp(NOW - 3600)) == '1h ago'


def test_future_timestamp_reads_just_now(clock):
    """Leans on worklog.py:255: max(0, ...) clamps a future stamp to zero seconds."""
    assert worklog._ago(_stamp(NOW + 3600)) == 'just now'


def test_epoch_zero_is_expired_and_a_fresh_episode_is_kept(wl, tmp_path, clock):
    """Leans on worklog.py:65-76: the 1970 stamp is before the cut and is dropped; a
    recent stamp survives; apply_ttl reports one dropped (worklog.py:86-90)."""
    _write_log(wl, [{'session_id': 'old', 'ended_at': '1970-01-01T00:00:00Z'},
                    {'session_id': 'new', 'ended_at': _stamp(NOW - 10)}])
    assert worklog.apply_ttl(str(tmp_path)) == 1
    assert [e['session_id'] for e in worklog.load_worklog(str(tmp_path))] == ['new']


def test_ttl_cut_is_inclusive(wl, tmp_path, clock):
    """Leans on worklog.py:74: an episode exactly TTL_DAYS old is kept (t >= cut)."""
    _write_log(wl, [{'session_id': 'edge',
                     'ended_at': _stamp(NOW - worklog.TTL_DAYS * 86400)}])
    assert worklog.apply_ttl(str(tmp_path)) == 0


def test_future_dated_episode_survives_ttl(wl, tmp_path, clock):
    """Leans on worklog.py:74: a future stamp is never before the cut, so it is kept."""
    _write_log(wl, [{'session_id': 'later', 'ended_at': _stamp(NOW + 10 * 86400)}])
    assert worklog.apply_ttl(str(tmp_path)) == 0


def test_invalid_calendar_date_is_kept_as_undated(wl, tmp_path, clock):
    """Leans on worklog.py:69-73: a stamp that strptime rejects (Feb 30) is treated as
    undated and kept, per the _fresh docstring at worklog.py:59-64."""
    _write_log(wl, [{'session_id': 'bad', 'ended_at': '2026-02-30T00:00:00Z'}])
    assert worklog.apply_ttl(str(tmp_path)) == 0
    assert len(worklog.load_worklog(str(tmp_path))) == 1


@pytest.mark.parametrize('stamp', [12345, ['2026-01-01T00:00:00Z']])
def test_non_string_ended_at_is_kept_as_undated(wl, tmp_path, clock, stamp):
    """Leans on worklog.py:69-73: strptime raises TypeError for a non-string, which is
    caught and the episode is kept."""
    _write_log(wl, [{'session_id': 'odd', 'ended_at': stamp}])
    assert worklog.apply_ttl(str(tmp_path)) == 0


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:69-70 and :254 parse a UTC (Z) stamp with time.mktime, which reads it as local time; capture_session writes it with gmtime at worklog.py:224")
def test_utc_stamp_read_as_utc_plus_two_local_reads_as_hours_old(clock_utc_plus_two):
    """Leans on worklog.py:69-70 and :254: a UTC (Z) stamp is parsed with time.mktime,
    which reads it as local time, while capture_session writes it with gmtime
    (worklog.py:224). On a UTC+2 machine a just-written episode reads as two hours old."""
    assert worklog._ago(_stamp(NOW)) == 'just now'


def test_save_at_cap_keeps_all_and_one_more_drops_the_oldest(wl, tmp_path):
    """Leans on worklog.py:44-45 (save trims to CAP) and :48-55 (add_entry appends,
    then trims to CAP)."""
    _write_log(wl, [{'session_id': str(i)} for i in range(worklog.CAP)])
    assert len(worklog.load_worklog(str(tmp_path))) == worklog.CAP
    worklog.add_entry(str(tmp_path), {'session_id': 'new'})
    ids = [e['session_id'] for e in worklog.load_worklog(str(tmp_path))]
    assert len(ids) == worklog.CAP
    assert ids[0] == '1' and ids[-1] == 'new'


def test_readding_a_session_at_cap_does_not_grow_or_drop_others(wl, tmp_path):
    """Leans on worklog.py:50-55: the dedupe removes one row before the append, so a
    re-added session at CAP neither grows the log nor evicts another row."""
    _write_log(wl, [{'session_id': str(i)} for i in range(worklog.CAP)])
    worklog.add_entry(str(tmp_path), {'session_id': '5', 'summary': 'again'})
    ids = [e['session_id'] for e in worklog.load_worklog(str(tmp_path))]
    assert ids == [str(i) for i in range(worklog.CAP) if i != 5] + ['5']


def test_wrong_top_level_type_is_quarantined_to_empty(wl, tmp_path):
    """Leans on worklog.py:38-41 with jsonstore.py:51-54: a JSON object where a list is
    expected is moved aside and the load returns an empty list."""
    wl.write_text('{"session_id": "a"}', encoding='utf-8')
    assert worklog.load_worklog(str(tmp_path)) == []
    assert not wl.exists()
    assert len(list(tmp_path.glob('worklog.json.corrupt-*'))) == 1


@pytest.mark.parametrize('content', ['[{"session_id": "a"', ''])
def test_truncated_or_empty_worklog_is_quarantined_and_digest_is_empty(wl, tmp_path, content):
    """Leans on jsonstore.py:47-50 (a parse failure quarantines) and worklog.py:265-266
    (an empty load renders no digest)."""
    wl.write_text(content, encoding='utf-8')
    assert worklog.render_digest(str(tmp_path)) == ''
    assert len(list(tmp_path.glob('worklog.json.corrupt-*'))) == 1


def test_bom_prefixed_worklog_loads(wl, tmp_path):
    """Leans on jsonstore.py:39: the file is opened as utf-8-sig, so a leading BOM from
    an editor does not quarantine a valid log."""
    wl.write_bytes(b'\xef\xbb\xbf' + json.dumps([{'session_id': 'a'}]).encode('utf-8'))
    assert [e['session_id'] for e in worklog.load_worklog(str(tmp_path))] == ['a']


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:236-243 runs api_errors int() and tokens in one try, so a malformed api_errors drops the tokens that follow")
def test_partial_stats_failure_keeps_tokens_when_api_errors_is_malformed(wl, tmp_path, monkeypatch):
    """Leans on worklog.py:236-243: api_errors is converted with int() inside the same
    try block as tokens; a bad value aborts the rest of the block, so tokens are lost."""
    tp = _transcript(tmp_path, _user('Refactor the loader module'))
    monkeypatch.setattr(sessions, 'get_session_stats', lambda path: {'api_errors': 'many'})
    monkeypatch.setattr(stats, '_sum_usage', lambda st: {'in': 3, 'out': 4})
    entry = worklog.capture_session(str(tmp_path), 'sid', tp)
    assert entry is not None
    assert entry.get('tokens') == 7


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:50-51 dedupes on session_id, and worklog_hook.py:49 passes an empty id, so anonymous episodes overwrite each other")
def test_add_entry_with_empty_session_id_overwrites_another_anonymous_episode(wl, tmp_path):
    """Leans on worklog.py:50-51: the dedupe compares session_id values, so two episodes
    with no id ('' from worklog_hook.py:49) are treated as one and the first is lost."""
    worklog.add_entry(str(tmp_path), {'session_id': '', 'summary': 'first'})
    worklog.add_entry(str(tmp_path), {'session_id': '', 'summary': 'second'})
    assert len(worklog.load_worklog(str(tmp_path))) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="defect: worklog.py:48-54 is a read-modify-write with no lock or merge, so a writer between load and save is overwritten")
def test_writer_that_lands_between_load_and_save_is_not_lost(wl, tmp_path, monkeypatch):
    """Leans on worklog.py:48-54: add_entry reads the whole log, then writes it back
    with no lock or merge. A second writer that lands between the read and the write
    is overwritten."""
    real_load = worklog.load_worklog
    raced = []

    def racing_load(project_path):
        snapshot = real_load(project_path)
        if not raced:
            raced.append(True)
            worklog.add_entry(project_path, {'session_id': 'other', 'summary': 'other'})
        return snapshot

    monkeypatch.setattr(worklog, 'load_worklog', racing_load)
    worklog.add_entry(str(tmp_path), {'session_id': 'mine', 'summary': 'mine'})
    monkeypatch.setattr(worklog, 'load_worklog', real_load)
    assert sorted(e['session_id'] for e in real_load(str(tmp_path))) == ['mine', 'other']
