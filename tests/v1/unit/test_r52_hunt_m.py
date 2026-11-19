"""Round 52 hunt M: strict xfail probes for two defects (fyq140).

Each probe states the behaviour a caller needs. The xfail reason names the
defect; under --runxfail the failure must be the one the reason names.
"""

import pytest

from archeus.cli.tui import present as P
from archeus.infra.artifacts import store


@pytest.mark.xfail(strict=True, reason='put() over a corrupt blob with the same bytes returns the '
                   'sha and keeps the corrupt file, so get() raises ValueError corrupt')
def test_put_repairs_a_corrupt_blob_when_the_same_bytes_come_back(tmp_path):
    home = str(tmp_path / 'h')
    data = b'meeting notes: the same bytes'
    sha = store.put(data, home=home)
    with open(store.path_for(sha, home=home), 'wb') as f:
        f.write(b'meeting notes: trunc')
    store.put(data, home=home)
    assert store.get(sha, home=home) == data


@pytest.mark.xfail(strict=True, reason='presence_label formats connections with %d, so a null '
                   'count raises TypeError in the Clients screen')
def test_presence_label_with_a_null_connection_count_is_text(tmp_path):
    label = P.presence_label({'state': 'connected', 'connections': None, 'last_seen_at': None})
    assert isinstance(label, str)
