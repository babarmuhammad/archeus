"""fyq1307 (triage T-2647 F1/F2/F3/F4, T-2645 F2/F3, T-2641 F10): the snapshot scrub fallback
logs its cause and cannot raise, the models_note error is scrubbed with the bound homes, the
hand-off digest keeps a bounded set of file paths, and mark_offered drops the claim files of
earlier cool-down windows."""
import json
import logging
import os
import time
import tracemalloc

import pytest

from archeus.core import ports
from archeus.core.application import calls, resources as R
from claude_sessions import context_inject as ci
from claude_sessions import quota
from v1.integration.test_routing import Rig
from v1.integration.test_t144_leak_sweep import HomeCaller

HOME = 'D:/srv/accounts/y'


class CapsBoom(HomeCaller):
    def __init__(self):
        super().__init__(HOME, harness_id='capsboom')

    def capabilities(self, ref=None):
        if ref is None:
            return super().capabilities(ref)
        raise RuntimeError('no models under ' + HOME)


class _UnprintableError(Exception):
    def __str__(self):
        raise RuntimeError('str refuses')


def _homes_read_fails(monkeypatch):
    def fail(*_a, **_kw):
        raise OSError('registry read at /x/acct-home failed')
    monkeypatch.setattr(R, 'bound_homes', fail)


def test_scrub_fallback_logs_the_cause_type_only(monkeypatch, caplog):
    _homes_read_fails(monkeypatch)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        out = R._snapshot_error(ValueError('adapter says no'), object(), (None, []))
    assert 'OSError' in caplog.text
    assert '/x/acct-home' not in caplog.text
    assert 'ValueError: adapter says no' in out


def test_scrub_fallback_cannot_raise_when_the_error_will_not_print(monkeypatch):
    _homes_read_fails(monkeypatch)
    out = R._snapshot_error(_UnprintableError(), None, (None, []))
    assert isinstance(out, str) and len(out) <= 80


def test_a_snapshot_models_note_error_is_scrubbed_with_the_bound_homes(db):
    r = Rig(db)
    caller = CapsBoom()
    r.do(calls.decide_provider_terms, who=r.user, harness_id=caller.id, headless='permitted')
    with db.read() as conn:
        _req, snap, _ = R.call_snapshot(
            conn, callers=[caller], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    mine = [a for a in snap['accounts'] if a['harness'] == caller.id]
    assert mine and mine[0]['models_note'].startswith('RuntimeError')
    assert HOME not in mine[0]['models_note']


def _read_line(i, name='Read'):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'id': str(i), 'name': name, 'input': {'file_path': '/p/%s' % i}}]}}


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q118: this test feeds Read lines, which the digest no longer lists. '
    'Recommendation: switch _read_line to name=Edit in a follow-up card (the file-bound test below does).'))
def test_digest_output_for_few_paths_is_newest_first_and_deduped(tmp_path):
    jsonl = tmp_path / 's.jsonl'
    lines = [{'type': 'user', 'message': {'role': 'user', 'content': 'fix it'}},
             _read_line('a'), _read_line('b'), _read_line('a')]
    jsonl.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')

    out = ci._digest(str(jsonl))

    assert '### Files touched\n- /p/a\n- /p/b' in out


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q118: this test feeds Read lines, which the digest no longer lists; the same bound is pinned '
    'with Edit lines in test_p24_fyq1312_owner_answers.py. Recommendation: switch _read_line to name=Edit.'))
def test_digest_holds_a_bounded_set_of_file_paths(tmp_path):
    jsonl = tmp_path / 's.jsonl'
    pad = 'x' * 300
    lines = [{'type': 'user', 'message': {'role': 'user', 'content': 'fix it'}}]
    lines += [_read_line('file-%06d-%s' % (i, pad)) for i in range(20000)]
    jsonl.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')

    tracemalloc.start()
    try:
        out = ci._digest(str(jsonl))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert 'file-019999' in out and 'file-000000' not in out
    assert peak < 2_000_000, 'the file list grows with the transcript: peak %d bytes' % peak


def test_mark_offered_drops_claims_of_earlier_windows(tmp_path, monkeypatch):
    stamp = str(tmp_path / 'archeus-rotate-s.stamp')
    other = str(tmp_path / 'archeus-rotate-other.stamp')
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: stamp if sid == 's' else other)
    now = int(time.time() // quota.OFFER_COOLDOWN)
    for path in (stamp + '.1', stamp + '.2', other + '.%d' % (now - 1), stamp + '.x'):
        open(path, 'w').close()

    assert quota.mark_offered('s') is True

    assert not os.path.exists(stamp + '.1')
    assert not os.path.exists(stamp + '.2')
    assert os.path.exists(other + '.%d' % (now - 1))
    assert os.path.exists(stamp + '.x')


def test_mark_offered_still_reports_success_when_the_unlink_fails(tmp_path, monkeypatch):
    stamp = str(tmp_path / 'archeus-rotate-s.stamp')
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: stamp)
    open(stamp + '.1', 'w').close()

    def refuse(path):
        raise PermissionError('locked')
    monkeypatch.setattr(quota.os, 'remove', refuse)

    assert quota.mark_offered('s') is True
