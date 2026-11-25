"""Codex design review of the r53 spawn/inspection/hook cards: the mailbox listing and the
manifest read are bounded while they happen, not only checked before."""

import pytest

from archeus.core.world import inspection
from archeus.harnesses import hook


def test_a_mailbox_with_too_many_entries_is_not_listed_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(hook, 'RESERVE_MAX_ENTRIES', 5)
    for i in range(20):
        (tmp_path / ('%d.lock' % (i + 1))).write_text('')
    with pytest.raises(OSError, match='too large'):
        hook._reserve(str(tmp_path), {'x': 1})


def test_a_manifest_that_grew_after_the_size_check_is_not_read_whole(tmp_path, monkeypatch):
    path = tmp_path / 'package.json'
    path.write_text('{"a": "' + 'x' * 400 + '"}')
    monkeypatch.setattr(inspection.os.path, 'getsize', lambda p: 10)
    with pytest.raises(OSError, match='larger than'):
        inspection._read(str(path), limit=100)
