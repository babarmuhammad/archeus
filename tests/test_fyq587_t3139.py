"""fyq587 T-3139: a failing Evidence.finish() in run_stage's tail is reported in the
summary, not raised out of run_stage (run_batch would lose the stage's result)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.pv20_mxc import controller  # noqa: E402


class _Backend:
    def arm_watchdog(self, root, limits):
        return False

    def cancel_owned(self):
        pass

    def begin_cleanup(self):
        pass

    def poll_cleanup(self):
        return None


def test_a_summary_that_cannot_be_published_is_reported_not_raised(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    (root / 'evidence').mkdir(parents=True)
    (root / 'spawn-config').mkdir()
    monkeypatch.setattr(controller, 'authorize', lambda *a, **k: {'authorization_id': 'a'})
    monkeypatch.setattr(controller, 'verify_manifest', lambda m: None)
    monkeypatch.setattr(controller, 'create_root', lambda parent, uuid_: root)
    monkeypatch.setattr(controller, 'policy', lambda root, **kw: {'ui': False})

    def finish(self):
        raise OSError('summary disk full')
    monkeypatch.setattr(controller.Evidence, 'finish', finish)
    manifest = {'stage': 'N1', 'cases': list(controller.STAGES['N1'].cases), 'sdk_version': '1.0.1',
                'schema_version_mxc': '1.0.0', 'fixture_uuid': 'x', 'fixture_parent': 'p',
                'policy': {}}
    ticks = [0.0]

    def clock():
        ticks[0] += 1.0
        return ticks[0]
    summary = controller.run_stage(manifest, token_file='unused', native=True,
                                   backend=_Backend(), clock=clock, pause=lambda s: None)
    assert summary['status'] == 'INCONCLUSIVE'
