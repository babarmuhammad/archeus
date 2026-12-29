"""fyq700 F1: the execution's memory text keeps the freshness and conflict labels of the
package items it renders (context-and-knowledge §2.3, state-machines §11)."""

from types import SimpleNamespace

from archeus.core.context import assemble as A
from archeus.core.domain import entities
from archeus.core.homes import Homes


def _memory(monkeypatch, item):
    pkg = SimpleNamespace(entity=SimpleNamespace(items=[item]))
    knowledge = SimpleNamespace(entity=SimpleNamespace(
        project_id=None, origin='explicit',
        state='CONFIRMED', valid_until=None, type='DECISION', title='Layout', text='Use the grid.'))
    monkeypatch.setattr(A.rows, 'get', lambda conn, cls, id_: (
        pkg if cls is entities.ContextPackage else knowledge))
    return A.memory_text(None, 'pkg1', Homes([], []))


def test_memory_text_labels_a_stale_item_with_its_reason(monkeypatch):
    text = _memory(monkeypatch, {
        'ref': {'kind': 'knowledge_item', 'id': 'k1'}, 'freshness': 'stale',
        'reason': 'latest completed inspection of svc at r1; stale: read at r1, the '
                  'repository is at r2'})
    line = [ln for ln in text.split('\n') if ln.startswith('- DECISION')][0]
    assert 'Use the grid.' in line
    assert 'STALE' in line and 'read at r1, the repository is at r2' in line


def test_memory_text_names_the_preferred_item_of_a_conflict(monkeypatch):
    text = _memory(monkeypatch, {
        'ref': {'kind': 'knowledge_item', 'id': 'k1'}, 'freshness': 'current',
        'reason': 'CONFIRMED DECISION', 'conflicts_with': ['k2']})
    line = [ln for ln in text.split('\n') if ln.startswith('- DECISION')][0]
    assert 'conflicts with k2, which is preferred' in line
