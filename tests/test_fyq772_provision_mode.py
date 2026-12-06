"""fyq772 OWNER pin: the installed agent's temp file is not chmod-ed by its name.

test_fyq666_agent_mode.py pins the path-based os.chmod on the temp file, so this stays xfail
until the owner rules on it. The fix is os.fchmod on the fd (POSIX only; Windows has no fchmod).
"""
import os
import shutil

import pytest


@pytest.mark.xfail(strict=True, reason='OWNER (T-2503 #6): provision.apply chmods the temp by name; '
                   'test_fyq666_agent_mode.py pins that call. Fix = os.fchmod on the fd, POSIX branch')
def test_the_installed_agent_temp_is_not_chmod_ed_by_name(monkeypatch, tmp_path):
    from claude_sessions import hooks as h, provision
    src = tmp_path / 'src' / 'reviewer.md'
    src.parent.mkdir()
    src.write_text('agent', encoding='utf-8')
    cfg = tmp_path / 'acct'
    cfg.mkdir()
    real_chmod = os.chmod
    by_name = []

    def spy_chmod(path, mode, *args, **kwargs):
        if os.path.basename(str(path)).startswith('.archeus-agent-'):
            by_name.append(mode)
        return real_chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(shutil, 'copymode', lambda s, d: None)
    monkeypatch.setattr(os, 'chmod', spy_chmod)
    monkeypatch.setattr(h, 'account_dirs', lambda: [('src', str(src.parent))])
    monkeypatch.setattr(provision, '_state', lambda n, dd: {
        'marketplaces': {}, 'hooks': {}, 'skills': {}, 'agents': {'reviewer.md': str(src)}})
    d = {'accounts': [{'name': 'acct', 'dir': str(cfg), 'have': {'claude_md': False},
                       'missing': {'agents': ['reviewer.md']}}], 'plugin_sources': {}}
    out = provision.apply(d, kinds=('agents',))
    assert [ok for _, _, _, ok in out] == [True]
    assert by_name == [], 'the temp file was chmod-ed by its name'
