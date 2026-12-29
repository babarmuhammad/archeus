"""T-3460: the graph's `work_scan` value is untrusted, exactly like its items.

brief.py reads SCAN_KEY ('work_scan') in four places — stored_scan (:252),
scan_age (:261), save_scan's `prev` (:325) and dismiss_scan_item's `rec`
(:341) — each with `or {}`-then-`.get`, which types the value by faith: a
non-dict record raises AttributeError out of the bare step 9 of
`_work_suggestions` (:120-121, the only step without its `except Exception`),
and out of both writers too. `load_memory` (memory.py:122-133) pins the
graph's TOP level to a dict; nothing pins this value on the way back out.

Layer 1 is the pure pin: the four readers on a junk record. Layer 2 is the
consequence — `work_suggestions` must return a list where a junk record used
to propagate the AttributeError, contrasted against the same graph with the
key absent. Layer 3 is the repair path — save_scan and dismiss_scan_item must
still work on a junk record, and must still preserve a dict record's
dismissals (the survives-a-rescan contract of test_gaps27_cs_brief_a.py:326-340,
asserted once here).

Nothing leaves the sandbox: harness.Sandbox + sb.add_project('alpha') for the
project, the graph always monkeypatched, repos._git stubbed so no probe can
spawn git, and the model call raises if any render path ever reaches it.
"""

import pytest

from harness import Sandbox
from claude_sessions import brief, memory, repos


@pytest.fixture
def isolated(monkeypatch):
    """The gaps27 posture: no git, no model, no cross-test suggestions cache."""
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)
    monkeypatch.setattr(brief, '_suggestions_cache', {})
    monkeypatch.setattr(brief, '_diff_cache', {})

    def _no_model(*a, **k):
        raise AssertionError('a scan read/write reached the model')
    monkeypatch.setattr(memory, '_claude_stdin', _no_model)


# ── layer 1: the pure pin, no fixtures ───────────────────────

@pytest.mark.parametrize('junk', ['junk', ['a', 'b'], 7])
def test_stored_scan_on_a_non_dict_record_is_no_scan(junk):
    """brief.py:254 `rec = (mem or {}).get(SCAN_KEY) or {}` — a str/list/int
    record passes the `or {}` and `.get('dismissed')` raises AttributeError."""
    assert brief.stored_scan({'work_scan': junk}) == []


def test_scan_age_on_a_non_dict_record_is_no_age():
    """brief.py:263: the same shape on the `'at'` reader."""
    assert brief.scan_age({'work_scan': 'junk'}) == ''


@pytest.mark.parametrize('mem', [None, {}, {'work_scan': {}}])
def test_stored_scan_still_tolerates_the_shapes_it_always_did(mem):
    assert brief.stored_scan(mem) == []


def test_stored_scan_still_filters_junk_items_not_just_junk_records():
    """The isinstance(i, dict) arm at :256 is the module's own distrust one
    level too deep — it must stay green when the record itself is trusted."""
    mem = {'work_scan': {'items': [{'kind': 'fix', 'text': 'x'}, 'junk',
                                   {'nope': 1}]}}
    assert brief.stored_scan(mem) == [{'kind': 'fix', 'text': 'x'}]


def test_scan_age_still_reads_a_well_formed_record():
    assert brief.scan_age({'work_scan': {'at': 'ts'}}) == 'ts'


# ── layer 2: the whole brief must survive step 9 ─────────────

def test_a_junk_scan_record_does_not_take_the_whole_brief_down(monkeypatch,
                                                               tmp_path,
                                                               isolated):
    """The card in one probe: with 'work_scan' present-and-junk the call used
    to propagate AttributeError through the bare step 9 (:120-121); with the
    key absent the same call returned a list. Both must now answer a list, and
    the junk record must read exactly like no scan at all."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    monkeypatch.setattr(memory, 'save_memory', lambda p, f, m: True)

    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {'work_scan': 'junk'})
    with_junk = brief.work_suggestions(actual, folder, refresh=True)
    assert isinstance(with_junk, list) and with_junk

    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {})
    without = brief.work_suggestions(actual, folder, refresh=True)
    assert isinstance(without, list) and without
    # the ONLY difference between the two probes is step 9
    assert with_junk == without


# ── layer 3: the repair path (both writers) must survive it ─

def _patched_graph(monkeypatch, graph):
    """fyq817's rig: the graph is always the fake one, saves are captured."""
    saved = {}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: dict(graph))
    monkeypatch.setattr(memory, 'save_memory', lambda p, f, m: saved.update(m))
    return saved


def test_save_scan_over_a_junk_record_saves_a_clean_record(monkeypatch, tmp_path,
                                                           isolated):
    """brief.py:325 `prev.get('dismissed')` on the junk record raised before
    anything was saved — leaving the state unrepairable by re-running a scan."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    saved = _patched_graph(monkeypatch, {'work_scan': 'junk'})
    items = [{'kind': 'idea', 'text': 'y' * 14}]

    rec = brief.save_scan(actual, folder, items)

    assert rec['items'] == items
    assert rec['dismissed'] == []
    assert set(rec) == {'at', 'items', 'dismissed'}   # same three keys as ever
    assert saved[brief.SCAN_KEY] == rec


def test_save_scan_over_a_dict_record_still_keeps_its_dismissals(monkeypatch,
                                                                  tmp_path,
                                                                  isolated):
    """The survives-a-rescan contract (gaps27:326-340), asserted once so the
    typed-record fix cannot regress it."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    kept = {'work_scan': {'items': [{'kind': 'bug', 'text': 'an old finding'}],
                          'dismissed': ['no']}}
    saved = _patched_graph(monkeypatch, kept)

    rec = brief.save_scan(actual, folder, [{'kind': 'idea', 'text': 'y' * 14}])

    assert rec['dismissed'] == ['no']
    assert saved[brief.SCAN_KEY]['dismissed'] == ['no']


def test_dismiss_scan_item_over_a_junk_record_records_the_dismissal(monkeypatch,
                                                                     tmp_path,
                                                                     isolated):
    """brief.py:341 `rec.get('dismissed')` on the junk record raised — the
    other half of the state being unrepairable through the tool."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    saved = _patched_graph(monkeypatch, {'work_scan': 'junk'})

    n = brief.dismiss_scan_item(actual, folder, 'a text worth dismissing')

    assert n == 1
    assert saved[brief.SCAN_KEY]['dismissed'] == ['a text worth dismissing']


def test_dismiss_scan_item_still_appends_onto_a_dict_records_dismissals(monkeypatch,
                                                                         tmp_path,
                                                                         isolated):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    kept = {'work_scan': {'items': [], 'dismissed': ['no']}}
    saved = _patched_graph(monkeypatch, kept)

    n = brief.dismiss_scan_item(actual, folder, 'newest dismissal')

    assert n == 2
    assert saved[brief.SCAN_KEY]['dismissed'] == ['no', 'newest dismissal']
