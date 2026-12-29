"""T-3488: the one line of `_launch` that swallows every adapter/node failure stores the
raw exception text (`service.py:237`: `got, err = None, '%s: %s' % (type(e).__name__, e)`)
into the session row (`S.launched`, :238-239) and into the caller's dict (:242) with
neither `redact` nor a home scrub, while every comparable stored error in Core passes the
scrubbers on the way in.

A launch failure routinely quotes what the launcher touched — argv, an env file name, the
session `cwd`, the account `home` — and the text is what the UI shows and the row keeps.
These tests pin that the two house scrubbers (`archeus/core/redact.py::redact`,
`archeus/core/homes.py::scrub_shape`, the registry-free shape scrub whose docstring is
exactly this case) run on that one string, and pin what they must NOT do: a benign
message survives byte-identical, and the happy path records and returns exactly what the
rig pins today.

Everything is the rig of tests/v1/unit/test_gaps_core_sessions_service.py (its `Rig`, its
recording fake node whose `raises` makes the node blow up): in-memory rows, a recording
writer, no database, no process, no network. The exception is raised by the fake node,
never by a real spawn.
"""

import pytest

from archeus.core.application import sessions as S
from archeus.core.sessions import service as SV

from v1.unit import test_gaps_core_sessions_service as g

#: A secret of the shape the redact suite pins (`test_pins_core_redact.py`: `sk-` + an
#: eight-character-or-longer body is masked whole).
SECRET = 'sk-liveA1b2C3d4E5f6'


@pytest.fixture
def rig(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    r = g.Rig(work)
    monkeypatch.setattr(SV, 'rows', r.rows)          # the service's only reader
    return r


def test_a_launch_failure_stores_the_secret_masked(rig):
    """service.py:237-239 — the exception text written into `S.launched` is redacted:
    the operator still learns WHAT failed, the row never keeps a credential the sessions
    views read back."""
    s = rig.session(launch_seq=2)
    rig.term.raises = RuntimeError('open failed cwd=/sessions/vega/proj token=%s' % SECRET)
    out = rig.service._launch(s.id)
    recorded = rig.data(S.launched)['error']
    assert recorded.startswith('RuntimeError: open failed')
    assert SECRET not in recorded                                   # RED today: stored whole
    assert SECRET not in (out['error'] or '')                        # RED today: handed back


def test_a_launch_failure_hides_a_home_shape(rig):
    """service.py:237-242 — and it is home-scrubbed too, in BOTH places it goes out: a
    message quoting an account home whose registry is not in reach reaches neither the
    recorded `S.launched` kwargs nor the caller's `error` (the rig's `S.launched` answer
    carries no `launch_error`, so the returned text is this arm's own)."""
    s = rig.session(launch_seq=3)
    rig.term.raises = OSError('cannot write /home/registryless/vega/.harness/log')
    out = rig.service._launch(s.id)
    recorded = rig.data(S.launched)['error']
    assert '/home/registryless/vega' not in recorded                # RED today: raw
    assert '/home/registryless/vega' not in (out['error'] or '')    # RED today: raw
    assert recorded.startswith('OSError: cannot write')


def test_a_plain_failure_message_survives_whole(rig):
    """Control (green both sides): the scrubbers are scrubbers, not a rewrite. A
    benign message — no secret shape, and `/srv` is no home shape — is stored and
    returned exactly as it is today, type-name prefix first."""
    s = rig.session(launch_seq=1)
    rig.term.raises = ValueError('cwd /srv/project/work is outside the project')
    out = rig.service._launch(s.id)
    want = 'ValueError: cwd /srv/project/work is outside the project'
    assert rig.data(S.launched)['error'] == want
    assert out['error'] == want
    assert out == {'launched': False, 'error': want, 'launch_seq': 1}


def test_a_launch_that_works_records_its_ref_and_no_error(rig):
    """Control (green both sides): nothing about the happy path changes — the launch
    records `S.launched` with the provider ref and `error=None` and answers the caller
    with `launched: True`, exactly as the pinned rig records it today."""
    s = rig.session(launch_seq=3, provider_session_ref='ref-1', last_request=None)
    out = rig.service._launch(s.id)
    assert out == {'launched': True, 'error': None, 'launch_seq': 3}
    recorded = rig.data(S.launched)
    assert recorded['error'] is None and recorded['provider_session_ref'] not in (None, '')
    assert recorded['session_id'] == s.id and recorded['launch_seq'] == 3
    assert len(rig.term.opened) == 1 and len(rig.fa.launched) == 1
