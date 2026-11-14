"""T-1785 · probes for claude_sessions/lessons.py branches not pinned by
test_gaps11_lessons_a/b, test_lessons.py or test_bgscan.py.

Source lines (claude_sessions/lessons.py):
 1. 115-116  a blank transcript tail makes no model call and returns [].
 2. 141      a model confidence of 0.0 is kept as 0.0 (xfail: `or 0.5` turns it into 0.5).
 3. 84-88    the tail keeps the newest messages up to TAIL_CHARS, in order.
 4. 82, 85   only the last TAIL_MSGS messages are read and each is cut to 2000 chars.
 5. 54-73    pending_sids skips missing folders, non-jsonl files and duplicate sids,
             and returns the rest oldest first across accounts.
 6. 63-68    a file that vanishes during the stat is skipped, not raised.
 7. 36-42    _sid_path picks the account folder that holds the transcript, else the
             project folder.
 8. 232-233  scan_sessions with sids=None takes its work list from pending_sids.
 9. 195      apply_decay(mem, {}) ignores the explicit mapping and reads global
             settings (xfail: `settings or load_settings()` treats {} as absent).
10. 137      a model payload with no lessons list, or lessons=None, yields [].

Seams faked: memory._claude_json (model), config.load_settings (home config),
memory load/save/charge/progress, conventions.sync_to_global, lessons._all_folders,
transcript.iter_transcript. Every folder is under tmp_path.
"""

import os
import re
import time

import pytest

from claude_sessions import config, conventions, lessons, memory, store
from claude_sessions import transcript as transcript_mod

NOW = '2026-11-14T00:00:00+00:00'
BIG = '{"message": {"role": "user", "content": "' + 'x' * 600 + '"}}\n'


@pytest.fixture(autouse=True)
def _no_home_no_model(monkeypatch):
    def no_model(*a, **k):
        raise RuntimeError('model call not expected')
    monkeypatch.setattr(memory, '_claude_json', no_model)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(memory, '_iso', lambda: NOW)


def _write(path, age_sec, body=BIG):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(body)
    t = time.time() - age_sec
    os.utime(path, (t, t))
    return path


def _good(title='Keep', **over):
    item = {'title': title, 'summary': 'usage fetch needs retry-after',
            'kind': 'decision', 'confidence': 0.7, 'files': []}
    item.update(over)
    return item


def _payload(monkeypatch, payload):
    calls = []

    def fake(*a, **k):
        calls.append((a, k))
        return payload
    monkeypatch.setattr(memory, '_claude_json', fake)
    return calls


def test_blank_tail_makes_no_model_call(monkeypatch):
    """Source 115-116. Catches: removing the `corpus.strip()` guard, which would
    spend a paid model call on an empty transcript."""
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: ' \n\t ')
    calls = _payload(monkeypatch, {'lessons': [_good()]})
    assert lessons.extract_lessons('/proj', '/folder', 'abcdef1234') == []
    assert calls == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: lessons.py:141 `or 0.5` maps an explicit 0.0 confidence to 0.5')
def test_zero_confidence_is_kept_as_zero(monkeypatch):
    """Source 141. The model says confidence 0.0; the 0.5 default is for a
    missing or None value only, so the stored value should stay 0.0."""
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'USER: fix it')
    _payload(monkeypatch, {'lessons': [_good('Zero', confidence=0.0)]})
    out = lessons.extract_lessons('/proj', '/folder', 'abcdef1234')
    assert out[0]['confidence'] == 0.0


def test_payload_without_lessons_list_is_empty(monkeypatch):
    """Source 137. A dict with no lessons key, or lessons=None, gives [] and
    does not raise. Catches: removing the `or []` fallback."""
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'USER: fix it')
    for payload in ({}, {'lessons': None}):
        _payload(monkeypatch, payload)
        assert lessons.extract_lessons('/proj', '/folder', 'abcdef1234') == []


def _msgs(fake_list, monkeypatch):
    monkeypatch.setattr(lessons, '_sid_path', lambda proj, sid: '/x.jsonl')
    monkeypatch.setattr(transcript_mod, 'iter_transcript', lambda path, **k: fake_list)


def test_tail_keeps_newest_messages_under_char_cap(monkeypatch):
    """Source 84-88. Of the last 30 messages only the newest that fit in
    TAIL_CHARS are kept, and they are returned oldest first. The window is
    m10..m39; about 14 of them fit, so m26..m39 should be kept."""
    msgs = [{'role': 'user' if i % 2 == 0 else 'assistant',
             'text': f'm{i:02d} ' + 'x' * 2000} for i in range(40)]
    _msgs(msgs, monkeypatch)
    corpus = lessons._transcript_tail('/proj', 'abcdef1234')
    ids = [int(n) for n in re.findall(r'\bm(\d\d) ', corpus)]
    assert ids[-1] == 39
    assert ids == list(range(ids[0], 40))
    assert 10 < ids[0] < 39
    assert sum(len(p) for p in corpus.split('\n\n')) <= lessons.TAIL_CHARS


def test_tail_reads_only_last_thirty_and_cuts_each_message(monkeypatch):
    """Source 82 and 85. Messages before the last TAIL_MSGS are never read, and
    one long message contributes at most 2000 characters."""
    msgs = [{'role': 'user', 'text': f'n{i:02d}'} for i in range(40)]
    msgs[-1] = {'role': 'user', 'text': 'L' * 5000}
    _msgs(msgs, monkeypatch)
    corpus = lessons._transcript_tail('/proj', 'abcdef1234')
    assert 'n09' not in corpus and 'n10' in corpus
    assert corpus.count('L') == 2000


def test_pending_sids_dedups_and_orders_oldest_first_across_accounts(monkeypatch, tmp_path):
    """Source 54-73. A missing folder, a non-jsonl file, a file under 500 bytes
    and a sid already seen in an earlier account are all skipped. The rest are
    returned oldest first by mtime."""
    a = str(tmp_path / 'acct_a')
    b = str(tmp_path / 'acct_b')
    gone = str(tmp_path / 'no_such_account')
    _write(os.path.join(a, 'dup.jsonl'), 400)
    _write(os.path.join(a, 'newer.jsonl'), 200)
    _write(os.path.join(a, 'tiny.jsonl'), 900, body='{}\n')
    _write(os.path.join(a, 'notes.txt'), 900)
    _write(os.path.join(b, 'dup.jsonl'), 300)
    _write(os.path.join(b, 'older.jsonl'), 900)
    monkeypatch.setattr(lessons, '_all_folders', lambda proj: [a, gone, b])
    assert lessons.pending_sids('/proj', memory._empty()) == ['older', 'dup', 'newer']


def test_pending_sids_skips_file_that_vanishes_during_stat(monkeypatch, tmp_path):
    """Source 63-68. A stat that fails with OSError drops that one transcript
    and the scan continues. Catches: the except at 68 re-raising or dropping the
    whole folder."""
    folder = str(tmp_path / 'acct')
    _write(os.path.join(folder, 'gone.jsonl'), 900)
    _write(os.path.join(folder, 'kept.jsonl'), 900)
    real = os.path.getmtime

    def flaky(p):
        if str(p).endswith('gone.jsonl'):
            raise OSError('vanished between listdir and stat')
        return real(p)
    monkeypatch.setattr(lessons, '_all_folders', lambda proj: [folder])
    monkeypatch.setattr(os.path, 'getmtime', flaky)
    assert lessons.pending_sids('/proj', memory._empty()) == ['kept']


def test_sid_path_picks_the_account_holding_the_transcript(monkeypatch, tmp_path):
    """Source 36-42. The transcript in the second account wins. With no copy
    anywhere the project folder is the fallback."""
    a = str(tmp_path / 'acct_a')
    b = str(tmp_path / 'acct_b')
    sid = '1b2c3d4e-0000-4000-8000-000000000001'
    os.makedirs(a)
    _write(store.transcript_path(b, sid), 900)
    monkeypatch.setattr(lessons, '_all_folders', lambda proj: [a, b])
    assert lessons._sid_path('/proj', sid) == store.transcript_path(b, sid)
    monkeypatch.setattr(lessons, '_all_folders', lambda proj: [a])
    assert lessons._sid_path('/proj', sid) == store.transcript_path('/proj', sid)


def test_scan_without_sids_takes_work_from_pending_sids(monkeypatch):
    """Source 232-233 and 253. With sids=None the work list is pending_sids(),
    each sid is marked scanned, and the return is (added, len(todo))."""
    graph = memory._empty()
    saved = []
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: graph)
    monkeypatch.setattr(memory, 'save_memory', lambda p, f, m: saved.append(1))
    monkeypatch.setattr(memory, 'charge', lambda m: None)
    monkeypatch.setattr(memory, '_report_progress', lambda *a, **k: None)
    monkeypatch.setattr(conventions, 'sync_to_global', lambda *a, **k: None)
    monkeypatch.setattr(lessons, 'pending_sids', lambda proj, mem: ['p1', 'p2'])
    seen = []
    monkeypatch.setattr(lessons, 'extract_lessons',
                        lambda pp, pf, sid: seen.append(sid) or [])
    assert lessons.scan_sessions('/proj', '/folder') == (0, 2)
    assert seen == ['p1', 'p2']
    assert set(graph['lessons_scanned']) == {'p1', 'p2'}
    assert saved


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: lessons.py:195 `settings or load_settings()` treats an explicit {} as absent and reads global config')
def test_apply_decay_explicit_empty_settings_uses_default_ttl(monkeypatch):
    """Source 195. An explicit empty mapping means no overrides, so the default
    TTL of 30 applies and the global file is not consulted. A lesson unused for
    5 sessions must survive. Latent: no production caller passes {}."""
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_lessons_ttl': 1})
    mem = {'session_counter': 5, 'entities': [
        {'id': 'l1', 'type': 'lesson', 'status': 'approved', 'last_used': 0}]}
    removed = lessons.apply_decay(mem, settings={})
    assert removed == 0
    assert len(mem['entities']) == 1
