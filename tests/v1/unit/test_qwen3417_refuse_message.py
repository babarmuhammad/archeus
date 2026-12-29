"""T-3417 - jsonstore._refuse names the folder, not only the basename.

T-2729 F2 (r73, S3): the refusal message carried `os.path.basename(path)` only, and
the dedupe key in events.record is `(src, shape(msg))` with `detail` left out of it
(events.py:111). Two refused files that share a name under different accounts
(`<home-a>/settings.json`, `<home-b>/settings.json`) therefore produce one identical
message, and the second refusal is dropped as a repeat of the first — a write that was
silently not made never reaches the log.

Probes here:
 1. two refused files named state.json under <tmp>/a and <tmp>/b give two DIFFERENT
    messages (at base they were byte-identical)
 2. each message names its own parent folder (`a/state.json`, `b/state.json`) and not
    the other one, so deleting the parent part from the message turns this red
 3. the rest of the record is unchanged: src, level, the reason text from `_reason`,
    and `detail` still holding the full path
 4. the dedupe key events.record actually builds (the message alone) differs for the
    two refusals, which is the fault this card fixes
 5. a bare relative name with no folder at all still produces a message and does not
    raise

Seams: events.record is replaced and captured, so no event store is touched; every
path lives under tmp_path (a temp home), never the real one; jsonstore's own state
sets are cleared before and after each test.
"""

import os

import pytest

from claude_sessions import events, jsonstore


@pytest.fixture(autouse=True)
def refusals():
    log = []
    real = events.record
    events.record = lambda *a, **k: log.append((a, k)) or True
    _clear()
    yield log
    events.record = real
    _clear()


def _clear():
    for s in (jsonstore.last_corruption, jsonstore.unreadable,
              jsonstore._os_error, jsonstore._reason):
        s.clear()


def _refuse_one(tmp_path, folder, name='state.json'):
    """Mark <tmp>/<folder>/<name> unreadable and let _refuse report it once."""
    folder_path = tmp_path / folder
    folder_path.mkdir(parents=True, exist_ok=True)
    path = str(folder_path / name)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{ this is not json')
    key = os.path.abspath(path)
    jsonstore.unreadable.add(key)
    jsonstore._reason[key] = 'unparseable or wrong type, kept in place'
    jsonstore._refuse(path, key)
    return path


def _msgs(log):
    return [a[1] for a, _k in log]


def test_two_same_named_refusals_do_not_collapse_into_one_message(tmp_path, refusals):
    _refuse_one(tmp_path, 'a')
    _refuse_one(tmp_path, 'b')
    msgs = _msgs(refusals)
    assert len(msgs) == 2
    assert msgs[0] != msgs[1], 'both refusals read as one message: %r' % msgs[0]


def test_each_message_names_its_own_parent_folder(tmp_path, refusals):
    _refuse_one(tmp_path, 'a')
    _refuse_one(tmp_path, 'b')
    first, second = _msgs(refusals)
    mine = os.path.join('a', 'state.json')
    theirs = os.path.join('b', 'state.json')
    assert mine in first, first
    assert theirs not in first, first
    assert theirs in second, second
    assert mine not in second, second


def test_the_rest_of_the_refusal_record_is_unchanged(tmp_path, refusals):
    path_a = _refuse_one(tmp_path, 'a')
    (args, kwargs), = refusals
    src, msg = args
    assert src == 'jsonstore'
    assert kwargs.get('level') == 'warn'
    assert kwargs.get('detail') == path_a, 'detail must stay the full path'
    assert 'refused to overwrite' in msg
    assert 'unparseable or wrong type, kept in place' in msg


def test_the_events_dedupe_key_differs_for_the_two_refusals(tmp_path, refusals):
    _refuse_one(tmp_path, 'a')
    _refuse_one(tmp_path, 'b')
    first, second = _msgs(refusals)
    # events.py:111 builds the key from (src, message) alone, so the message is the
    # only thing that can tell the two refusals apart.
    assert events._dedupe_shape(first) != events._dedupe_shape(second)


def test_a_name_with_no_folder_still_produces_one_message(refusals):
    # a relative one-component path: dirname is '' and basename(dirname) is '' too,
    # so the message must fall back to the plain name instead of raising or going empty
    path = 'state.json'
    key = os.path.abspath(path)
    jsonstore.unreadable.add(key)
    jsonstore._refuse(path, key)
    msgs = _msgs(refusals)
    assert len(msgs) == 1
    assert 'state.json' in msgs[0]
    assert 'refused to overwrite' in msgs[0]
