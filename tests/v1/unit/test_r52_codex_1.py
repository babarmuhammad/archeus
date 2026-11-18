"""R52 probes for the Codex int27 review, findings 1 and 3: canonical._glob_base (a
wildcard followed by `..`, judged against the boundary it drops to) and the Windows
device-name predicate in policy/rules.py, which must match infra/paths.py.

Findings 1 and 3 are strict xfails until their fixes land; each names its file:line.
"""

import pytest

from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R

CTX = {'workdir': 'workspace-root', 'branch': None, 'remotes': {}}


@pytest.mark.xfail(strict=True, reason='canonical.py:428 a wildcard before `..` is dropped, so '
                   'src/*/../secret is judged as `secret`, although it reaches src/secret')
def test_a_glob_with_a_wildcard_before_dotdot_is_not_judged_under_the_name_it_drops_to():
    actions, unclassified = C.canonicalise('Glob', {'pattern': 'src/*/../secret'}, CTX)
    targets = {p for a in actions for p in (a.paths or ())}
    assert unclassified or not any(R.inside(t, 'secret/**') for t in targets), targets


@pytest.mark.xfail(strict=True, reason='policy/rules.py:158 _DEVICE_STEM lacks the superscript COM '
                   'digits that infra/paths.py:105 _DEVICE recognises')
@pytest.mark.parametrize('digit', [chr(0xB9), chr(0xB2), chr(0xB3)])
def test_a_com_device_with_a_superscript_digit_is_not_inside_a_base(digit):
    assert R.inside('base/COM' + digit + '.txt', 'base/**') is False


@pytest.mark.xfail(strict=True, reason='policy/rules.py:158 _DEVICE_STEM lacks CONIN$ and CONOUT$ '
                   'that infra/paths.py:105 _DEVICE recognises')
@pytest.mark.parametrize('name', ['CONOUT$', 'CONIN$', 'conout$.txt'])
def test_a_console_device_name_is_not_inside_a_base(name):
    assert R.inside('base/' + name, 'base/**') is False


@pytest.mark.parametrize('name', ['CON', 'NUL.txt', 'COM1', 'lpt9.log', 'COM5 '])
def test_a_classic_device_name_is_not_inside_a_base(name):
    assert R.inside('base/' + name, 'base/**') is False
