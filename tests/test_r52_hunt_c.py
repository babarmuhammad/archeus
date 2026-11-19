"""Strict xfail probes for defects found by the round-52 hunt over the
claude_sessions modules thinly covered by earlier tests. Everything runs under
tmp_path; no test reads an account home, a settings file, a binary or the
network. Each probe states the correct behaviour and fails for the stated
reason; `pytest --runxfail` shows that reason."""

import json
import os
import shutil
from pathlib import Path

import pytest

from claude_sessions import ccsettings, recall, skills, skillscan


def _skill(root, name, text):
    d = Path(root) / name
    d.mkdir(parents=True)
    (d / 'SKILL.md').write_text(text, encoding='utf-8')
    return d


@pytest.mark.xfail(strict=True, reason='autoMode JSON write drops the $defaults sentinel')
def test_raw_autoMode_write_keeps_the_defaults_sentinel(tmp_path):
    ok, _msg = ccsettings.write('autoMode', {'soft_deny': ['only mine']}, cfgdir=str(tmp_path))
    saved = json.loads((tmp_path / 'settings.json').read_text(encoding='utf-8'))
    assert (not ok) or '$defaults' in saved.get('autoMode', {}), (
        'built-in soft_deny rules discarded: autoMode saved without "$defaults"')


@pytest.mark.xfail(strict=True, reason='fold_hits raises on an unhashable entity name')
def test_fold_hits_tolerates_an_entity_with_a_list_name(tmp_path):
    root = str(tmp_path)
    recall._log_hits(root, None, ['alpha'])
    mem = {'entities': [{'name': ['not', 'a', 'string'], 'type': 'fact'}]}
    recall.fold_hits(root, None, mem)


@pytest.mark.xfail(strict=True, reason='fold_hits deletes a hit appended while it folds')
def test_hit_logged_while_folding_survives_the_fold(tmp_path, monkeypatch):
    root = str(tmp_path)
    recall._log_hits(root, None, ['alpha'])
    real_remove = os.remove

    def other_session_appends_then_remove(p):
        recall._log_hits(root, None, ['beta'])
        real_remove(p)

    monkeypatch.setattr(recall.os, 'remove', other_session_appends_then_remove)
    recall.fold_hits(root, None, {'entities': [{'name': 'alpha', 'type': 'fact'}]})
    assert recall.hits_pending(root, None) == 1, 'the beta hit was lost with the fold'


@pytest.mark.xfail(strict=True, reason='install_skill deletes the old copy before copying')
def test_failed_install_keeps_the_previous_copy(tmp_path, monkeypatch):
    src = _skill(tmp_path / 'incoming', 'demo', 'new body')
    root = tmp_path / 'root'
    old = _skill(root, 'demo', 'old body')

    def partial_copy(s, d, *a, **k):
        os.makedirs(d)
        (Path(d) / 'SKILL.md').write_text('partial', encoding='utf-8')
        raise OSError('disk full')

    monkeypatch.setattr(skills.shutil, 'copytree', partial_copy)
    assert skills.install_skill(str(src), str(root)) == ''
    assert (old / 'SKILL.md').read_text(encoding='utf-8') == 'old body'


@pytest.mark.xfail(strict=True, reason='install_from_git review plan names one account, install writes every account')
def test_review_plan_lists_every_root_the_install_writes(tmp_path, monkeypatch):
    acct = tmp_path / 'acct'
    root_a = tmp_path / 'home_a' / 'skills'
    root_b = tmp_path / 'home_b' / 'skills'
    captured = {}

    def fake_clone(args, timeout=None):
        dest = Path(args[-1])
        _skill(dest / 'skills', 'demo', 'repo body')

        class Done:
            returncode = 0
            stderr = ''
        return Done()

    def capture_plan(root, plan, source=''):
        captured['plan'] = plan
        return True

    from claude_sessions import proc
    monkeypatch.setattr(proc, 'run', fake_clone)
    monkeypatch.setattr(skillscan, 'review_gate', capture_plan)
    monkeypatch.setattr(skills._harnesses, 'skill_roots',
                        lambda: [('a', str(root_a)), ('b', str(root_b))])

    ok, _msg = skills.install_from_git('https://example.invalid/repo.git', '', cfgdir=str(acct))
    assert ok

    written = {str(p) for p in list(root_a.rglob('*')) + list(root_b.rglob('*')) if p.is_file()}
    planned = {os.path.normpath(dest) for _rel, dest, kind in captured['plan'] if kind == 'skill'}
    unshown = {os.path.normpath(w) for w in written} - planned
    assert not unshown, 'files written but never shown at the review gate: %s' % sorted(unshown)
