import os
import shutil
from types import SimpleNamespace

import pytest
from harness import DEL, ESC, Sandbox, run_flow

from archeus.core.application import conversation
from archeus.core.world import drift, inspection
from archeus.harnesses import sources
from claude_sessions import memory, proc, review, skills, skillscan, ui, workspace


def _account(tmp_path, where):
    skill = tmp_path / 'home' / 'skills' / where
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text('---\nname: x\n---\n', encoding='utf-8')
    (tmp_path / 'work').mkdir()
    return str(tmp_path / 'home'), str(tmp_path / 'work')


@pytest.mark.parametrize('opt_ins, off', [([('account', 'source', 'user')], False), ([], True)])
def test_a_synced_skill_alone_keeps_skills_on_when_its_source_is(tmp_path, opt_ins, off):
    home, work = _account(tmp_path, 'synced/abc/x')
    inv = sources.take(home, work, opt_ins, managed=str(tmp_path / 'none.json'))
    assert [i['name'] for i in inv['items'] if i.get('via') == 'synced'] == ['x']
    assert inv['flags']['disable_slash_commands'] is off


@pytest.mark.parametrize('answer', [{'issues': [{'summary': 'x'}]}, {}, 'fine', {'findings': None}])
def test_an_answer_without_findings_is_a_failed_review_not_a_clean_one(monkeypatch, answer):
    monkeypatch.setattr(review, 'get_diff', lambda *a, **k: 'diff')
    monkeypatch.setattr(review, 'gather_guidance', lambda *a: '')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: answer)
    out = review.run_review('p')
    assert out.get('failed') is True and out['findings'] == []


def test_a_silent_review_leaves_its_callers_silence_on(monkeypatch):
    monkeypatch.setattr(review, 'get_diff', lambda *a, **k: 'diff')
    monkeypatch.setattr(review, 'gather_guidance', lambda *a: '')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {'findings': []})
    monkeypatch.setattr(memory._tls, 'silent', True, raising=False)
    review.run_review('p', silent=True)
    assert memory._tls.silent is True


@pytest.mark.parametrize('check, word', [
    ({'state': 'stale'}, 'Yes'), ({'state': 'fresh'}, 'No'),
    ({'state': 'stale', 'applicable': False}, 'n/a')])
def test_repo_changed_says_no_only_when_that_is_known(monkeypatch, check, word):
    live = {'repo': {'head_short': '', 'branch': ''}, 'sessions': {'analyzed_count': 0},
            'mcp_live': []}
    monkeypatch.setattr(workspace, 'compute_status', lambda *a: (
        {}, live, [dict(check, name='repo', detail='')], 100, True))
    line = next(x for x in workspace._status_lines('p', 'f')[0] if 'Repo changed' in x)
    assert word in line.replace('Repo changed', '')


def test_a_path_list_that_could_not_be_saved_is_said(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    (tmp_path / 'extra-paths.txt').write_text('C:/tools\n', encoding='utf-8')
    said = []
    monkeypatch.setattr(ui._c, 'write_atomic', lambda *a, **k: False)
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: said.append(msg))
    run_flow(monkeypatch, DEL + ESC, ui.paths_menu, str(tmp_path), 'proj')
    assert any('could not be saved' in m for m in said)


def test_a_manifest_that_cannot_be_read_leaves_the_pin_unchecked(monkeypatch, tmp_path):
    (tmp_path / 'package.json').write_text('{"dependencies": ', encoding='utf-8')
    monkeypatch.setattr(inspection.connections, 'build_hierarchy', lambda *a, **k: {
        'nodes': [], 'dep_edges': [], 'meta': {}})
    _obs, payload = inspection.inspect(str(tmp_path))
    assert payload['dependencies'] == []
    pin = {'id': 'c', 'statement': 's', 'constraint': {
        'kind': 'framework_pinned', 'spec': {'package': 'react', 'version': None}}}
    (got,) = drift.evaluate(payload, [pin])
    assert (got['status'], got['reason']) == ('unchecked', 'a manifest could not be read')
    (tmp_path / 'package.json').write_text('{}', encoding='utf-8')
    (got,) = drift.evaluate(inspection.inspect(str(tmp_path))[1], [pin])
    assert got['status'] == 'violated'


def test_the_file_just_edited_comes_first_whatever_the_case_of_its_path(monkeypatch, tmp_path):
    monkeypatch.setattr(os.path, 'normcase', str.lower)
    a, b = str(tmp_path / 'A.py'), str(tmp_path / 'b.py')
    todo = [('r', 'a', [a]), ('r', 'b', [b])]
    got = memory._prioritise(todo, {}, edited=[b.upper()], root=str(tmp_path))
    assert [u[1] for u in got] == ['b', 'a']


def test_a_date_is_read_in_plain_digits_only():
    assert conversation._DATE.search('it was 2026-09-20')
    assert not conversation._DATE.search('it was ２０２６-０９-２０')


@pytest.mark.skipif(os.name == 'nt', reason='a file name cannot hold a backslash on Windows')
def test_a_skill_file_with_a_backslash_in_its_name_is_put_to_the_scan(monkeypatch, tmp_path):
    src = tmp_path / 'src' / 'skills' / 'x'
    src.mkdir(parents=True)
    (src / 'SKILL.md').write_text('# x', encoding='utf-8')
    (src / 'a\\b.sh').write_text('echo', encoding='utf-8')
    (tmp_path / 'proj').mkdir()

    def clone(args, **kw):
        shutil.rmtree(args[-1], ignore_errors=True)
        shutil.copytree(tmp_path / 'src', args[-1])
        return SimpleNamespace(returncode=0, stderr='')

    seen = []
    monkeypatch.setattr(proc, 'run', clone)
    monkeypatch.setattr(skillscan, 'review_gate', lambda tmp, plan, **k: seen.extend(
        os.path.isfile(os.path.join(tmp, rel)) for rel, _dest, _kind in plan) or False)
    skills.install_from_git('https://example/x', str(tmp_path / 'proj'))
    assert len(seen) >= 2 and all(seen)
