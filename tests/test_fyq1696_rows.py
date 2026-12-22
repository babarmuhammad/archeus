"""Four defects that lost data or gave a wrong result (fyq1696)."""

import json
import subprocess

import pytest

from archeus.core.world import drift
from claude_sessions import config, gui, memory, review, ui


@pytest.fixture(autouse=True)
def _homes(tmp_path, monkeypatch):
    for var in ('ARCHEUS_HOME', 'CLAUDE_CONFIG_DIR'):
        d = tmp_path / var.lower()
        d.mkdir()
        monkeypatch.setenv(var, str(d))
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))


# ── 1. a big diff is reviewed in cut form ──

def test_a_diff_over_the_limit_is_reviewed_and_said_to_be_cut(tmp_path, monkeypatch):
    repo = tmp_path / 'repo'
    repo.mkdir()

    def git(*args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                       cwd=repo, check=True, capture_output=True)

    git('init', '-q')
    (repo / 'big.txt').write_text('old\n', encoding='utf-8')
    git('add', 'big.txt')
    git('commit', '-q', '-m', 'init')
    (repo / 'big.txt').write_text('a changed line\n' * 8000, encoding='utf-8')
    prompts = []
    monkeypatch.setattr(memory, '_claude_json',
                        lambda prompt, *a, **k: prompts.append(prompt) or {'findings': []})

    result = review.run_review(str(repo))

    assert not result.get('failed')
    note = 'only the first %d bytes' % review.MAX_DIFF_CHARS
    assert '+a changed line' in prompts[0] and note in prompts[0]
    assert any(note in line for line in review.render_lines(result))


# ── 2. saving one provider keeps the entries archeus cannot use ──

ODD = [{'name': 'no id yet', 'base_url': 'http://kept'}, 'a note', None]


def _stored():
    with open(config.settings_file, encoding='utf-8') as f:
        return json.load(f)['providers']


def _seed():
    a = config.new_profile(id='a', name='A', port=4100)
    b = dict(config.new_profile(id='b', name='B', port=4102), from_a_newer_version=1)
    with open(config.settings_file, 'w', encoding='utf-8') as f:
        json.dump({'providers': [ODD[0], a, ODD[1], b, ODD[2]],
                   'provider_profiles_migrated': True}, f)


def _others_untouched(stored):
    assert [p for p in stored if not (isinstance(p, dict) and p.get('id'))] == ODD
    assert [p['from_a_newer_version'] for p in stored
            if isinstance(p, dict) and p.get('id') == 'b'] == [1]


def test_tui_save_keeps_what_it_does_not_understand():
    _seed()
    s = config.load_settings()
    prof = config.provider_profile('b', s)
    prof['name'] = 'B2'
    ui._save_profile(s, prof)
    _others_untouched(_stored())
    assert _stored()[3]['name'] == 'B2'


@pytest.mark.parametrize('body', [{'id': 'a', 'name': 'A2'}, {'name': 'C'}], ids=['edit', 'new'])
def test_gui_save_keeps_what_it_does_not_understand(body):
    _seed()
    pid = gui._api_provider_save({}, dict(body, kind='generic', base_url='http://x'))['id']
    _others_untouched(_stored())
    assert [p['name'] for p in _stored()
            if isinstance(p, dict) and p.get('id') == pid] == [body['name']]


def test_gui_delete_removes_only_the_named_profile():
    _seed()
    gui._api_provider_delete({}, {'id': 'a'})
    _others_untouched(_stored())
    assert [p['id'] for p in _stored() if isinstance(p, dict) and p.get('id')] == ['b']


def test_gui_delete_without_an_id_removes_nothing():
    _seed()
    before = _stored()
    gui._api_provider_delete({}, {})
    assert _stored() == before


# ── 4. a version range is not a pin ──

def _finding(spec, version):
    payload = {'files': [], 'edges': [], 'truncated': False,
               'dependencies': [{'name': 'lib', 'spec': spec, 'manifest': 'm'}]}
    c = {'id': 'c', 'version': 1, 'statement': 's',
         'constraint': {'kind': 'framework_pinned',
                        'spec': {'package': 'lib', 'version': version}}}
    (f,) = drift.evaluate(payload, [c])
    return f


@pytest.mark.parametrize('spec', ['<2', '<=2', '>2', '>=2', '!=2', '>=1,<3', '1.0.0 - 2.0.0',
                                  '1.x || 2.x', '^1 || ^2'])
def test_a_range_is_neither_a_pin_nor_a_wrong_version(spec):
    f = _finding(spec, '2')
    assert f['status'] == 'unchecked' and repr(spec) in f['reason']


@pytest.mark.parametrize('spec,status', [
    ('==2.1', 'satisfied'), ('===2.1', 'satisfied'), ('==2.*', 'satisfied'),
    ('>=1,==2.1', 'satisfied'), ('==1.0', 'violated'),
    # exact forms of the other ecosystems carry no range operator
    ('2.1.0', 'satisfied'), ('=2.1.0', 'satisfied'), ('v2.1.0', 'satisfied'),
    ('1.0.0', 'violated'), ('', 'violated'),
    # these stay on their major version, which is what most npm projects declare
    ('^2.0.0', 'satisfied'), ('~2.0', 'satisfied'), ('~=2.0', 'satisfied'),
    ('^1.8.2', 'violated'), ('~1.8', 'violated'), ('^20.1', 'violated'),
])
def test_an_exact_version_is_still_judged(spec, status):
    assert _finding(spec, '2')['status'] == status
