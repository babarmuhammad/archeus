"""Q105 (OWNER, 2026-12-09): a folder outside every git repository is judged by its
files and its repo row says "not a git repo"; a git that cannot be asked keeps
"git gave no answer" and the freshness "not judged"; an empty repository is a
repository with no commits yet, not a non-repo.
"""

import subprocess

from claude_sessions import repos
from claude_sessions import workspace as w

README = '# the project readme\n'


def _project(tmp_path, name):
    p = tmp_path / name
    p.mkdir()
    (p / 'README.md').write_text(README, encoding='utf-8')
    return p


def _repo_row(live):
    checks, _score, _safe = w._evaluate(w._empty_manifest(), live)
    return next(c for c in checks if c['name'] == 'repo')


def test_a_folder_outside_every_repo_is_judged_by_files_and_called_not_a_repo(
        tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)
    proj = _project(tmp_path, 'plain')

    live = w._gather_live(str(proj), None)

    assert live['repo_ready'] is True
    assert live['file_hashes']['README.md']['sha256'] != ''
    row = _repo_row(live)
    assert row['detail'] == 'not a git repo'
    assert row['applicable'] is False


def test_a_folder_above_which_a_repo_exists_and_git_gives_no_answer_stays_not_judged(
        tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)
    outer = _project(tmp_path, 'outer')
    (outer / '.git').mkdir()
    inner = outer / 'sub'
    inner.mkdir()

    live = w._gather_live(str(inner), None)

    assert live['repo_ready'] is False
    row = _repo_row(live)
    assert row['detail'] == 'git gave no answer (not a repo, or git is down)'
    assert row['applicable'] is False


def test_an_empty_repository_is_a_repo_with_no_commits_yet(tmp_path):
    proj = _project(tmp_path, 'empty')
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)

    live = w._gather_live(str(proj), None)

    assert live['repo_ready'] is True
    assert live['repo']['head_sha'] == ''
    row = _repo_row(live)
    assert row['detail'] == 'no commits yet'
    assert row['applicable'] is False
