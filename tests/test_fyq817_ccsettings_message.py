import pytest

from claude_sessions import ccsettings, hooks


@pytest.fixture
def unwritable(monkeypatch):
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(hooks, '_unreadable', lambda cfgdir=None: False)
    monkeypatch.setattr(hooks, '_save', lambda s, cfgdir=None: False)


@pytest.mark.xfail(strict=True, reason="OWNER: test_gaps3 pins msg == 'set theme' on a failed save")
def test_a_setting_that_is_not_saved_is_not_reported_as_set(unwritable, tmp_path):
    ok, msg = ccsettings.write('effortLevel', 'high', cfgdir=str(tmp_path))
    assert ok is False
    assert not msg.startswith('set ') and 'not saved' in msg
