"""T-1587: the provenance merge (`_served`, executions.py 446-461) and the secondary
helpers of the same slice: `_usage`, `_end_payload` and `imports` (464-501). The
execution is a SimpleNamespace; no database, network or subprocess.
"""

import itertools
from types import SimpleNamespace

from archeus.core.application import executions as X
from archeus.core.domain import entities


def _e(level=None, model=None):
    return SimpleNamespace(served_level=level, served_model=model)


def test_served_ignores_unusable_report():
    e = _e()
    assert X._served(e, None) == {}
    assert X._served(e, {'level': 'SERVED'}) == {}
    assert X._served(e, {'model': 'm-1'}) == {}
    assert X._served(e, {'level': 'PROBABLY', 'model': 'm-1'}) == {}
    assert X._served(e, {'level': 'SERVED', 'model': None}) == {}


def test_served_model_cut_to_200():
    long_model = 'x' * 200
    e = _e('ROUTED', long_model)
    assert X._served(e, {'level': 'ROUTED', 'model': long_model + 'tail'}) == {}
    got = X._served(e, {'level': 'SERVED', 'model': long_model + 'tail'})
    assert got == {'served_level': 'SERVED', 'served_model': long_model,
                   'model_revision': long_model}


def test_served_revision_only_for_served_and_billed():
    assert X._served(_e(), {'level': 'BILLED', 'model': 'm'}) == {
        'served_level': 'BILLED', 'served_model': 'm', 'model_revision': 'm'}
    assert X._served(_e(), {'level': 'SERVED', 'model': 'm'})['model_revision'] == 'm'
    assert X._served(_e(), {'level': 'ROUTED', 'model': 'm'}) == {
        'served_level': 'ROUTED', 'served_model': 'm'}
    assert X._served(_e(), {'level': 'REQUESTED', 'model': 'm'}) == {
        'served_level': 'REQUESTED', 'served_model': 'm'}
    for level in entities.PROVENANCE_LEVELS:
        got = X._served(_e(), {'level': level, 'model': 'm'})
        assert got['served_level'] == level
        assert ('model_revision' in got) == (level in ('SERVED', 'BILLED'))


def test_usage_vocabulary_and_drops():
    provider = {'input_tokens': 10, 'output_tokens': 2, 'cache_read_input_tokens': 3,
                'cache_creation_input_tokens': 4, 'total_cost_usd': 0.25}
    assert X._usage(provider) == {'tokens_in': 10, 'tokens_out': 2, 'cache_read': 3,
                                  'cache_write': 4, 'cost_usd': 0.25}
    assert X._usage(None) == {}
    assert X._usage({'input_tokens': True, 'output_tokens': -1, 'unknown': 5}) == {}
    assert X._usage({'total_cost_usd': float('nan')}) == {}
    assert X._usage({'total_cost_usd': float('inf')}) == {}
    assert X._usage({'total_cost_usd': -0.5}) == {}
    assert X._usage({'total_cost_usd': 0}) == {'cost_usd': 0}
    assert X._usage({'cost_usd': 1.5}) == {'cost_usd': 1.5}
    # a float token count is dropped (executions.py:478: only int passes the token branch)
    assert X._usage({'input_tokens': 3.0}) == {}


def test_end_payload_import_counts_only_when_present():
    e = SimpleNamespace(exit_reason='killed', exit_code=None, task_id='tsk', attempt=1,
                        stop_reason='user', charged=False, stream_offset=5,
                        import_revision=None)
    base = X._end_payload(e)
    assert 'import_counts' not in base
    assert X._end_payload(e, {'import_counts': {}}) == base
    assert X._end_payload(e, {'other': 1}) == base
    facts = {'import_counts': {'deleted': 2}}
    got = X._end_payload(e, facts)
    assert got == {**base, 'import_counts': {'deleted': 2}}
    assert got['import_counts'] is not facts['import_counts']


def test_imports_route_table():
    states = ('RUNNING', 'STARTING', 'PAUSED', 'HANDING_OFF')
    expected = {('RUNNING', True), ('RUNNING', False), ('STARTING', True)}
    for state, output in itertools.product(states, (True, False)):
        got = X.imports(state, 0, False, False, output)
        assert got == ((state, output) in expected), (state, output)
    assert X.imports('RUNNING', 1, False, False, True) is False
    assert X.imports('RUNNING', 0, True, False, True) is False
    assert X.imports('RUNNING', 0, False, True, True) is False
