"""fyq849 (review T-9338 #9): the reason a stage was blocked survives the teardown, and the
exception type is part of it. OWNER pin: teardown writers overwrite stop_reason (last
writer wins), and the summary schema is fixed (SUMMARY_FIELDS), so the owner must rule
where the exception type goes before the code changes."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.pv20_mxc import controller  # noqa: E402


class _Backend:
    def arm_watchdog(self, root, limits):
        raise RuntimeError('backend shape broke')

    def cancel_owned(self):
        pass

    def begin_cleanup(self):
        pass

    def poll_cleanup(self):
        return None


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9338 #9): cleanup-unverified overwrites the '
                   'controller-or-backend-refusal stop_reason and the exception type is never recorded')
def test_a_blocked_stage_keeps_the_exception_that_blocked_it(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    (root / 'evidence').mkdir(parents=True)
    (root / 'spawn-config').mkdir()
    monkeypatch.setattr(controller, 'authorize', lambda *a, **k: {'authorization_id': 'a'})
    monkeypatch.setattr(controller, 'verify_manifest', lambda m: None)
    monkeypatch.setattr(controller, 'create_root', lambda parent, uuid_: root)
    monkeypatch.setattr(controller, 'policy', lambda root, **kw: {'ui': False})
    manifest = {'stage': 'N1', 'cases': list(controller.STAGES['N1'].cases), 'sdk_version': '1.0.1',
                'schema_version_mxc': '1.0.0', 'fixture_uuid': 'x', 'fixture_parent': 'p',
                'policy': {}}
    ticks = [0.0]

    def clock():
        ticks[0] += 1.0
        return ticks[0]
    summary = controller.run_stage(manifest, token_file='unused', native=True,
                                   backend=_Backend(), clock=clock, pause=lambda s: None)
    assert summary['status'] == 'BLOCKED'
    assert 'RuntimeError' in summary['stop_reason']
