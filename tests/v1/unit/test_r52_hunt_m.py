"""Round 52 hunt M: regression tests for two defects (fyq140): a corrupt blob
repaired by put, and a null connection count in presence_label.
"""

from archeus.cli.tui import present as P
from archeus.infra.artifacts import store


def test_put_repairs_a_corrupt_blob_when_the_same_bytes_come_back(tmp_path):
    home = str(tmp_path / 'h')
    data = b'meeting notes: the same bytes'
    sha = store.put(data, home=home)
    with open(store.path_for(sha, home=home), 'wb') as f:
        f.write(b'meeting notes: trunc')
    store.put(data, home=home)
    assert store.get(sha, home=home) == data


def test_presence_label_with_a_null_connection_count_is_text(tmp_path):
    label = P.presence_label({'state': 'connected', 'connections': None, 'last_seen_at': None})
    assert isinstance(label, str)
