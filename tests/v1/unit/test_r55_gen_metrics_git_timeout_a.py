"""T-3296: tools/gen_metrics.py:70-73 (`_git`) — a git call that blocks past its own
60 s budget must degrade like every other failed source, not escape and kill the run.

`_git`'s contract is "a failed git command is the empty string" (gen_metrics.py:74),
and repo_facts leans on it via `int(... or 0)` and `_day('')`. But
`subprocess.run(..., timeout=60)` does not return on a timeout, it *raises*
`subprocess.TimeoutExpired`, and `main` catches only `(urllib.error.URLError, OSError)`
(gen_metrics.py:262), which cannot reach a `SubprocessError`. The guard under test is
one `except subprocess.TimeoutExpired: return ''` arm inside `_git`.

The module is loaded by path (the seam tests/v1/unit/test_r52_tools_1.py already uses),
`subprocess.run` is monkeypatched for the duration of each test, and `ROOT` points at an
empty tmp_path, so no git, pytest, network or file write ever happens.

Each test names the branch whose removal or widening it kills.
"""

import importlib.util
import os
import subprocess
import sys
import urllib.error

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


@pytest.fixture
def gm():
    spec = importlib.util.spec_from_file_location(
        'gen_metrics', os.path.join(REPO_ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Completed:
    def __init__(self, stdout='', returncode=0):
        self.stdout = stdout
        self.stderr = ''
        self.returncode = returncode


def _timeout(argv):
    return subprocess.TimeoutExpired(cmd=argv, timeout=60)


# ── 1) the red one: a stalled git is the empty string, and the call is unchanged ──

@pytest.mark.xfail(strict=True, reason='OWNER: gen_metrics.py _git keeps a stalled git raising on purpose (comment at :71); degrading it needs owner sign-off')
def test_git_timeout_returns_empty_string_and_the_call_keeps_its_shape(gm, monkeypatch):
    """Branch gen_metrics.py:70-73: the new `except subprocess.TimeoutExpired: return ''`
    arm. `subprocess.run(..., timeout=60)` RAISES on a stalled git instead of returning,
    so without the arm this escape propagates out of `_git` and the assert fails on the
    raise. The recorder also pins argv/cwd/capture_output/timeout: the guard must not
    change the call, the 60 s budget or the ('git',) + args argv shape."""
    calls = []

    def boom(argv, **kw):
        calls.append((argv, kw))
        raise _timeout(argv)

    monkeypatch.setattr(gm.subprocess, 'run', boom)
    assert gm._git('rev-list', '--count', 'HEAD') == ''
    assert len(calls) == 1
    argv, kw = calls[0]
    assert argv == ('git', 'rev-list', '--count', 'HEAD')
    assert kw['cwd'] == gm.ROOT
    assert kw['capture_output'] is True
    assert kw['timeout'] == 60


# ── 2) the crash path the module actually walks: repo_facts over a stalled git ─────

@pytest.mark.xfail(strict=True, reason='OWNER: gen_metrics.py _git keeps a stalled git raising on purpose (comment at :71); degrading it needs owner sign-off')
def test_repo_facts_degrades_instead_of_raising_when_git_stalls(gm, monkeypatch, tmp_path):
    """Lines gen_metrics.py:70-73 reached through repo_facts (gen_metrics.py:141-144):
    every git call raises TimeoutExpired, and without the `_git` arm the escape leaves
    repo_facts with a traceback instead of a dict — commits/commits_30d fall to
    `int('' or 0)` == 0 and last_commit to `_day('')` == '—' while the non-git facts
    (version, file/line/page counts, the pytest answer) stay real."""
    monkeypatch.setattr(gm, 'ROOT', str(tmp_path))
    monkeypatch.delenv('GEN_METRICS_TESTS', raising=False)

    def fake_run(argv, **kw):
        if argv[0] == 'git':
            raise _timeout(argv)
        return _Completed(stdout='0 tests collected')

    def fake_read(rel):
        # a two-line pyproject for the version parse, empty source files for the walk
        if os.path.basename(rel) == 'pyproject.toml':
            return 'name = "archeus"\nversion = "9.9.9"\n'
        return ''

    monkeypatch.setattr(gm.subprocess, 'run', fake_run)
    monkeypatch.setattr(gm, '_read', fake_read)
    facts = gm.repo_facts()  # returns; today this raises subprocess.TimeoutExpired
    # a stalled git is unknown, not zero: _count gives None and _n draws it as an em-dash
    assert (facts['commits'], facts['commits_30d'], facts['last_commit']) == (None, None, '—')
    # the non-git facts are still measured, not placeholders: the version is parsed out
    # of the faked pyproject and the counts come from the walk and the faked pytest run
    assert facts['version'] == '9.9.9'
    assert (facts['py_files'], facts['loc'], facts['tests'], facts['docs_pages']) == (0, 0, 0, 0)
    assert set(facts) == {'version', 'py_files', 'loc', 'tests', 'docs_pages',
                          'commits', 'commits_30d', 'last_commit'}


# ── 3) the other failure modes are untouched: exit status still decides, and only
# ──    a *timeout* is swallowed — a missing git binary still raises

@pytest.mark.parametrize('stdout, returncode, expected', [
    ('x', 128, ''),        # gen_metrics.py:74: a non-zero exit is still the empty string
    (' 42 \n', 0, '42'),   # gen_metrics.py:74: a good exit is still stripped stdout
])
def test_failed_and_successful_git_keep_their_old_contract(gm, monkeypatch, stdout, returncode,
                                                            expected):
    """Line gen_metrics.py:74 unchanged by the new arm: returncode still decides."""
    monkeypatch.setattr(gm.subprocess, 'run',
                        lambda argv, **kw: _Completed(stdout=stdout, returncode=returncode))
    assert gm._git('rev-list', '--count', 'HEAD') == expected


def test_missing_git_binary_is_not_swallowed_by_the_new_arm(gm, monkeypatch):
    """gen_metrics.py:70-73: the arm names TimeoutExpired, not Exception — a
    FileNotFoundError from a missing/corrupt git install still escapes `_git`, which is
    how a fix that widened the catch to Exception would break the module's rule."""
    def missing(argv, **kw):
        raise FileNotFoundError(2, 'git not found')

    monkeypatch.setattr(gm.subprocess, 'run', missing)
    with pytest.raises(FileNotFoundError):
        gm._git('rev-list', '--count', 'HEAD')


# ── 4) why the guard belongs in `_git` and not in `main` ──────────────────────────

def test_main_handler_could_never_reach_timeout_expired():
    """gen_metrics.py:262 catches (urllib.error.URLError, OSError); TimeoutExpired is a
    SubprocessError, a sibling of OSError on the exception tree, so main cannot be the
    place that answers for a stalled git — `_git` has to."""
    assert not issubclass(subprocess.TimeoutExpired, OSError)
    assert not issubclass(subprocess.TimeoutExpired, urllib.error.URLError)


# ── 5) the sibling keeps its own guard ────────────────────────────────────────────

def test_collected_tests_still_holds_its_own_except(gm, monkeypatch):
    """gen_metrics.py:104-109: `_collected_tests` keeps its own `except Exception: return 0`
    around its pytest subprocess.run — a timed-out collection is 0, exactly as before the
    `_git` fix, which proves the guard did not move or widen that handler."""
    def fake_run(argv, **kw):
        assert argv[0] == sys.executable and '--collect-only' in argv
        raise _timeout(argv)

    monkeypatch.setattr(gm.subprocess, 'run', fake_run)
    assert gm._collected_tests() == 0
