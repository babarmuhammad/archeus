import os
from types import SimpleNamespace

import pytest

from archeus.core.application import resources
from archeus.core.domain.actions import Action
from archeus.node import seed
from claude_sessions import config, events, plan_execute, sessions, store, system_prompt


def test_plan_execute_path_has_no_trailing_separator_when_base_path_is_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda folder: ['/x'])
    monkeypatch.setattr(store, 'workfile', lambda project, name: str(tmp_path / name))
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', lambda *a: None)
    monkeypatch.setenv('PATH', '')
    _, env = plan_execute.build_exec_launch('/proj', str(tmp_path), 'task', '')
    assert env['PATH'] == '/x'


def test_feed_reading_without_observed_at_is_refused_not_raised():
    assert resources._feed_reading_ok({'windows': {}, 'source': 's'}) is False


def test_feed_reading_without_windows_or_source_is_refused_not_raised():
    assert resources._feed_reading_ok({'observed_at': 1_700_000_000}) is False
    assert resources._feed_reading_ok({'observed_at': 1_700_000_000, 'windows': {}}) is False


def test_feed_reading_with_its_keys_is_accepted():
    assert resources._feed_reading_ok({'observed_at': 1_700_000_000, 'windows': {},
                                       'source': 's'}) is True


@pytest.mark.parametrize('argv', [['git', {'a': 1}], ['git', ['x']], ['git', ()]])
def test_action_refuses_a_container_member_instead_of_stringifying_it(argv):
    with pytest.raises(ValueError):
        Action(action_class='exec', target='git', argv=argv)


def test_busy_warning_throttle_survives_a_wall_clock_step_back(tmp_path, monkeypatch, capsys):
    from contextlib import contextmanager
    clock = {'wall': 1_700_000_000.0, 'mono': 5_000.0}
    monkeypatch.setattr(events, 'time', SimpleNamespace(
        time=lambda: clock['wall'], monotonic=lambda: clock['mono'], sleep=lambda s: None))
    monkeypatch.setattr(events, 'path', lambda: str(tmp_path / 'events.jsonl'))
    monkeypatch.setattr(events, '_busy_warned_at', 0.0)

    @contextmanager
    def busy(p):
        yield False
    monkeypatch.setattr(events, '_exclusive', busy)
    events.record('alpha', 'first failure')
    clock['wall'] -= 1000
    clock['mono'] += 61
    events.record('bravo', 'second failure')
    assert capsys.readouterr().err.count('archeus events: lock busy') == 2


def test_seed_copy_read_failure_names_the_relative_path_only(tmp_path, monkeypatch):
    src = tmp_path / 'src.bin'
    src.write_bytes(b'data')
    dst = tmp_path / 'dst.bin'

    def unreadable(path):
        raise PermissionError(13, 'denied', str(path))
        yield b''  # pragma: no cover
    monkeypatch.setattr(seed, '_read', unreadable)
    with pytest.raises(seed.SeedError) as info:
        seed._copy(str(src), str(dst), 'pkg/src.bin')
    assert 'pkg/src.bin' in str(info.value)
    assert str(tmp_path) not in str(info.value)
    assert isinstance(info.value, OSError)
