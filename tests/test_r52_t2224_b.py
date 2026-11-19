import os
import sys
import json

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import agents, config, conventions, gui, memory, diffview, store


RULE = 'always run the tests through the shared lock script'
ENC = 'C--fake-proj'


def _lesson(summary, status='approved'):
    return {'type': 'lesson', 'kind': 'preference', 'status': status,
            'summary': summary, 'confidence': 0.9}


def _write_graph(folder, entities):
    d = os.path.join(folder, '.archeus', 'memory')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'graph.json'), 'w', encoding='utf-8') as f:
        json.dump({'schema_version': memory.SCHEMA_VERSION, 'entities': entities}, f)


def _read_graph(folder):
    with open(os.path.join(folder, '.archeus', 'memory', 'graph.json'), encoding='utf-8') as f:
        return json.load(f)


@pytest.mark.xfail(strict=True, reason='pin_convention reads the stale encoded mirror and saves it over the live working graph')
def test_pin_convention_does_not_revert_the_live_working_graph(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    mirror = cfg / 'projects' / ENC
    work = tmp_path / 'work' / 'proj'
    work.mkdir(parents=True)
    _write_graph(str(mirror), [_lesson(RULE)])
    _write_graph(str(work), [_lesson(RULE), {'type': 'fact', 'name': 'live fact', 'summary': 'new'}])
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('acct', str(cfg))])
    monkeypatch.setattr(gui, 'list_projects', lambda: [{'encoded': ENC, 'path': str(work)}])
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    assert conventions.pin_convention(RULE) >= 1
    live = _read_graph(str(work))
    assert any(e.get('name') == 'live fact' for e in live['entities'])


@pytest.mark.xfail(strict=True, reason='charge passes a string cost to math.isfinite and raises TypeError')
def test_charge_ignores_a_non_numeric_cost(monkeypatch):
    monkeypatch.setattr(memory, 'last_call_cost', '0.0021')
    mem = {}
    assert memory.charge(mem) == 0
    assert mem.get('cost_usd_total', 0) == 0


@pytest.mark.xfail(strict=True, reason='write_agent_raw sends a project-scoped agent with no path to the user agents dir')
def test_project_scope_without_a_path_does_not_write_the_user_dir(tmp_path, monkeypatch):
    user = tmp_path / 'home' / 'agents'
    monkeypatch.setattr(agents, 'user_agents_dir', lambda *a, **k: str(user))
    r = agents.write_agent_raw('Review the diff for security issues.', 'Reviewer',
                               scope='project', project_path=None)
    assert r['ok'] is False
    assert not user.exists()
