"""fyq585 F5: a migrate_library staging dir left by a killed run must be one stranded_staging() lists."""

import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def test_a_killed_migration_leaves_a_stage_that_stranded_staging_reports(tmp_path, monkeypatch):
    from claude_sessions import config as _c
    from claude_sessions import skills
    src = tmp_path / 'legacy' / 'deck'
    src.mkdir(parents=True)
    (src / 'SKILL.md').write_text('---\nname: deck\n---\n', encoding='utf-8')
    acct = tmp_path / 'acct'
    acct.mkdir()
    monkeypatch.setattr(_c, 'skills_library_dir', str(tmp_path / 'legacy'))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('one', str(acct))])
    monkeypatch.setattr(_c, 'save_settings', lambda s: None)

    def killed_copy(*a, **kw):
        raise KeyboardInterrupt          # not an Exception: the process dies mid-copy

    monkeypatch.setattr(shutil, 'copytree', killed_copy)
    # the finally cannot run in a killed process, so its cleanup is skipped here
    monkeypatch.setattr(shutil, 'rmtree', lambda *a, **kw: None)
    with pytest.raises(KeyboardInterrupt):
        skills.migrate_library({})

    leftovers = os.listdir(skills.personal_dir(str(acct)))
    assert len(leftovers) == 1
    stranded = skills.stranded_staging([skills.personal_dir(str(acct))])
    assert stranded == [os.path.join(skills.personal_dir(str(acct)), leftovers[0])]
