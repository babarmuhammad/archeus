"""R52 probes for the Codex int27 review, findings 1 and 3: canonical._glob_base (a
wildcard followed by `..`, judged against the boundary it drops to) and the Windows
device-name predicate in policy/rules.py, which must match infra/paths.py.

Findings 1 and 3 are strict xfails until their fixes land; each names its file:line.
"""

from types import SimpleNamespace

import pytest

from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R

CTX = {'workdir': 'workspace-root', 'branch': None, 'remotes': {}}


def _platform(monkeypatch, name):
    # the module reads os.name for the platform, so both branches run on every system
    monkeypatch.setattr(R, 'os', SimpleNamespace(name=name))


@pytest.fixture
def windows(monkeypatch):
    _platform(monkeypatch, 'nt')


def test_a_glob_with_a_wildcard_before_dotdot_is_not_judged_under_the_name_it_drops_to():
    actions, unclassified = C.canonicalise('Glob', {'pattern': 'src/*/../secret'}, CTX)
    targets = {p for a in actions for p in (a.paths or ())}
    assert unclassified or not any(R.inside(t, 'secret/**') for t in targets), targets


@pytest.mark.parametrize('pattern', ['*/../../secret', 'src/*/../../../secret'])
def test_a_glob_that_climbs_out_after_a_wildcard_is_not_judged_inside(pattern):
    actions, unclassified = C.canonicalise('Glob', {'pattern': pattern}, CTX)
    targets = {p for a in actions for p in (a.paths or ())}
    assert unclassified or not any(p in ('.', 'secret', 'src/secret') for p in targets), targets


@pytest.mark.parametrize('pattern', ['**/../x', 'src/**/../x'])
def test_a_double_star_before_dotdot_is_unclassified(pattern):
    _, unclassified = C.canonicalise('Glob', {'pattern': pattern}, CTX)
    assert unclassified is True


def test_a_glob_that_folds_inside_the_base_keeps_its_folded_target():
    actions, unclassified = C.canonicalise('Glob', {'pattern': 'src/*/../x'}, CTX)
    assert not unclassified
    assert {p for a in actions for p in a.paths} == {'src/x'}


def test_a_rooted_glob_with_a_wildcard_before_dotdot_is_unclassified():
    _, unclassified = C.canonicalise('Glob', {'pattern': '/etc/*/../shadow'}, CTX)
    assert unclassified is True


@pytest.mark.parametrize('digit',[chr(0xB9), chr(0xB2), chr(0xB3)])
def test_a_com_device_with_a_superscript_digit_is_not_inside_a_base(windows, digit):
    assert R.inside('base/COM' + digit + '.txt', 'base/**') is False


@pytest.mark.parametrize('name', ['CONOUT$', 'CONIN$', 'conout$.txt'])
def test_a_console_device_name_is_not_inside_a_base(windows, name):
    assert R.inside('base/' + name, 'base/**') is False


@pytest.mark.parametrize('name', ['CON', 'NUL.txt', 'COM1', 'lpt9.log', 'COM5 '])
def test_a_classic_device_name_is_not_inside_a_base(windows, name):
    assert R.inside('base/' + name, 'base/**') is False


@pytest.mark.parametrize('name', ['CON', 'COM1', 'CONOUT$', 'COM' + chr(0xB9)])
def test_on_posix_a_device_name_is_an_ordinary_file(monkeypatch, name):
    _platform(monkeypatch, 'posix')
    assert R.inside('base/' + name, 'base/**') is True
