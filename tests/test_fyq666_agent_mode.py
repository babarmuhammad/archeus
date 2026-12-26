"""fyq666 F9: an installed agent never gets setuid, setgid or group/other write bits, red first."""

import os
import shutil


def test_an_installed_agent_never_gets_setuid_or_group_or_world_write(monkeypatch, tmp_path):
    from claude_sessions import hooks as h, provision
    src = tmp_path / 'src' / 'reviewer.md'
    src.parent.mkdir()
    src.write_text('agent', encoding='utf-8')
    cfg = tmp_path / 'acct'
    cfg.mkdir()
    real_chmod = os.chmod
    chmods = []

    def spy_chmod(path, mode, *args, **kwargs):
        chmods.append((os.path.basename(str(path)), mode))
        return real_chmod(path, mode, *args, **kwargs)

    # the source file is a loose one from another account: copymode would copy 0o6777 wholesale
    monkeypatch.setattr(shutil, 'copymode', lambda s, d: spy_chmod(d, 0o6777))
    monkeypatch.setattr(os, 'chmod', spy_chmod)
    monkeypatch.setattr(h, 'account_dirs', lambda: [('src', str(src.parent))])
    monkeypatch.setattr(provision, '_state', lambda n, dd: {
        'marketplaces': {}, 'hooks': {}, 'skills': {}, 'agents': {'reviewer.md': str(src)}})
    d = {'accounts': [{'name': 'acct', 'dir': str(cfg), 'have': {'claude_md': False},
                       'missing': {'agents': ['reviewer.md']}}], 'plugin_sources': {}}
    out = provision.apply(d, kinds=('agents',))
    assert [ok for _, _, _, ok in out] == [True]
    temp_modes = [m for name, m in chmods if name.startswith('.archeus-agent-')]
    assert temp_modes, 'the installed temp file was never given a masked mode'
    assert temp_modes[-1] & 0o7022 == 0
