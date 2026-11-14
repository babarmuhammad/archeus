"""T-1712: branches of `archeus/core/sessions/service.py` that no existing test
pins: an empty store under sweep, the fallback of `_epoch` for a missing or
unparsable start, a cwd that is not text, a hand-off whose source transcript
cannot be found, and an empty provider ref on an open session.

Built on the recording seams of tests/v1/unit/test_gaps_core_sessions_service.py
(Rig, USER); no process, thread, network or real home is touched.
"""

import pytest

from archeus.core.application import sessions as S
from archeus.core.sessions import service as SV

from .test_gaps_core_sessions_service import USER, Rig


@pytest.fixture
def rig(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    r = Rig(work)
    monkeypatch.setattr(SV, 'rows', r.rows)
    return r


def test_a_sweep_over_an_empty_store_asks_nobody_and_moves_nothing(rig):
    assert rig.service.sweep() == {'expired': [], 'moved': []}
    assert rig.fa.asked == [] and rig.fb.asked == []
    assert rig.term.opened == []


@pytest.mark.parametrize('start', [None, '', 'yesterday', '2026-10-30 09:00:00'])
def test_a_missing_or_unparsable_start_is_epoch_zero(start):
    assert SV._epoch(start) == 0.0


@pytest.mark.parametrize('operation', ['register', 'launch'])
@pytest.mark.parametrize('bad', [None, 42, ['/work']])
def test_a_cwd_that_is_not_text_is_refused_and_nothing_is_written(rig, operation, bad):
    with pytest.raises(ValueError, match='not absolute'):
        getattr(rig.service, operation)(USER, harness_id='fake_a', cwd=bad)
    assert rig.names() == [] and rig.term.opened == []


def test_a_handoff_whose_source_transcript_cannot_be_found_hands_over_no_turns(rig):
    s = rig.session()
    rig.fa.located = None
    tgt = rig.target()
    rig.answer(S.handoff, {'duplicate': False, 'id': tgt.id, 'handoff_artifact_sha': None})
    rig.service.handoff(USER, source_session_id=s.id, request_id='h1', harness_id='fake_b')
    assert rig.data(S.handoff)['turns'] is None
    assert 'turns' not in rig.fa.kinds()
    assert rig.fb.launched[-1].session_id == tgt.id


@pytest.mark.xfail(strict=True, reason=(
    'archeus/core/sessions/service.py:151 tests provider_session_ref against None only, '
    'so an empty ref is taken as a known one: the OPEN session is marked LOST by '
    'service.py:154 and the caller gets "is gone" instead of "not known yet". The sweep '
    '(service.py:233) and the adapters (harnesses/sessions.py:156, :222) treat an empty '
    'ref as no ref.'))
def test_an_open_session_with_an_empty_provider_ref_is_refused_not_lost(rig):
    s = rig.session(provider_session_ref='')
    rig.fa.located = None
    with pytest.raises(SV.Refused, match='not known yet'):
        rig.service.resume(USER, session_id=s.id, request_id='r1')
    assert rig.calls(S.vanished) == []
