"""fyq1622: files archeus creates in a user's project are git-ignored at creation.

The rules dir gets its own `.gitignore` marker; a file archeus creates in a
shared spot (CLAUDE.md, AGENTS.md, or a rules dir the user already ignores)
gets an anchored line in the repository's info/exclude. A file that existed
before archeus touched it is never ignored.
"""
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import claude_md as cm
from claude_sessions import config as c
from claude_sessions import memrules


def _git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True,
                          text=True, check=True).stdout


def _ignored(proj, rel):
    return subprocess.run(['git', '-C', str(proj), 'check-ignore', '-q', rel]).returncode == 0


def _exclude_lines(proj):
    return _git(proj, 'rev-parse', '--git-path', 'info/exclude')


@pytest.fixture
def repo(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)
    return proj


def _exclude(proj):
    rel = _exclude_lines(proj).strip()
    return (proj / rel).read_text(encoding='utf-8').splitlines()


def _section():
    return f"{cm._MEMORY_START}\nhi\n{cm._MEMORY_END}\n"


def test_rules_dir_marker_ignores_archeus_files_and_itself(repo):
    rules = repo / '.claude' / 'rules'
    rules.mkdir(parents=True)
    assert c.seed_dir_ignore(str(rules), ['archeus-mem-*']) is True
    (rules / 'archeus-mem-r-m.md').write_text('x', encoding='utf-8')
    (rules / 'mine.md').write_text('y', encoding='utf-8')
    assert _ignored(repo, '.claude/rules/archeus-mem-r-m.md')
    assert not _ignored(repo, '.claude/rules/mine.md')
    assert _ignored(repo, '.claude/rules/.gitignore')
    assert c.seed_dir_ignore(str(rules), ['archeus-mem-*']) is True
    assert (rules / '.gitignore').read_text(encoding='utf-8') == 'archeus-mem-*\n.gitignore\n'


def test_existing_rules_gitignore_is_left_alone(repo):
    rules = repo / '.claude' / 'rules'
    rules.mkdir(parents=True)
    (rules / '.gitignore').write_text('user\n', encoding='utf-8')
    assert c.seed_dir_ignore(str(rules), ['archeus-mem-*']) is False
    assert (rules / '.gitignore').read_text(encoding='utf-8') == 'user\n'


def test_exclude_adds_anchored_line_once(repo):
    c.exclude_from_git(str(repo), ['CLAUDE.md'])
    c.exclude_from_git(str(repo), ['CLAUDE.md'])
    assert _exclude(repo).count('/CLAUDE.md') == 1
    assert _ignored(repo, 'CLAUDE.md')


def test_exclude_anchors_to_the_repository_root_from_a_subfolder(repo):
    sub = repo / 'sub'
    sub.mkdir()
    c.exclude_from_git(str(sub), ['CLAUDE.md'])
    assert '/sub/CLAUDE.md' in _exclude(repo)


def test_exclude_outside_a_repository_writes_nothing(tmp_path):
    plain = tmp_path / 'plain'
    plain.mkdir()
    c.exclude_from_git(str(plain), ['CLAUDE.md'])
    assert not (plain / '.git').exists()
    assert not any(p.name == 'exclude' for p in plain.rglob('*'))


def test_claude_md_created_by_archeus_is_ignored(repo):
    ok, _old, _new = cm.upsert_block(str(repo), cm._MEMORY_START, cm._MEMORY_END, _section())
    assert ok
    assert _ignored(repo, 'CLAUDE.md')
    assert _git(repo, 'status', '--porcelain') == ''


def test_agents_md_created_by_archeus_is_ignored(repo):
    ok, _old, _new = cm.upsert_block(str(repo), cm._MEMORY_START, cm._MEMORY_END, _section(),
                                     filename='AGENTS.md')
    assert ok
    assert _ignored(repo, 'AGENTS.md')


def test_existing_claude_md_is_not_ignored(repo):
    (repo / 'CLAUDE.md').write_text('# mine\n', encoding='utf-8')
    ok, _old, _new = cm.upsert_block(str(repo), cm._MEMORY_START, cm._MEMORY_END, _section())
    assert ok
    assert '/CLAUDE.md' not in _exclude(repo)
    assert not _ignored(repo, 'CLAUDE.md')


def _entity(name):
    return {'name': name, 'type': 'module', 'repo': 'r', 'module': 'm',
            'source_files': ['src/' + name + '.py'], 'summary': 'x', 'valid': True}


def _mem():
    return {'entities': [_entity('a'), _entity('b')], 'summaries': {}, 'relations': []}


@pytest.fixture
def rules_settings(monkeypatch):
    monkeypatch.setattr(c, 'load_settings', lambda: {})


def test_sync_rules_output_is_ignored_and_status_clean(repo, rules_settings):
    rules = repo / '.claude' / 'rules'
    rules.mkdir(parents=True)
    (rules / 'mine.md').write_text('y', encoding='utf-8')
    written = memrules.sync_rules(str(repo), 'proj', _mem())
    assert written
    for name in written:
        assert _ignored(repo, '.claude/rules/' + name)
    assert not _ignored(repo, '.claude/rules/mine.md')
    status = _git(repo, 'status', '--porcelain', '--untracked-files=all')
    assert 'archeus-mem' not in status
    assert '.claude/rules/.gitignore' not in status


def test_sync_rules_with_user_gitignore_falls_back_to_exclude(repo, rules_settings):
    rules = repo / '.claude' / 'rules'
    rules.mkdir(parents=True)
    (rules / '.gitignore').write_text('user\n', encoding='utf-8')
    written = memrules.sync_rules(str(repo), 'proj', _mem())
    assert written
    assert (rules / '.gitignore').read_text(encoding='utf-8') == 'user\n'
    assert '/.claude/rules/archeus-mem-*.md' in _exclude(repo)
    for name in written:
        assert _ignored(repo, '.claude/rules/' + name)


def test_exclude_refuses_a_linked_exclude_file(repo, tmp_path, monkeypatch):
    target = tmp_path / 'elsewhere.txt'
    target.write_text('keep\n', encoding='utf-8')
    excl = repo / '.git' / 'info' / 'exclude'
    excl.parent.mkdir(parents=True, exist_ok=True)
    excl.write_text('', encoding='utf-8')
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink', lambda p: os.path.normcase(os.path.abspath(p)) == os.path.normcase(str(excl)) or real_islink(p))
    c.exclude_from_git(str(repo), ['CLAUDE.md'])
    assert excl.read_text(encoding='utf-8') == ''
    assert target.read_text(encoding='utf-8') == 'keep\n'


def test_exclude_refuses_a_linked_info_folder(repo, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    info = repo / '.git' / 'info'
    if info.exists():
        shutil.rmtree(info)
    try:
        os.symlink(outside, info, target_is_directory=True)
    except OSError:
        if os.name != 'nt' or subprocess.run(['cmd', '/c', 'mklink', '/J', str(info), str(outside)],
                                             capture_output=True).returncode:
            pytest.skip('host allows neither symlinks nor junctions')
    c.exclude_from_git(str(repo), ['CLAUDE.md'])
    assert not (outside / 'exclude').exists()


def test_exclude_escapes_gitignore_metacharacters_in_the_folder(repo):
    sub = repo / '[client]'
    sub.mkdir()
    (sub / 'CLAUDE.md').write_text('x', encoding='utf-8')
    c.exclude_from_git(str(sub), ['CLAUDE.md'])
    assert _ignored(repo, '[client]/CLAUDE.md')
    assert not _ignored(repo, 'clientX/CLAUDE.md')


def test_exclude_keeps_the_caller_glob_in_the_file_name(repo):
    rules = repo / '.claude' / 'rules'
    rules.mkdir(parents=True)
    (rules / 'archeus-mem-a.md').write_text('x', encoding='utf-8')
    (rules / 'mine.md').write_text('y', encoding='utf-8')
    c.exclude_from_git(str(repo), ['.claude/rules/archeus-mem-*.md'], wild_name=True)
    assert _ignored(repo, '.claude/rules/archeus-mem-a.md')
    assert not _ignored(repo, '.claude/rules/mine.md')
