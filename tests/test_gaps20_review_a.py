"""T-1637: claude_sessions/review.py lines 199-278 (render_lines, review_screen,
review_cli, _supports_color).

Selected probes, not measured coverage. Closest existing tests:
tests/test_review.py::test_render_lines_reports_count (one finding, no empty
diff, no filtered note) and the T-1357 / T-1358 cards for run_review and
get_diff. None of the CLI or screen functions is covered elsewhere.
"""

import sys

from claude_sessions import review
from claude_sessions import ui
from claude_sessions import render


def _result(**kw):
    base = {'empty': False, 'findings': [], 'raw_count': 0, 'min': 80}
    base.update(kw)
    return base


def _git_repo(tmp_path):
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    return repo


class _Tty:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        return self._tty


def test_render_lines_empty_diff_is_one_line():
    out = review.render_lines(_result(empty=True))
    assert len(out) == 1
    assert 'No changes to review' in render.strip_ansi(out[0])


def test_render_lines_filtered_note_and_finding_layout():
    none_left = review.render_lines(_result(raw_count=3))
    assert 'No issues found above the confidence threshold' in render.strip_ansi(none_left[0])
    assert '(3 lower-confidence note(s) filtered out below 80%)' in render.strip_ansi(none_left[0])

    finding = {'file': 'a.py', 'line': 7, 'severity': 'high', 'category': 'bug',
               'confidence': 99, 'summary': 'bug here', 'detail': '  fix it  '}
    out = [render.strip_ansi(ln) for ln in review.render_lines(_result(findings=[finding]))]
    assert out[0] == 'Found 1 issue(s):'
    assert out[1] == ''
    assert out[2].startswith('● HIGH')
    assert '[bug, 99%]' in out[2] and out[2].endswith('a.py:7')
    assert out[3] == '    bug here'
    assert out[4] == '    fix it'
    assert out[5] == ''


def test_review_cli_branch_value_is_not_a_path(monkeypatch, tmp_path, capsys):
    repo = _git_repo(tmp_path)
    seen = {}

    def fake_run_review(project_path, proj_folder, **kw):
        seen['path'] = project_path
        seen.update(kw)
        return _result(empty=True)

    monkeypatch.setattr(review, 'run_review', fake_run_review)
    assert review.review_cli(['--branch', 'develop', str(repo)]) == 0
    assert seen['base'] == 'develop'
    assert seen['path'] == str(repo)


def test_review_cli_non_repo_returns_one(monkeypatch, tmp_path, capsys):
    plain = tmp_path / 'plain'
    plain.mkdir()
    monkeypatch.setattr(review, '_git', lambda *a, **k: '')
    called = []
    monkeypatch.setattr(review, 'run_review', lambda *a, **k: called.append(1))
    assert review.review_cli([str(plain)]) == 1
    assert called == []
    assert 'Not a git repository' in capsys.readouterr().out


def test_review_cli_subdirectory_of_repo_proceeds(monkeypatch, tmp_path, capsys):
    sub = tmp_path / 'repo' / 'pkg'
    sub.mkdir(parents=True)
    monkeypatch.setattr(review, '_git', lambda *a, **k: 'true\n')
    monkeypatch.setattr(review, 'run_review',
                        lambda *a, **k: _result(empty=True))
    assert review.review_cli([str(sub)]) == 0


def test_review_cli_bad_min_confidence_falls_back_to_none(monkeypatch, tmp_path):
    repo = _git_repo(tmp_path)
    seen = {}
    monkeypatch.setattr(review, 'run_review',
                        lambda *a, **k: seen.update(k) or _result(empty=True))
    review.review_cli(['--min-confidence', 'high', str(repo)])
    assert seen['min_confidence'] is None
    assert seen['silent'] is True


def test_review_cli_unknown_flag_is_ignored(monkeypatch, tmp_path):
    repo = _git_repo(tmp_path)
    seen = {}

    def fake_run_review(project_path, proj_folder, **kw):
        seen['path'] = project_path
        return _result(empty=True)

    monkeypatch.setattr(review, 'run_review', fake_run_review)
    assert review.review_cli(['--verbose', str(repo)]) == 0
    assert seen['path'] == str(repo)


def test_review_cli_strips_ansi_when_not_a_tty(monkeypatch, tmp_path, capsys):
    repo = _git_repo(tmp_path)
    finding = {'file': 'a.py', 'line': 7, 'severity': 'high', 'category': 'bug',
               'confidence': 99, 'summary': 'bug here', 'detail': 'fix it'}
    result = _result(findings=[finding])
    assert '\x1b' in '\n'.join(review.render_lines(result))
    monkeypatch.setattr(review, 'run_review', lambda *a, **k: result)
    assert review.review_cli([str(repo)]) == 0
    out = capsys.readouterr().out
    assert '\x1b' not in out
    assert 'a.py:7' in out and 'bug here' in out


def test_supports_color_follows_isatty(monkeypatch):
    monkeypatch.setattr(sys, 'stdout', _Tty(True))
    assert review._supports_color() is True
    monkeypatch.setattr(sys, 'stdout', _Tty(False))
    assert review._supports_color() is False


def test_review_screen_refuses_outside_repo(monkeypatch, tmp_path):
    monkeypatch.setattr(review, '_git', lambda *a, **k: '')
    ran = []
    paged = []
    flashes = []
    monkeypatch.setattr(review, 'run_review', lambda *a, **k: ran.append(1))
    monkeypatch.setattr(ui, 'pager', lambda *a, **k: paged.append(1))
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashes.append(msg))
    review.review_screen(str(tmp_path), None, 'proj')
    assert ran == [] and paged == []
    assert flashes and 'Not a git repository' in flashes[0]


def test_review_screen_pages_rendered_lines_inside_repo(monkeypatch, tmp_path):
    monkeypatch.setattr(review, '_git', lambda *a, **k: 'true\n')
    monkeypatch.setattr(review, 'run_review', lambda *a, **k: _result(empty=True))
    pages = []
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, **k: pages.append(lines))
    review.review_screen(str(tmp_path), None, 'proj')
    assert len(pages) == 1
    assert 'No changes to review' in render.strip_ansi(pages[0][0])
