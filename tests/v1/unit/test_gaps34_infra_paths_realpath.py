r"""T-3196: `archeus_home()`'s legacy guard must fail closed when `os.path.realpath` raises.

Finding (T-9125 F3, as cited by card T-3196): the OSError from `os.path.realpath`
inside the legacy-`.archeus` guard of `archeus/infra/paths.py` was swallowed
(`except OSError:` / `pass`), so when realpath failed (permission on an ancestor,
a reparse-point error, an unstable target) only the literal spelling was
inspected. A home whose REAL path sits below a `.archeus` directory passed the
guard silently. The guard protects V1 data from legacy cleanup
(`gui_api._managed_path_ok`) deleting anything below ANY directory named
`.archeus`, so it must fail closed: if the guard cannot prove safety it refuses.

Source slice `archeus/infra/paths.py:98-107` as read at implementation time:

    # delete below ANY directory named .archeus, so no V1 home may sit in one.
    # Windows drops trailing spaces and dots from a name, so '.archeus ' is the same dir there.
    strip = ' .' if plat.startswith('win') else ''
    # the spelling and where it resolves: a junction names the legacy directory without its name.
    # A UNC share is not resolved: an offline share would block the call (as homes.py does).
    spellings = [path]
    if not path.startswith(('\\\\', '//')):
        try:
            spellings.append(os.path.realpath(path))
        except OSError as err:
            raise ValueError('ARCHEUS_HOME cannot be resolved, so the legacy check cannot run: %s'

(The raise at 108-109 continues `% err) from err`, then :110-114 runs the
component check over every spelling. NOTE, Qwen: the checkout already failed
closed at 107-109 when this file was written — the card's `pass` was not
present — so probes 1 and 2 were green on arrival. Their red-first behaviour
was instead verified by temporarily restoring the cited `pass` in the source
and re-running this file; see the run report.)

The four probes:

1. test_a_realpath_failure_raises_rather_than_skipping_the_legacy_check —
   `os.path.realpath` raises OSError('permission denied'); the literal home has
   no `.archeus` component, only the (counterfactual) resolved spelling would.
   The swallowed-OSError version returned normally (check skipped); the guard
   must raise ValueError matching 'legacy'.
2. test_a_realpath_failure_on_a_non_legacy_path_still_raises — same OSError,
   nothing legacy about any spelling: any realpath failure refuses the home
   (fail closed), so the fix cannot be weakened to "raise only when the path
   looks suspicious".
3. test_a_unc_path_skips_resolution_legitimately_and_does_not_raise — the
   UNC skip at the `startswith(('\\\\', '//'))` guard pins that a `'//'`
   share is never handed to realpath (an offline share would block the call,
   comment at :101-102).
4. test_a_successful_realpath_still_catches_a_junction_into_legacy — realpath
   succeeds and returns a path containing `.archeus`; the component check
   raises ValueError. Green today; the regression guard.

Fixtures and style follow `tests/v1/conftest.py`: the autouse `archeus_home`
fixture gives every test its own ARCHEUS_HOME under `tmp_path` (here the
resolver is driven by an explicit environ dict instead, like
`test_gaps_infra_paths.py`, so the result is platform-deterministic).
`os.path.realpath` is monkeypatched in every test — never called against the
real filesystem outside `tmp_path`; all synthetic paths are under `tmp_path`
or are pure strings no OS call reads.
"""

import os

import pytest

from archeus.infra import paths


def _raising_realpath(exc):
    def realpath(path, *args, **kwargs):
        raise exc
    return realpath


def _counting_realpath(result):
    calls = []

    def realpath(path, *args, **kwargs):
        calls.append(path)
        return result
    realpath.calls = calls
    return realpath


def test_a_realpath_failure_raises_rather_than_skipping_the_legacy_check(tmp_path, monkeypatch):
    """paths.py:105-109, the OSError arm of the realpath call. The literal spelling
    under tmp_path contains no `.archeus` component; only where it *would* resolve
    does the legacy directory sit. With the swallowed OSError (`pass`) the resolved
    spelling was never inspected and this call returned the home normally — the
    probe fails today for exactly that reason. Fail closed means a ValueError."""
    literal = str(tmp_path / 'plain-home')
    monkeypatch.setattr(os.path, 'realpath', _raising_realpath(OSError('permission denied')))
    with pytest.raises(ValueError, match='legacy'):
        paths.archeus_home({'ARCHEUS_HOME': literal}, 'linux')


def test_a_realpath_failure_on_a_non_legacy_path_still_raises(tmp_path, monkeypatch):
    """paths.py:105-109 again, with nothing legacy about any spelling: a realpath
    failure means the guard cannot prove safety, so it must refuse the home rather
    than return it. Pinned so the fix cannot be weakened to raising only when the
    path 'looks suspicious'."""
    literal = str(tmp_path / 'quiet' / 'archeus-v1')
    monkeypatch.setattr(os.path, 'realpath', _raising_realpath(OSError('permission denied')))
    with pytest.raises(ValueError, match='cannot be resolved'):
        paths.archeus_home({'ARCHEUS_HOME': literal}, 'linux')


def test_a_unc_path_skips_resolution_legitimately_and_does_not_raise(tmp_path, monkeypatch):
    """paths.py:103-104, `if not path.startswith(('\\\\\\\\', '//'))`: a UNC share is
    deliberately not resolved (comment at :101-102 — an offline share would block).
    realpath is patched to record any call and must never fire; the home comes back
    untouched (minus the abspath collapse)."""
    unc = '//server/share/archeus-home'
    realpath = _counting_realpath(str(tmp_path / '.archeus' / 'never'))
    monkeypatch.setattr(os.path, 'realpath', realpath)
    home = paths.archeus_home({'ARCHEUS_HOME': unc}, 'linux')
    assert home == os.path.abspath(unc)
    assert realpath.calls == []


def test_a_successful_realpath_still_catches_a_junction_into_legacy(tmp_path, monkeypatch):
    """paths.py:110-114 over the resolved spelling: a junction whose literal name
    says nothing about legacy resolves into a `.archeus` directory, and the guard
    raises. Green today (with and without the OSError arm); the regression guard
    that the fail-closed change must not break."""
    literal = str(tmp_path / 'plain-home')
    resolved = str(tmp_path / '.archeus' / 'v1')
    monkeypatch.setattr(os.path, 'realpath', _counting_realpath(resolved))
    with pytest.raises(ValueError, match='legacy'):
        paths.archeus_home({'ARCHEUS_HOME': literal}, 'linux')
