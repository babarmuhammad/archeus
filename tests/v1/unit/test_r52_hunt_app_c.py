import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities

from v1.unit.test_gaps_core_application_executions import _row, _world


@pytest.mark.xfail(strict=True, reason="a progress report whose usage holds no usable figure "
                   "overwrites the stored cumulative usage with an empty dict")
def test_a_progress_report_with_no_usable_figures_keeps_the_stored_usage():
    db, user, system, k = _world('RUNNING', process_seq=1)
    try:
        db.writer.execute(X.record_progress, {'actor': system, 'execution_id': k['eid'],
                                              'offset': 5, 'usage': {'input_tokens': 7}})
        db.writer.execute(X.record_progress, {'actor': system, 'execution_id': k['eid'],
                                              'offset': 9, 'usage': {'input_tokens': None}})
        assert _row(db, entities.Execution, k['eid']).entity.usage == {'tokens_in': 7}
    finally:
        db.close()
