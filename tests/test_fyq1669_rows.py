"""fyq1669 (owner answers Q406, Q408, Q411, Q412): four rows of the Qwen triage T-9687 group.
Each test fails on the base commit.

- Q412: a stored text over its read cap loads cut, and an update that leaves it alone wrote the
  cut value back. The stored text must stay whole.
- Q411: a public account secret file of the wrong length refuses with a message naming the file
  and the length, and the file is left as it is.
- Q406: ABS_PATH accepts a long POSIX path (platform-neutral limit 4096).
- Q408: the peer text hold expires on the monotonic clock, so a wall-clock step cannot release it.
"""

import json
import os
import types

import pytest

from archeus.api import schemas
from archeus.core.application import peer_hold
from archeus.core.domain import entities, ids
from archeus.infra import discovery, paths
from archeus.infra.db import rows


def _stored_mission(objective):
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                         title='M', objective='o', state='CREATED')
    body = m.to_dict()
    body['objective'] = objective
    record = {k: None for k in rows.META}
    record.update(id=m.id, body=json.dumps(body))
    return record


# T-9731 F1 / Q412: an update that does not touch the cut text wrote the cut value back.
def test_an_update_that_leaves_a_cut_stored_text_alone_keeps_the_whole_text():
    whole = 'x' * (entities.Mission._MAX_LEN['objective'] + 5)
    row = rows.decode(entities.Mission, _stored_mission(whole))
    assert len(row.entity.objective) == entities.Mission._MAX_LEN['objective']
    changed = entities.rebuilt(row.entity, title='T2')
    _, body = rows.encode(changed, [])
    assert json.loads(body)['objective'] == whole


# T-9851 F8 / Q411: a secret file of the wrong length raised a bare 'invalid public account secret'.
def test_a_public_secret_file_of_the_wrong_length_is_refused_with_its_length_and_kept(
        tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    os.makedirs(paths.run_dir(), exist_ok=True)
    path = os.path.join(paths.run_dir(), 'public-account-secret')
    with open(path, 'wb') as f:
        f.write(b'short')
    with pytest.raises(ValueError) as first:
        discovery.public_account_secret()
    msg = str(first.value)
    assert 'public-account-secret' in msg and '5 bytes' in msg
    assert 'short' not in msg
    with pytest.raises(ValueError):
        discovery.public_account_secret()
    with open(path, 'rb') as f:
        assert f.read() == b'short'


# T-9880 #1 / Q406: ABS_PATH capped every path at 260 characters on every platform.
def test_an_absolute_path_of_300_characters_is_accepted():
    schemas.validate('/' + 'a' * 299, schemas.ABS_PATH)


def test_an_absolute_path_over_4096_characters_is_still_refused():
    with pytest.raises(schemas.shapes.Invalid):
        schemas.validate('/' + 'a' * 4096, schemas.ABS_PATH)


# T-9883 #2 / Q408: the hold expiry read the wall clock, so a clock step released or held it.
def test_a_wall_clock_step_does_not_release_a_held_text(monkeypatch):
    peer_hold.reset()
    wall, mono = [1_000_000_000.0], [100.0]
    fake = types.SimpleNamespace(time=lambda: wall[0], monotonic=lambda: mono[0])
    monkeypatch.setattr(peer_hold, 'time', fake)
    peer_hold.hold('ex-clock', 'stop after this file')
    wall[0] += 10 * 24 * 3600
    mono[0] += 1
    assert peer_hold.take('ex-clock') == 'stop after this file'
