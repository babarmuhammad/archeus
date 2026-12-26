"""fyq508 rows (codex delta36 claims): skill library migration publish race, and latch lock
release after a stale takeover."""

import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import quota, skills  # noqa: E402

SKILL_TEXT = '---\nname: deck\ndescription: d\n---\n\nbody\n'


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def _migration_setup(monkeypatch, tmp_path):
    src = tmp_path / 'src'
    (src / 'deck').mkdir(parents=True)
    (src / 'deck' / 'SKILL.md').write_text(SKILL_TEXT, encoding='utf-8')
    acct = tmp_path / 'acct'
    acct.mkdir()
    monkeypatch.setattr(_c, 'skills_library_dir', str(src))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('one', str(acct))])
    monkeypatch.setattr(_c, 'save_settings', lambda s: None)
    return acct, os.path.join(skills.personal_dir(str(acct)), 'deck')


def test_a_migration_that_loses_the_publish_race_keeps_the_winners_skill(tmp_path, monkeypatch):
    """codex delta36 (1): a second startup passes the isdir check, its copytree fails because the
    first startup already published dest, and its failure cleanup rmtree'd the winner's copy."""
    acct, dest = _migration_setup(monkeypatch, tmp_path)
    real_copytree = shutil.copytree
    raced = []

    def winner_publishes_first(s, d, *a, **k):
        if not raced:
            raced.append(d)
            real_copytree(s, dest)       # the other startup publishes its copy first
        return real_copytree(s, d, *a, **k)

    monkeypatch.setattr(skills.shutil, 'copytree', winner_publishes_first)
    skills.migrate_library({})

    assert raced
    assert os.path.isfile(os.path.join(dest, 'SKILL.md'))
    assert os.listdir(skills.personal_dir(str(acct))) == ['deck']


def test_a_release_by_a_displaced_holder_never_removes_the_takeover_holders_lock(tmp_path, monkeypatch):
    """codex delta36 (2): after a stale takeover the displaced holder's release moved the current
    holder's lock aside, which left the name free for a third process for a moment."""
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    monkeypatch.setattr(quota, '_LATCH_LOCK_WAIT', 0.2)
    real_replace = os.replace
    armed = []
    third = []

    def replace(src, dst, *a, **kw):
        out = real_replace(src, dst, *a, **kw)
        if armed and os.path.abspath(src) == os.path.abspath(lock):
            try:                          # a third process tries to take the lock in the gap
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                third.append('took the lock')
            except FileExistsError:
                third.append('blocked')
        return out

    monkeypatch.setattr(os, 'replace', replace)
    with quota._latch_lock():
        os.utime(lock, (0, 0))           # holder A is slow: its lock is now stale
        quota._take_stale_latch_lock(lock)
        with open(lock, 'w') as f:       # the takeover holder B
            f.write('holder B')
        armed.append(True)
    monkeypatch.setattr(os, 'replace', real_replace)

    assert third != ['took the lock']
    with open(lock) as f:
        assert f.read() == 'holder B'
