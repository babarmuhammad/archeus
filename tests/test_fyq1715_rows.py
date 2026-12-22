import contextlib
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.node import local
from archeus.node.local import LocalNode
from claude_sessions import connections, repos, worktrees
from test_fyq1678_worker_brief import _task
from v1.conftest import archeus_home  # noqa: F401 (fixture)
from v1.integration.conftest import db  # noqa: F401 (fixture)
from v1.integration.test_execution import x  # noqa: F401 (fixture)


def _board(monkeypatch, tmp_path, *, kind):
    monkeypatch.setattr(connections, '_discover_repos', lambda *a, **k: [str(tmp_path)])
    monkeypatch.setattr(repos, 'classify', lambda p: kind)
    monkeypatch.setattr(repos, '_git', lambda *a, **k: None)
    monkeypatch.setattr(worktrees, '_git', lambda *a, **k: None)
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda *a, **k: {})
    saved = []
    monkeypatch.setattr(repos, 'remember', lambda m: saved.append(dict(m)))
    (repo,) = worktrees.project_board(str(tmp_path))['repos']
    return repo, saved


def test_a_repo_git_did_not_answer_for_is_unknown_not_clean(monkeypatch, tmp_path):
    repo, saved = _board(monkeypatch, tmp_path, kind='repo')
    assert repo['unavailable']
    assert (repo['dirty'], repo['ahead'], repo['behind']) == (None, None, None)
    assert saved == [{}]


def test_a_submodule_git_did_not_answer_for_is_unknown_not_clean(monkeypatch, tmp_path):
    repo, saved = _board(monkeypatch, tmp_path, kind='submodule')
    assert repo['dirty'] is None
    assert repo['worktrees'][0]['dirty'] is None and repo['worktrees'][0]['ahead'] is None
    assert saved == [{}]


def test_a_damaged_hook_row_does_not_stop_the_denial_count():
    rows = [('{"by_policy": true}',), ('{"n": 2',), ('[1]',), ('{"by_policy": true}',)]
    conn = SimpleNamespace(execute=lambda *a: iter(rows))
    assert X._denials(conn, 'e') == (2, 2)


def test_git_is_not_asked_without_a_project_folder(monkeypatch):
    monkeypatch.setattr(local.proc, 'which', lambda *a, **k: 1 / 0)
    assert LocalNode().git_diff(None, 'a' * 40, 'b' * 40, max_bytes=10) is None


def test_git_is_asked_before_the_launch_read_opens(x, monkeypatch):  # noqa: F811
    depth, asked = [0], []
    real_read, real_head = x.db.read, x.manager.node.git_head

    @contextlib.contextmanager
    def read():
        with real_read() as conn:
            depth[0] += 1
            try:
                yield conn
            finally:
                depth[0] -= 1

    def git_head(d):
        asked.append(depth[0])
        return real_head(d)

    monkeypatch.setattr(x.db, 'read', read)
    monkeypatch.setattr(x.manager.node, 'git_head', git_head)
    mid = x.ready(_task())
    x.drive(mid, lambda: x.exe(mission_id=mid))
    assert asked and set(asked) == {0}
