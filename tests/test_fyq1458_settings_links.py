"""fyq1458 (T-2717 F1, F9): project settings files behind a link are refused.

propose_allowlist must refuse, with an error, a settings path that is a link or resolves
outside the project, and never read or write it. The silent skip of a refused file in
settings_hygiene is pinned by T-3304 and fyq1327: reporting it as a row is an OWNER item,
kept here as strict xfail pins.

Links are made only inside tmp_path. Where the host refuses file symlinks or directory
links and junctions, the test is skipped with that reason.
"""
import json
import os
import subprocess

import pytest

from claude_sessions import config as cfg
from claude_sessions import diffview
from claude_sessions import health
from claude_sessions import repos

SECRET = 'hunter2-fyq1458'
FOREIGN = {'permissions': {'allow': ['Bash(PGPASSWORD=%s psql)' % SECRET]}}


def _link(link, target, is_dir):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        if not is_dir:
            pytest.skip('host refuses file symlinks')
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode != 0:
            pytest.skip('host allows neither directory symlinks nor junctions')


def _file_link(link, target, monkeypatch):
    # without symlink privilege (this host) the real link cannot be made: stub islink for
    # this one path only, so the refusal branch still runs on the real path logic
    try:
        os.symlink(str(target), str(link))
    except (OSError, NotImplementedError):
        real = os.path.islink
        want = os.path.normcase(os.path.abspath(str(link)))
        monkeypatch.setattr(os.path, 'islink', lambda p: os.path.normcase(os.path.abspath(p)) == want or real(p))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    outside = tmp_path / 'outside'
    outside.mkdir()
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    return proj, outside


def _stub_propose(monkeypatch):
    calls = {'confirm': [], 'write': []}
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda folder, **k: [('git', 5)])
    monkeypatch.setattr(diffview, 'confirm',
                        lambda old, new, title: calls['confirm'].append(new) or True)
    monkeypatch.setattr(cfg, 'write_atomic', lambda p, t: calls['write'].append(p) or True)
    return calls


@pytest.mark.parametrize('kind', ['file link', 'dir link'])
def test_propose_allowlist_refuses_a_settings_path_behind_a_link(repo, monkeypatch, kind):
    proj, outside = repo
    if kind == 'file link':
        target = outside / 'settings.json'
        target.write_text(json.dumps(FOREIGN), encoding='utf-8')
        _file_link(proj / '.claude' / 'settings.json', target, monkeypatch)
    else:
        (outside / 'settings.json').write_text(json.dumps(FOREIGN), encoding='utf-8')
        (proj / '.claude').rmdir()
        _link(proj / '.claude', outside, is_dir=True)
    calls = _stub_propose(monkeypatch)

    n, err = health.propose_allowlist(str(proj), str(proj))

    assert n == 0 and err, (n, err)
    assert calls == {'confirm': [], 'write': []}, calls
    assert json.loads((outside / 'settings.json').read_text(encoding='utf-8')) == FOREIGN


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a symlinked settings file is skipped with no row, so a refusal reads as a clean '
    'scan (T-3304 pins found == [] for a symlinked file). Recommend a row '
    '"skipped: a symlink" with no file content.'))
def test_owner_settings_hygiene_reports_a_symlinked_settings_file_as_skipped(repo, monkeypatch):
    proj, outside = repo
    target = outside / 'settings.json'
    target.write_text(json.dumps(FOREIGN), encoding='utf-8')
    _file_link(proj / '.claude' / 'settings.json', target, monkeypatch)

    found = health.settings_hygiene(str(proj))

    assert found == [{'path': os.path.join('.claude', 'settings.json'), 'line': 0,
                      'rule': 'skipped: a symlink', 'sample': ''}], found
    assert SECRET not in json.dumps(found)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an oversized settings file is skipped with no row (T-3304 pins found == []). '
    'Recommend a row "skipped: larger than <cap> bytes" with no file content.'))
def test_owner_settings_hygiene_reports_an_oversized_settings_file_as_skipped(repo):
    proj, _outside = repo
    (proj / '.claude' / 'settings.local.json').write_text(
        '{"x": "%s"}' % ('a' * health.MAX_SETTINGS_BYTES), encoding='utf-8')

    found = health.settings_hygiene(str(proj))

    assert [(f['path'], f['line'], f['rule']) for f in found] == [
        (os.path.join('.claude', 'settings.local.json'), 0,
         'skipped: larger than %d bytes' % health.MAX_SETTINGS_BYTES)], found


