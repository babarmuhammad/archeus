"""R52 security check of the device-name refusal in rules.inside (db6d36fd): every
caller that reads inside() == False as 'not covered' must still deny a device
name under a base. The probes use check_boundary (the allow side, where inside()
grants) with string-only paths.

A device name under base/** must come out 'outside' (denied), never 'checked'.
Pure function; nothing touches the disk.
"""

from types import SimpleNamespace

import pytest

from archeus.core.policy import rules
from archeus.core.domain.actions import Action


def _platform(monkeypatch, name):
    # the module reads os.name for the platform, so both branches run on every system
    monkeypatch.setattr(rules, 'os', SimpleNamespace(name=name))


@pytest.fixture
def windows(monkeypatch):
    _platform(monkeypatch, 'nt')


@pytest.mark.parametrize('path', ['base/CON', 'base/NUL.log', 'base/COM1', 'base/sub/AUX '])
def test_a_device_name_under_an_allowed_base_is_outside_the_boundary(windows, path):
    box = rules.check_boundary({'paths': ['base/**']},
                               Action(action_class='write_repo', target='t', paths=[path]), 'action')
    assert 'paths' not in box['checked'], path
    assert 'paths' in box['outside'], path


@pytest.mark.parametrize('path', ['base/CON', 'base/NUL.log', 'base/COM1', 'base/sub/AUX '])
def test_on_posix_a_device_name_under_an_allowed_base_is_inside(monkeypatch, path):
    _platform(monkeypatch, 'posix')
    box = rules.check_boundary({'paths': ['base/**']},
                               Action(action_class='write_repo', target='t', paths=[path]), 'action')
    assert 'paths' in box['checked'], path


@pytest.mark.parametrize('path', ['base/src/x.py', 'base/CONFIG.txt', 'base/NULLABLE'])
def test_an_ordinary_name_under_the_base_stays_inside(path):
    box = rules.check_boundary({'paths': ['base/**']},
                               Action(action_class='write_repo', target='t', paths=[path]), 'action')
    assert 'paths' in box['checked'], path
