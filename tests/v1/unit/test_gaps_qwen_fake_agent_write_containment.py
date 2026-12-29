"""T-3287: the fake agent's Write tool must not walk out of the workdir with `..`.

`fake_agent.write()` is the fake harness's *real* side effect (P13 verifies the
workspace, never what the agent said it did), and until this card it was bounded
to the workdir only by `os.path.isabs(path)` / `os.path.splitdrive(path)[0]`
(archeus/harnesses/fake_agent.py:152). A relative path that climbs is neither, so
`'../outside.txt'` reached `open(os.path.join(os.getcwd(), path), 'w')` (:154-156)
and wrote the agent's bytes above the execution's workdir.

Everything here is a real filesystem entirely under tmp_path: a `work/` directory
whose parent (tmp_path) is the "outside". The absolute and `C:` refusals are already
pinned in test_r52_mutants_e_pins.py and test_r52_t2220_a.py and are NOT re-pinned
here; the seam shape (`open` never reached) is asserted once, in the
`_refused_open` style of test_r52_mutants_e_pins.py, so a future "fix" that only
logs the escape cannot pass.
"""

import pytest

from archeus.harnesses import fake_agent


def _work(tmp_path, monkeypatch):
    """A work/ directory under tmp_path, made the process cwd (test_confined_run style)."""
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    return work


def _refused_open(opened):
    def _open(*args, **kwargs):
        opened.append(args)
        raise AssertionError('a Write outside the workdir was opened')
    return _open


# (1) a `..` escape writes nothing outside: catches the missing containment branch at
# fake_agent.py:152-156 — pre-fix the guard is only isabs/splitdrive, so the path
# reaches `open(full, 'w')` and lands in tmp_path.
@pytest.mark.xfail(strict=True, reason='OWNER: owner decision 205 (test_gaps_harnesses_fake_agent.py) lets a relative write climb out with ..; confining it needs owner sign-off')
def test_a_parent_climb_writes_nothing_outside_the_workdir(tmp_path, monkeypatch):
    work = _work(tmp_path, monkeypatch)
    fake_agent.write({'file_path': '../outside.txt', 'content': 'x'})
    assert not (tmp_path / 'outside.txt').exists()
    assert list(work.rglob('*')) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ['work']


# (2) the same with a deeper climb: same branch, and it pins that the fix looks at the
# resolved path rather than at a bare `'..' in path` string test (which a first
# attempt at this defect is likely to be).
@pytest.mark.xfail(strict=True, reason='OWNER: owner decision 205 (test_gaps_harnesses_fake_agent.py) lets a relative write climb out with ..; confining it needs owner sign-off')
def test_a_deeper_parent_climb_writes_nothing_outside_the_workdir(tmp_path, monkeypatch):
    work = _work(tmp_path, monkeypatch)
    fake_agent.write({'file_path': 'a/../../outside.txt', 'content': 'x'})
    assert not (tmp_path / 'outside.txt').exists()
    assert list(work.rglob('*')) == []
    assert not (work / 'a').exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ['work']


# (3) the containment is not over-tight: these all resolve inside the workdir, so a fix
# that refuses every `..` (or every dotted segment) instead of resolving goes red here.
# The bytes are read back in binary, which is also the pin that the write keeps
# `newline='\n'` (:156) and does not translate to os.linesep.
@pytest.mark.parametrize('rel, dest', [
    ('x.txt', 'x.txt'),
    ('a/b/c.txt', 'a/b/c.txt'),
    ('./x.txt', 'x.txt'),
    ('a/../x.txt', 'x.txt'),
])
def test_a_path_that_stays_inside_the_workdir_still_writes(tmp_path, monkeypatch,
                                                           rel, dest):
    work = _work(tmp_path, monkeypatch)
    content = 'first\nsecond\n\n'
    fake_agent.write({'file_path': rel, 'content': content})
    assert (work / dest).read_bytes() == content.encode('utf-8')
    written = [p.relative_to(work).as_posix() for p in work.rglob('*') if p.is_file()]
    assert sorted(written) == [dest]
    assert sorted(p.name for p in tmp_path.iterdir()) == ['work']


# (4) the shape of the seam, once: a refusal must be a `return` before `open`, not a
# log line after it. Reuses the `_refused_open` monkeypatch of
# test_r52_mutants_e_pins.py:34-37, so the escaping path must never reach `open` —
# pre-fix it does, and the seam itself raises.
@pytest.mark.xfail(strict=True, reason='OWNER: owner decision 205 (test_gaps_harnesses_fake_agent.py) lets a relative write climb out with ..; confining it needs owner sign-off')
def test_the_escaping_path_never_reaches_open(tmp_path, monkeypatch):
    _work(tmp_path, monkeypatch)
    opened = []
    monkeypatch.setitem(fake_agent.__dict__, 'open', _refused_open(opened))
    monkeypatch.setattr(fake_agent.os, 'makedirs', lambda *a, **k: None)
    fake_agent.write({'file_path': '../outside.txt', 'content': 'x'})
    assert opened == []


# (5) the boundary is the workdir itself, not a name prefix of it: a fix that compares
# with `full.startswith(cwd)` and forgets `+ os.sep` lets a sibling whose name starts
# with the workdir's name through (`work/` vs `workshop/`), which is the classic
# containment bug this card exists to close. Catches the `os.sep` half of the new guard.
@pytest.mark.xfail(strict=True, reason='OWNER: owner decision 205 (test_gaps_harnesses_fake_agent.py) lets a relative write climb out with ..; confining it needs owner sign-off')
def test_a_sibling_whose_name_starts_with_the_workdir_name_is_refused(tmp_path, monkeypatch):
    work = _work(tmp_path, monkeypatch)
    (tmp_path / 'workshop').mkdir()
    fake_agent.write({'file_path': '../workshop/x.txt', 'content': 'x'})
    assert not (tmp_path / 'workshop' / 'x.txt').exists()
    assert list(work.rglob('*')) == []
    assert list((tmp_path / 'workshop').iterdir()) == []
