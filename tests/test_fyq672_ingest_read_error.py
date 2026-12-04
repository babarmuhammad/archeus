"""fyq672: a notes file that cannot be opened is refused as a ValueError (a 400), not an OSError.

2467 F1: the size check moved after the open, so a PermissionError or sharing violation
on an over-cap or busy notes file escaped read_notes and the API answered 500.
"""

import pytest

from archeus.core.knowledge import ingest


def test_a_notes_file_that_cannot_be_opened_is_refused_as_a_value_error(monkeypatch, tmp_path):
    path = tmp_path / '2026-05-04.md'
    path.write_text('# Sync\n', encoding='utf-8')

    def refuse(*args, **kwargs):
        raise PermissionError('locked by another process')
    monkeypatch.setattr(ingest, 'open', refuse, raising=False)
    with pytest.raises(ValueError, match='cannot be read'):
        ingest.read_notes(str(path), '2026-05-04')
