"""T-3418 - refused() clears the refusal flag for an absent file, as save() does.

At base d3fe46ab save() drops the `unreadable`/`_os_error` marks when the path is
gone (`_absent`), but refused() - the entry point checkers call before a write -
never did. A path that was unreadable and then removed stayed refused forever for
refused(), while save() on the same path wrote it. The absent-clear now lives in
one shared helper called from both, so the two entry points agree.

Trigger (from the card): add the path to `unreadable` and `_os_error`, make sure
the file does not exist, call refused(path). At base it returns True; after the
fix it returns False and the path is in neither set - so a refused() that skips
the helper fails these tests. With the file present refused() still returns True
and records the refusal event, and a non-OS-error mark (kept by both save() and
refused()) agrees across the two entry points.

Seams: events.record is replaced so no event store is touched; every file lives
under tmp_path; the jsonstore module globals are reset in a fixture.
"""

import os

import pytest

from claude_sessions import events, jsonstore


@pytest.fixture(autouse=True)
def quiet_events(monkeypatch):
    log = []
    monkeypatch.setattr(events, 'record', lambda *a, **k: log.append((a, k)) or True)
    _reset()
    yield log
    _reset()


def _reset():
    jsonstore.last_corruption.clear()
    jsonstore.unreadable.clear()
    jsonstore._os_error.clear()
    jsonstore._reason.clear()


def _key(path):
    return os.path.abspath(str(path))


def _mark_unreadable(path):
    """Put *path* in the same state a failed open in load() leaves: an OS-error mark."""
    key = _key(path)
    jsonstore.unreadable.add(key)
    jsonstore._os_error.add(key)
    jsonstore._reason[key] = 'open error'
    return key


def test_refused_returns_false_and_clears_the_flag_for_a_file_that_is_gone(tmp_path):
    # the card's trigger: marked unreadable, the file does not exist
    path = str(tmp_path / 'state.json')
    key = _mark_unreadable(path)

    assert jsonstore.refused(path) is False
    # a refused() that skips the shared helper returns True here and leaks the marks
    assert key not in jsonstore.unreadable
    assert key not in jsonstore._os_error


def test_a_cleared_absent_path_records_no_refusal_event(tmp_path, quiet_events):
    path = str(tmp_path / 'state.json')
    _mark_unreadable(path)

    assert jsonstore.refused(path) is False
    assert quiet_events == []


def test_refused_still_refuses_a_present_file_and_keeps_the_event(tmp_path, quiet_events):
    p = tmp_path / 'state.json'
    p.write_text('{"keep": 1}', encoding='utf-8')
    key = _mark_unreadable(str(p))

    assert jsonstore.refused(str(p)) is True
    assert key in jsonstore.unreadable
    assert key in jsonstore._os_error
    assert len(quiet_events) == 1


def test_a_readable_again_file_is_still_refused_by_both_entry_points(tmp_path):
    # only absence clears: a file that is there again holds state the caller never saw
    p = tmp_path / 'state.json'
    p.write_text('{"keep": 1}', encoding='utf-8')
    key = _mark_unreadable(str(p))

    assert jsonstore.refused(str(p)) is True
    assert jsonstore.save(str(p), {'new': 1}) is False
    assert key in jsonstore.unreadable
    assert p.read_text(encoding='utf-8') == '{"keep": 1}'


def test_save_and_refused_agree_on_a_gone_file_then_the_write_goes_through(tmp_path):
    path = str(tmp_path / 'state.json')
    key = _mark_unreadable(path)

    assert jsonstore.refused(path) is False
    assert jsonstore.save(path, {'ok': True}) is True
    assert key not in jsonstore.unreadable
    assert key not in jsonstore._os_error
    assert jsonstore.load(path, expect=dict) == {'ok': True}


def test_save_still_clears_the_flag_for_a_gone_file_on_its_own(tmp_path):
    # the helper came out of save(); the save side must keep working unchanged
    path = str(tmp_path / 'state.json')
    key = _mark_unreadable(path)

    assert jsonstore.save(path, {'ok': True}) is True
    assert key not in jsonstore.unreadable
    assert key not in jsonstore._os_error


def test_a_non_os_error_mark_is_kept_by_both_entry_points_even_when_absent(tmp_path):
    # a parse fault is not retried: _os_error is not set, so absence never clears -
    # refused() and save() must agree on that too
    path = str(tmp_path / 'state.json')
    key = _key(path)
    jsonstore.unreadable.add(key)
    jsonstore._reason[key] = 'unparseable or wrong type, kept in place'

    assert jsonstore.refused(path) is True
    assert key in jsonstore.unreadable
    assert jsonstore.save(path, {'ok': True}) is False
