"""fyq1649 (owner Q369; T-2804 F5, T-2804 F7, T-2797 F4, T-2797 F12): a CLAUDE.md.bak that
archeus created is recorded in a git-ignored sidecar and ignored again on the next touch
(upgrade included); ai_scaffold refuses to overwrite a CLAUDE.md that appeared during the
confirm and reads the .bak flag under the write lock; a new info/exclude line is reported.
"""
import io
import json
import os
import subprocess
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import claude_md as cm
from claude_sessions import config as c
from claude_sessions import diffview, memory, quota, ui, workspace

S, E = cm._MEMORY_START, cm._MEMORY_END


class FakeProc:
    pid = 1
    returncode = 0

    def __init__(self, lines):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO(''.join(line + '\n' for line in lines))
        self.stderr = io.StringIO('')

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def _git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], capture_output=True,
                          text=True, check=True).stdout


def _ignored(proj, rel):
    return subprocess.run(['git', '-C', str(proj), 'check-ignore', '-q', rel]).returncode == 0


def _excl_path(proj):
    return proj / _git(proj, 'rev-parse', '--git-path', 'info/exclude').strip()


def _exclude(proj):
    p = _excl_path(proj)
    return p.read_text(encoding='utf-8').splitlines() if p.exists() else []


def _drop_exclude_line(proj, line):
    p = _excl_path(proj)
    p.write_text(''.join(x + '\n' for x in p.read_text(encoding='utf-8').splitlines() if x != line),
                 encoding='utf-8')


@pytest.fixture
def repo(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)
    return proj


@pytest.fixture
def no_side_effects(monkeypatch):
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)


def _write(repo, existing_text):
    md = repo / 'CLAUDE.md'
    md.write_bytes(existing_text.encode('utf-8'))
    final = existing_text + '\n' + S + '\nhi\n' + E + '\n'
    return cm.write_claude_md(str(md), existing_text, final, str(repo), 'proj', 'test')


# ── T-2804 F5 / Q369: recorded .bak files are ignored again on touch ─────────

def test_bak_archeus_creates_is_recorded_and_its_sidecar_ignored(repo, no_side_effects):
    assert _write(repo, '# mine\n')
    sidecar = repo / '.claude' / '.archeus-bak.json'
    assert json.loads(sidecar.read_text(encoding='utf-8')) == {'baks': ['CLAUDE.md.bak']}
    assert _ignored(repo, '.claude/.archeus-bak.json')


def test_touch_ignores_recorded_bak_that_lost_its_exclude_line(repo, no_side_effects):
    assert _write(repo, '# mine\n')
    _drop_exclude_line(repo, '/CLAUDE.md.bak')
    assert not _ignored(repo, 'CLAUDE.md.bak')
    assert cm.upsert_block(str(repo), S, E, '')[0]
    assert _ignored(repo, 'CLAUDE.md.bak')


def test_touch_leaves_an_unrecorded_bak_alone(repo):
    (repo / 'CLAUDE.md.bak').write_text('the user\'s backup\n', encoding='utf-8')
    assert cm.upsert_block(str(repo), S, E, '')[0]
    assert not _ignored(repo, 'CLAUDE.md.bak')


def test_touch_does_not_ignore_a_recorded_bak_that_is_gone(repo, no_side_effects):
    assert _write(repo, '# mine\n')
    (repo / 'CLAUDE.md.bak').unlink()
    _drop_exclude_line(repo, '/CLAUDE.md.bak')
    assert cm.upsert_block(str(repo), S, E, '')[0]
    assert '/CLAUDE.md.bak' not in _exclude(repo)


def test_touch_does_not_ignore_a_recorded_bak_that_git_now_tracks(repo, no_side_effects):
    assert _write(repo, '# mine\n')
    _git(repo, 'add', '-f', 'CLAUDE.md.bak')
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@t',
                    'commit', '-q', '-m', 'x'], check=True)
    _drop_exclude_line(repo, '/CLAUDE.md.bak')
    assert cm.upsert_block(str(repo), S, E, '')[0]
    assert '/CLAUDE.md.bak' not in _exclude(repo)


# ── T-2797 F12: exclude_from_git says whether it wrote ──────────────────────

def test_exclude_from_git_reports_whether_it_wrote(repo):
    assert c.exclude_from_git(str(repo), ['CLAUDE.md']) is True
    assert c.exclude_from_git(str(repo), ['CLAUDE.md']) is False


def test_scaffold_says_which_exclude_entry_it_wrote(repo, no_side_effects, monkeypatch):
    shown = []
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: shown.append(msg))
    monkeypatch.setattr(cm, 'open_in_editor', lambda p: None)
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    assert cm.scaffold_claude_md(str(repo))
    assert any('/CLAUDE.md' in m and 'info/exclude' in m for m in shown), shown


# ── T-2797 F4 / T-2804 F7: ai_scaffold (driven through the stream fake) ─────

BODY = '# Proj\n\n## Build\n\n' + '- keep this line: run the suite before every commit.\n' * 6


@pytest.fixture
def ai_quiet(monkeypatch, no_side_effects, repo):
    lines = [json.dumps({'type': 'result', 'result': BODY})]
    real_popen = subprocess.Popen
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm.time, 'sleep', lambda s: None)
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda argv, x: (argv, None))
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(cm, 'open_in_editor', lambda p: None)
    monkeypatch.setattr(subprocess, 'Popen',
                        lambda argv, **kw: FakeProc(lines) if argv[0] == 'claude' else real_popen(argv, **kw))
    monkeypatch.setattr(cm, 'scaffold_claude_md',
                        lambda *a, **k: pytest.fail('fell back to the scaffold'))


def test_claude_md_that_appears_during_confirm_is_not_overwritten(ai_quiet, monkeypatch, repo):
    user = '# my own file\n'

    def confirm(existing, final, title):
        (repo / 'CLAUDE.md').write_text(user, encoding='utf-8')
        return True
    monkeypatch.setattr(diffview, 'confirm', confirm)
    cm.ai_scaffold_claude_md(str(repo))
    assert (repo / 'CLAUDE.md').read_text(encoding='utf-8') == user
    assert '/CLAUDE.md' not in _exclude(repo)


def test_bak_flag_is_read_under_the_write_lock(ai_quiet, monkeypatch, repo):
    (repo / 'CLAUDE.md').write_text('# old\n', encoding='utf-8')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    lock = threading.Lock()

    class RacingWriter:
        """another writer lands the .bak just before this one gets the lock"""
        def __enter__(self):
            (repo / 'CLAUDE.md.bak').write_text('racing writer\n', encoding='utf-8')
            lock.acquire()
            return self

        def __exit__(self, *exc):
            lock.release()
    monkeypatch.setattr(cm, '_path_lock', lambda p: RacingWriter())
    cm.ai_scaffold_claude_md(str(repo))
    assert '/CLAUDE.md.bak' not in _exclude(repo)
    assert not (repo / '.claude' / '.archeus-bak.json').exists()


def test_fresh_ai_scaffold_ignores_the_new_claude_md_and_says_so(ai_quiet, monkeypatch, repo, capsys):
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    cm.ai_scaffold_claude_md(str(repo))
    assert '/CLAUDE.md' in _exclude(repo)
    assert 'info/exclude' in capsys.readouterr().out
