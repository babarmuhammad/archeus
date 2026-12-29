"""fyq866 OWNER pin: a deny check that cannot resolve its path could answer "inside" instead of "outside".

base._inside guards three deny checks (a banned root, the scratch toolchain, a PATH entry) and answers
False on a realpath error. The existing pin test_2_base_inside_answers_false_for_eloop (T-9086) asserts
that answer on purpose, so changing it needs the owner. Recommendation: answer True (fail closed) and
move that pin to the new behaviour.
"""
import os

import pytest

from archeus.harnesses import base


@pytest.mark.xfail(strict=True, reason='OWNER: base._inside answers False when realpath raises, so the '
                   'deny checks let the entry through. Existing pin test_2_base_inside_answers_false_for_eloop '
                   '(T-9086) asserts False on purpose. Recommendation: answer True and move that pin.')
@pytest.mark.parametrize('err', [OSError('symlink loop'), ValueError('embedded null')])
def test_owner_a_path_that_cannot_be_resolved_counts_as_inside_the_banned_root(monkeypatch, err):
    def boom(p, *a, **k):
        raise err
    monkeypatch.setattr(os.path, 'realpath', boom)
    assert base._inside('some/entry', ['some/banned']) is True
