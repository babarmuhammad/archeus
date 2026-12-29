"""T-9346 F4: read_notes checks a caller's held_at the way it checks a file's own date."""

import pytest

from archeus.core.knowledge import ingest


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


@pytest.mark.parametrize('held_at', ['whenever', '2024-02-30', '2024-03-14T09:00:00Z', 7])
def test_a_caller_date_that_is_not_a_real_day_is_refused(tmp_path, held_at):
    p = tmp_path / 'kickoff.md'
    p.write_text('# Kickoff\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p), held_at)


def test_a_caller_date_that_is_a_real_day_is_kept(tmp_path):
    p = tmp_path / 'kickoff.md'
    p.write_text('# Kickoff\n', encoding='utf-8')
    assert ingest.read_notes(str(p), '2024-02-29')['held_at'] == '2024-02-29'
