import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq593-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from archeus.core.knowledge import ingest  # noqa: E402


def test_notes_that_grow_past_the_cap_after_the_size_check_are_refused(tmp_path, monkeypatch):
    path = tmp_path / 'meeting 2026-12-01.md'
    path.write_bytes(b'# m\n' + b'a' * (ingest.MAX_NOTES_BYTES + 1))
    monkeypatch.setattr(ingest.os.path, 'getsize', lambda p: 10)
    with pytest.raises(ValueError, match='over'):
        ingest.read_notes(str(path), '2026-12-01')
