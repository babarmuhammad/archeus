import pytest

from claude_sessions import flowgraph


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: flowgraph.SUPPORTS declares codex/pi tool and result lanes that its own comment '
    'says no real file has produced; session_meta has no unverified split yet. Owner ruling needed.'))
def test_session_meta_marks_codex_lanes_no_real_file_has_produced_as_unverified(tmp_path):
    p = tmp_path / 'rollout.jsonl'
    p.write_text('', encoding='utf-8')
    meta = flowgraph.session_meta(str(p), [], harness='codex', sid='x', project='y')
    assert {'tool', 'result'} <= set(meta.get('unverified', []))
