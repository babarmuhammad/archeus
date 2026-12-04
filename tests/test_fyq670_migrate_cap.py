import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import jsonstore, migrate


@pytest.fixture
def attempts_path(tmp_path, monkeypatch):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    return migrate._attempts_file()


def test_a_run_that_raises_still_counts_as_an_attempt(attempts_path, monkeypatch):
    def boom():
        raise RuntimeError('disk gone')
    monkeypatch.setattr(migrate, '_run', boom)
    with pytest.raises(RuntimeError):
        migrate.run()
    assert len(json.load(open(attempts_path))) == 1


def test_a_refused_attempt_write_keeps_the_last_readable_copy(attempts_path, monkeypatch):
    now = int(time.time())
    with open(attempts_path, 'w') as f:
        json.dump([now - 10, now - 9, now - 8, now - 7], f)
    monkeypatch.setattr(migrate, '_run', lambda: ([], [('x', 'y')]))
    monkeypatch.setattr(migrate, '_attempts', lambda: [now - 10, now - 9, now - 8, now - 7])
    jsonstore.unreadable.add(os.path.abspath(attempts_path))
    try:
        migrate.run()
        assert json.load(open(attempts_path)) == [now - 10, now - 9, now - 8, now - 7]
    finally:
        jsonstore.unreadable.discard(os.path.abspath(attempts_path))


def test_stamps_from_the_future_or_bools_do_not_hold_the_migration_closed(attempts_path):
    future = int(time.time()) + 10 ** 7
    with open(attempts_path, 'w') as f:
        json.dump([future] * 4 + [True], f)
    assert migrate._attempts() == []
    assert migrate.pending() is True
