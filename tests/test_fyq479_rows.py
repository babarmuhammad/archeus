from types import SimpleNamespace

from archeus.core.application.conversation import _why


class _Tx:
    def __init__(self, rows):
        self.rows = rows

    def get(self, cls, entity_id):
        return self.rows.get(entity_id)


def test_why_on_a_decision_with_no_explanation_says_so_not_blank():
    decision = SimpleNamespace(id='route_decision_1', explanation='')
    tx = _Tx({'route_decision_1': SimpleNamespace(entity=decision)})
    text, rd = _why(tx, {'kind': 'route_decision', 'id': 'route_decision_1'})
    assert text.strip(), 'why must not answer with an empty string'
    assert rd == 'route_decision_1'
