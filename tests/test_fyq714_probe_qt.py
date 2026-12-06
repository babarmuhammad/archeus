import importlib.util
import pathlib

import pytest

_path = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'probe_qt.py'
_spec = importlib.util.spec_from_file_location('probe_qt', _path)
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)


def _report(**over):
    r = dict(world=None, scene='s', tier='t', renderer='NVIDIA', bufW=1, bufH=1, ratio=1.0,
             tri=1, calls=1, gpu=1.0, vsync=16.7, frames=0, energy=0.0, p50=0.0, p95=0.0,
             worst=0.0, asked=16.7, rafP50=0.0, rafP95=0.0, rafN=0, resizes=0, builds=0,
             sizes=[], blurs=0, hidden=0, ev=[], evN=0, degraded=False, budget=1e6, cssW=1,
             cssH=1, slow='x', strain=0, moVis=True, moOn=True, moRaf=True, moJobs=0,
             docHidden=False, docFocus=True, cls='', ticks=0, longN=0, longMs=0, long=[])
    r.update(over)
    return r


@pytest.mark.parametrize('empty', [dict(frames=0, rafN=0), dict(frames=0, rafN=300)])
def test_a_run_with_no_rendered_frames_is_not_a_budget_verdict(capsys, empty):
    assert probe._render(_report(**empty), 6) is False
    assert 'within budget' not in capsys.readouterr().out


def test_a_measured_run_is_reported_as_measured(capsys):
    assert probe._render(_report(frames=300, rafN=300, rafP50=16.7, p50=16.7, p95=16.7), 6) is True
