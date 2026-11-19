"""T-2228 round 52: Qwen findings F8 (Codex auth fails open) and F9 (provision.apply).

Each probe is a strict xfail until its fix lands; the fix commit removes the marker.
"""

import json
import os
import types

import pytest

from claude_sessions import codex, harnesses, hooks, plugins, proc, provision as p
from claude_sessions import statusline


# ── F8: codex.doctor / codex.auth_state answer 'ok' without evidence ───────────

@pytest.fixture
def codex_exe(monkeypatch):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'codex.exe')


@pytest.mark.xfail(strict=True, reason="F8: doctor() returns auth 'ok' when proc.run gave None")
def test_doctor_that_produced_nothing_does_not_report_signed_in(monkeypatch, codex_exe):
    monkeypatch.setattr(proc, 'run', lambda *a, **k: None)
    assert codex.doctor('')['auth'] == 'unknown'


@pytest.mark.xfail(strict=True, reason="F8: doctor() keeps auth 'ok' when no auth line is printed")
def test_doctor_without_an_auth_line_does_not_report_signed_in(monkeypatch, codex_exe):
    monkeypatch.setattr(proc, 'run', lambda *a, **k: types.SimpleNamespace(
        returncode=0, stdout='Codex Doctor v0.142.0\n', stderr=''))
    assert codex.doctor('')['auth'] == 'unknown'


@pytest.mark.xfail(strict=True, reason="F8: auth_state() answers 'ok' for unrecognised wording")
def test_auth_state_with_unrecognised_wording_is_not_ok(monkeypatch, codex_exe):
    monkeypatch.setattr(proc, 'run', lambda *a, **k: types.SimpleNamespace(
        stdout='Error: 401 unauthorized, token expired', stderr=''))
    assert codex.auth_state(None) == 'unknown'


# ── F9: provision.apply ───────────────────────────────────────────────────────

def _hook(cmd):
    return {'hooks': [{'type': 'command', 'command': cmd}]}


def _row(name, cfgdir, missing=None, have_md=False):
    m = {'marketplaces': [], 'plugins': [], 'hooks': [], 'agents': [], 'skills': [],
         'statusline': False, 'claude_md': False}
    m.update(missing or {})
    return {'name': name, 'dir': cfgdir, 'missing': m, 'todo': 1,
            'have': {'claude_md': have_md}}


@pytest.fixture
def world(monkeypatch):
    rec = {'statusline': []}
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: [])
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [])
    monkeypatch.setattr(statusline, 'is_installed', lambda cfgdir=None: False)

    def install(cfgdir=None):
        rec['statusline'].append(cfgdir)
        return True, 'installed'
    monkeypatch.setattr(statusline, 'install', install)
    rec['accounts'] = []
    monkeypatch.setattr(hooks, 'account_dirs', lambda: list(rec['accounts']))
    return rec


def _dirs(tmp_path, *names):
    out = []
    for n in names:
        d = tmp_path / n
        d.mkdir()
        out.append(str(d))
    return out


@pytest.mark.xfail(strict=True, reason="F9A: a non-list hooks event `continue`s the whole account")
def test_a_malformed_hooks_block_does_not_drop_the_statusline(world, tmp_path):
    src, work = _dirs(tmp_path, 'src', 'work')
    with open(os.path.join(src, 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump({'hooks': {'Stop': [_hook('run-it')]}}, f)
    with open(os.path.join(work, 'settings.json'), 'w', encoding='utf-8') as f:
        json.dump({'hooks': {'Stop': 'x'}}, f)
    world['accounts'] = [('src', src), ('work', work)]
    d = {'accounts': [_row('src', src),
                      _row('work', work, {'hooks': ['Stop run-it'], 'statusline': True})],
         'plugin_sources': {}}
    done = p.apply(d, kinds=('hooks', 'statusline'))
    assert ('work', 'statusline') in [(n, k) for n, k, _, _ in done]


@pytest.mark.xfail(strict=True, reason="F9B: a skill gone before apply raises KeyError from u_skills[sk]")
def test_a_skill_gone_before_apply_is_reported_not_raised(world, tmp_path):
    (work,) = _dirs(tmp_path, 'work')
    world['accounts'] = [('work', work)]
    d = {'accounts': [_row('work', work, {'skills': ['ghost']})], 'plugin_sources': {}}
    done = p.apply(d, kinds=('skills',))
    assert ('work', 'skills', 'ghost (source no longer exists)', False) in done


@pytest.mark.xfail(strict=True, reason="F9C: a blank CLAUDE.md counts as missing but is never overwritten")
def test_a_blank_claude_md_is_overwritten_by_the_union_copy(world, tmp_path):
    acct, src = _dirs(tmp_path, 'acct', 'src')
    with open(os.path.join(acct, 'CLAUDE.md'), 'w', encoding='utf-8') as f:
        f.write('  \n')
    with open(os.path.join(src, 'CLAUDE.md'), 'w', encoding='utf-8') as f:
        f.write('# rules\n')
    world['accounts'] = [('acct', acct), ('src', src)]
    d = {'accounts': [_row('acct', acct, {'claude_md': True}),
                      _row('src', src, have_md=True)],
         'plugin_sources': {}}
    done = p.apply(d, kinds=('claude_md',))
    assert ('acct', 'claude_md', 'CLAUDE.md', True) in done
    with open(os.path.join(acct, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == b'# rules\n'


@pytest.mark.xfail(strict=True, reason="F9D: the BOM of a source CLAUDE.md is copied into the target")
def test_a_bom_on_the_source_claude_md_is_not_copied(world, tmp_path):
    acct, src = _dirs(tmp_path, 'acct', 'src')
    with open(os.path.join(src, 'CLAUDE.md'), 'wb') as f:
        f.write(b'\xef\xbb\xbf# rules\n')
    world['accounts'] = [('acct', acct), ('src', src)]
    d = {'accounts': [_row('acct', acct, {'claude_md': True}),
                      _row('src', src, have_md=True)],
         'plugin_sources': {}}
    done = p.apply(d, kinds=('claude_md',))
    assert ('acct', 'claude_md', 'CLAUDE.md', True) in done
    with open(os.path.join(acct, 'CLAUDE.md'), 'rb') as f:
        assert f.read() == b'# rules\n'
