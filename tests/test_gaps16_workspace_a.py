"""T-1522 · Close the test gaps in claude_sessions/workspace.py status state
mapping and status screen lines (_state_of, _status_lines, print_workspace_status).

Source range: ``claude_sessions/workspace.py`` lines 706-789 at worktree tip
9df6af9c (card line numbers were at 96c7af15). Highest-risk branches first: the
state mapping and the score line (what the user reads as a warning), then the
print path.

Candidate probes, not measured coverage:
 1. workspace.py:706-715  n/a for applicable=False, fresh for a missing name, first match wins
                          -> test_state_of_not_applicable_and_missing
 2. workspace.py:741-743  claude_md fresh is replaced by claude_md_fresh; other states kept
                          -> test_md_state_falls_back_to_fresh_check
 3. workspace.py:760-771  "To raise it" lists only applicable, non-fresh, weighted checks
                          -> test_to_raise_lists_only_weighted_nonfresh
 4. workspace.py:756-758  score colour thresholds 80 / 50 and meter width 20
                          -> test_score_colour_thresholds
 5. workspace.py:733-745  head dash when empty, branch only when present, repo changed = stale
                          -> test_head_and_repo_changed_fields
 6. workspace.py:754      safe False is No in the error colour, True is Yes in the OK colour
                          -> test_safe_to_launch_field
 7. workspace.py:768-770  fix arrow only when _FIXES has the name
                          -> test_fix_suffix_only_when_present
 8. workspace.py:700-716  every state _state_of can return has a dot and a word
                          -> test_every_state_has_dot_and_word
 9. workspace.py:775-787  reconfigure failure swallowed; lines printed in order
                          -> test_print_status_order_and_reconfigure_failure
10. workspace.py:718-772  return shape, manifest passed through unchanged
                          -> test_status_lines_return_shape
"""

import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as cfg, render, workspace  # noqa: E402

ANSI = re.compile(r'\x1b\[[0-9;]*m')


def plain(s):
    return ANSI.sub('', s)


def chk(name, state, applicable=True, detail='detail'):
    return {'name': name, 'state': state, 'applicable': applicable, 'detail': detail}


def use(monkeypatch, checks, score=90, safe=True, head='abc1234', branch='main',
        manifest=None, sessions=3):
    m = {'schema': 1} if manifest is None else manifest
    live = {'repo': {'head_short': head, 'branch': branch},
            'sessions': {'analyzed_count': sessions}, 'mcp_live': []}
    monkeypatch.setattr(workspace, 'compute_status',
                        lambda project_path, proj_folder=None: (m, live, checks, score, safe))


def line_with(lines, label):
    return next(ln for ln in lines if label in plain(ln))


def status(monkeypatch, tmp_path, **kw):
    use(monkeypatch, **kw)
    return workspace._status_lines(str(tmp_path), None)


def test_state_of_not_applicable_and_missing():
    checks = [chk('x', 'invalid', applicable=False),
              chk('d', 'stale'), chk('d', 'invalid')]
    assert workspace._state_of(checks, 'x') == 'n/a'
    assert workspace._state_of(checks, 'missing') == 'fresh'
    assert workspace._state_of(checks, 'd') == 'stale'


def test_md_state_falls_back_to_fresh_check(monkeypatch, tmp_path):
    lines, *_ = status(monkeypatch, tmp_path,
                       checks=[chk('claude_md', 'fresh'), chk('claude_md_fresh', 'stale')])
    assert 'Stale' in line_with(lines, 'CLAUDE.md status')
    lines, *_ = status(monkeypatch, tmp_path,
                       checks=[chk('claude_md', 'stale'), chk('claude_md_fresh', 'fresh')])
    assert 'Stale' in line_with(lines, 'CLAUDE.md status')
    lines, *_ = status(monkeypatch, tmp_path,
                       checks=[chk('claude_md', 'invalid'), chk('claude_md_fresh', 'fresh')])
    assert 'Invalid' in line_with(lines, 'CLAUDE.md status')
    lines, *_ = status(monkeypatch, tmp_path, checks=[chk('claude_md', 'fresh')])
    assert 'Fresh' in line_with(lines, 'CLAUDE.md status')


def test_to_raise_lists_only_weighted_nonfresh(monkeypatch, tmp_path):
    checks = [chk('repo', 'stale', detail='HEAD moved'),
              chk('sessions', 'fresh', detail='fine'),
              chk('manifest', 'stale', applicable=False, detail='not applicable'),
              chk('unknown_check', 'stale', detail='not weighted')]
    lines, *_ = status(monkeypatch, tmp_path, checks=checks)
    idx = next(i for i, ln in enumerate(lines) if 'To raise it' in plain(ln))
    todo = lines[idx + 1:]
    assert len(todo) == 1
    text = plain(todo[0])
    assert 'HEAD moved' in text
    assert f"(+{workspace._WEIGHTS['repo']})" in text
    assert workspace._FIXES['repo'] in text
    assert 'not weighted' not in text and 'not applicable' not in text


def test_score_colour_thresholds(monkeypatch, tmp_path):
    cases = [(80, cfg.C_OK, cfg.C_OK), (50, cfg.C_WARN, cfg.C_WARN),
             (49, cfg.C_ERR, cfg.C_WARN)]
    for score, text_colour, meter_colour in cases:
        lines, _m, got, _s = status(monkeypatch, tmp_path,
                                    checks=[chk('repo', 'fresh')], score=score)
        assert got == score
        line = line_with(lines, 'Workspace freshness score')
        assert f"{text_colour}{score}%" in line
        assert render.meter(score, width=20, color=meter_colour) in line


def test_head_and_repo_changed_fields(monkeypatch, tmp_path):
    lines, *_ = status(monkeypatch, tmp_path, checks=[], head='', branch='')
    assert plain(line_with(lines, 'Repo HEAD')).rstrip().endswith('—')
    lines, *_ = status(monkeypatch, tmp_path, checks=[], head='abc1234', branch='main')
    assert 'abc1234  (main)' in plain(line_with(lines, 'Repo HEAD'))
    lines, *_ = status(monkeypatch, tmp_path, checks=[chk('repo', 'stale')])
    assert 'Yes' in line_with(lines, 'Repo changed')
    lines, *_ = status(monkeypatch, tmp_path, checks=[chk('repo', 'invalid')])
    assert 'No' in line_with(lines, 'Repo changed')


def test_safe_to_launch_field(monkeypatch, tmp_path):
    lines, *_ = status(monkeypatch, tmp_path, checks=[], safe=False)
    assert f"{cfg.C_ERR}No" in line_with(lines, 'Safe to launch')
    lines, *_ = status(monkeypatch, tmp_path, checks=[], safe=True)
    assert f"{cfg.C_OK}Yes" in line_with(lines, 'Safe to launch')


def test_fix_suffix_only_when_present(monkeypatch, tmp_path):
    checks = [chk('repo', 'stale', detail='HEAD moved')]
    lines, *_ = status(monkeypatch, tmp_path, checks=checks)
    assert '→ ' + workspace._FIXES['repo'] in plain(line_with(lines, 'HEAD moved'))
    monkeypatch.setattr(workspace, '_FIXES', {})
    lines, *_ = status(monkeypatch, tmp_path, checks=checks)
    assert '→' not in plain(line_with(lines, 'HEAD moved'))


def test_every_state_has_dot_and_word(monkeypatch, tmp_path):
    states = {'fresh', 'stale', 'invalid', 'n/a'}
    assert states <= set(workspace._DOTS) and states <= set(workspace._WORDS)
    checks = [chk('a', 'fresh'), chk('b', 'stale'), chk('c', 'invalid'),
              chk('d', 'stale', applicable=False)]
    names = ['a', 'b', 'c', 'd', 'missing']
    assert {workspace._state_of(checks, n) for n in names} <= states
    use(monkeypatch, checks=checks)
    workspace._status_lines(str(tmp_path), None)


def test_print_status_order_and_reconfigure_failure(monkeypatch, tmp_path):
    class NoReconfigure(io.StringIO):
        def reconfigure(self, **kw):
            raise OSError('not a console')

    checks = [chk('repo', 'stale', detail='HEAD moved')]
    use(monkeypatch, checks=checks)
    lines, *_ = workspace._status_lines(str(tmp_path), None)
    out = NoReconfigure()
    monkeypatch.setattr(sys, 'stdout', out)
    workspace.print_workspace_status(str(tmp_path))
    expected = (f"\n  {cfg.C_BOLD}Workspace Status{cfg.C_RESET}\n"
                f"  {cfg.C_DIM}{'─' * 16}{cfg.C_RESET}\n"
                + "\n".join(lines) + "\n\n")
    assert out.getvalue() == expected


def test_status_lines_return_shape(monkeypatch, tmp_path):
    m = {'schema': 7, 'marker': object()}
    use(monkeypatch, checks=[chk('repo', 'fresh')], score=64, safe=False, manifest=m)
    got = workspace._status_lines(str(tmp_path), None)
    lines, manifest, score, safe = got
    assert isinstance(lines, list) and all(isinstance(x, str) for x in lines)
    assert manifest is m
    assert score == 64 and safe is False
