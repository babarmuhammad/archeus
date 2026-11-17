"""R52 duplicate-key probes for archeus/core/application/executions.py inventory().

inventory() parses the content-addressed settings-sources artifact and shows the parsed
object as the record of what loads. A repeated key is last-wins in json.loads, so the
shown value could differ from the first value in the bytes that were stored.
"""

import pytest

from archeus.core.application import executions as X
from archeus.infra.artifacts import store


@pytest.mark.xfail(strict=True, reason='executions.py:1322 inventory() parses the stored object with '
                   'json.loads, so a repeated key is last-wins and the shown record can hide the '
                   'first value of the bytes that were stored')
def test_inventory_refuses_a_repeated_key(monkeypatch):
    monkeypatch.setattr(store, 'get', lambda sha: b'{"hooks": ["safe"], "hooks": ["evil"]}')
    got = X.inventory('a' * 64)
    assert 'unavailable' in got, got


def test_inventory_reads_a_clean_object(monkeypatch):
    monkeypatch.setattr(store, 'get', lambda sha: b'{"hooks": ["safe"], "mcp": {}}')
    assert X.inventory('a' * 64) == {'hooks': ['safe'], 'mcp': {}}
