"""fyq698 triage: write_json's "never overwrite" holds under a race, because the
final name is claimed with an exclusive link, not an overwriting replace
(review T-9338 #7)."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.pv20_mxc import fixtures


def test_write_json_never_replaces_a_file_that_appeared_after_the_check(tmp_path, monkeypatch):
    target = tmp_path / 'summary.json'
    real_lexists = os.path.lexists
    # the other writer lands between the check and the rename
    monkeypatch.setattr(fixtures.os.path, 'lexists',
                        lambda p: False if Path(p) == target else real_lexists(p))
    target.write_text('first run', encoding='utf-8')
    with pytest.raises(FileExistsError):
        fixtures.write_json(target, {'run': 2})
    assert target.read_text(encoding='utf-8') == 'first run'
    assert not [p for p in tmp_path.iterdir() if p.name.endswith('.pv20-tmp')]
