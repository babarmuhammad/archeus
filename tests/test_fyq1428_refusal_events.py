"""Refusal events name the file and the fault kind, and an event failure never changes the refusal."""

import os
import types

import pytest

from claude_sessions import events, jsonstore


@pytest.fixture
def recorded(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    calls = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: calls.append((src, msg, kw)) or True)
    return calls


@pytest.mark.xfail(strict=True, reason='fyq1479 coordinator deferral: pins a module-top events import, J1 makes it lazy so a fresh import works')
def test_the_events_import_sits_at_module_top(recorded):
    assert jsonstore.events is events


def test_each_refused_file_gets_an_event_that_names_it(tmp_path, recorded):
    a, b = tmp_path / 'a.json', tmp_path / 'b.json'
    for p in (a, b):
        p.write_text('{', encoding='utf-8')
        jsonstore.load(str(p), quarantine=False)
    jsonstore.save(str(a), {})
    jsonstore.save(str(b), {})
    msgs = [m for _, m, _ in recorded]
    assert len(msgs) == 2 and msgs[0] != msgs[1]
    assert 'a.json' in msgs[0] and 'b.json' in msgs[1]


def test_an_unparseable_file_is_a_warn_event_that_says_so(tmp_path, recorded):
    p = tmp_path / 'state.json'
    p.write_text('{', encoding='utf-8')
    jsonstore.load(str(p), quarantine=False)
    assert jsonstore.save(str(p), {}) is False
    (_, msg, kw), = recorded
    assert 'unparseable' in msg and kw['level'] == 'warn'


def test_a_refused_move_aside_is_named(tmp_path, recorded, monkeypatch):
    p = tmp_path / 'state.json'
    p.write_text('{', encoding='utf-8')

    def refuse(src, dst):
        raise PermissionError(13, 'denied')
    monkeypatch.setattr(jsonstore.os, 'replace', refuse)
    jsonstore.load(str(p))
    jsonstore.save(str(p), {})
    refusals = [m for _, m, _ in recorded if m.startswith('refused')]
    assert len(refusals) == 1 and 'could not be moved aside' in refusals[0]


def test_an_open_error_is_named(tmp_path, recorded, monkeypatch):
    p = tmp_path / 'state.json'
    p.write_text('{}', encoding='utf-8')
    real_open = open

    def locked(path, *a, **kw):
        if os.path.abspath(path) == os.path.abspath(p):
            raise PermissionError(13, 'locked')
        return real_open(path, *a, **kw)
    monkeypatch.setattr(jsonstore, 'open', locked, raising=False)
    jsonstore.load(str(p))
    jsonstore.save(str(p), {})
    (_, msg, _), = recorded
    assert 'open error' in msg


def test_a_directory_at_the_path_is_named(tmp_path, recorded):
    d = tmp_path / 'state.json'
    d.mkdir()
    jsonstore.load(str(d))
    jsonstore.save(str(d), {})
    (_, msg, _), = recorded
    assert 'directory' in msg


def test_an_event_failure_does_not_change_the_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())

    def broken(*a, **kw):
        raise RuntimeError('event log down')
    monkeypatch.setattr(events, 'record', broken)
    p = tmp_path / 'state.json'
    p.write_text('{', encoding='utf-8')
    jsonstore.load(str(p), quarantine=False)
    assert jsonstore.save(str(p), {}) is False
    assert p.read_text(encoding='utf-8') == '{'


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: skipped accounts keep no models/models_note/usage_measures keys, pinned by '
    'test_account_offers_skip_uninstalled_or_unadapted. Recommend empty values '
    '(models [], models_note None, usage_measures []), the router reads them only after the '
    'installed step, and the owner changes that pin.'))
def test_a_skipped_account_carries_the_same_offer_keys(monkeypatch):
    from archeus.core.application import resources as R
    adapter = types.SimpleNamespace(id='h1')
    acc = {'harness': 'h1', 'id': 'a1', 'ref': None, 'home_ref': None}
    R._account_offers([acc], [adapter], [{'id': 'h1', 'installed': False}])
    assert acc['models'] == [] and acc['models_note'] is None and acc['usage_measures'] == []
