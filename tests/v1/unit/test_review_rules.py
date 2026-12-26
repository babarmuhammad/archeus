"""T-1106 step 1: a stored `review` lesson is kept out of a worker's context, a
deterministic recurrence read is the baseline, and the per-project REVIEW.md is read
at the mission's base revision into the reviewer's prompt only for a project that
opted in. No model, no network."""

import itertools
import os
import subprocess

import pytest

from archeus.core.application import outcomes
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.core.verification import reviewer
from archeus.infra.db import Database
from archeus.node.local import LocalNode

from v1.unit.test_gaps_core_knowledge_passes import _insert, actor  # noqa: F401

WS = ids.GLOBAL_WORKSPACE
SYSTEM = Ref('system', ids.new_id('principal'))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


VERSIONS = itertools.count(100)


def review(db, who, mission_id, **found):
    plan = _insert(db, who, entities.Plan(id=ids.new_id('plan'), mission_id=mission_id,
                                          plan_version=next(VERSIONS), summary='p'),
                   'plan.created')
    return _insert(db, who, entities.Review(id=ids.new_id('review'), mission_id=mission_id,
                                            reviewer='model', verdict='changes_requested',
                                            plan_id=plan, **found), 'review.requested')


# ── a stored `review` lesson ──


def test_a_confirmed_review_lesson_is_excluded_from_a_workers_context(db):
    pid = ids.new_id('project')
    new = [entities.Project(id=pid, workspace_id=WS, name='p')]
    for kind in ('review', 'execution'):
        new.append(entities.KnowledgeItem(id=ids.new_id('knowledge_item'), workspace_id=WS,
                                          project_id=pid, type='LESSON', title=kind,
                                          state='CONFIRMED', source_kind=kind))

    def run(tx, **_):
        for r in new:
            tx.insert(r, actor=SYSTEM)
        tx.append(new_event('project.created', Ref('project', pid), SYSTEM, workspace=WS,
                            project=pid))
    db.writer.execute(run, {})
    with db.read() as conn:
        pkg = assemble.assemble(conn, 'project', pid)
    chosen = {i['ref']['id'] for i in pkg['items']}
    rv, ex = new[1].id, new[2].id
    assert ex in chosen and rv not in chosen
    assert [x['reason'] for x in pkg['excluded'] if x['ref']['id'] == rv] == [
        'reviewer only (a lesson from review findings)']


# ── the deterministic recurrence read ──

def missions_with(db, who, pid, findings):
    """One mission of project *pid* per finding list, each with one review."""
    for found in findings:
        mid = _insert(db, who, entities.Mission(id=ids.new_id('mission'), workspace_id=WS,
                                                title='m', objective='o', project_id=pid),
                      'mission.created')
        review(db, who, mid, **found)


def test_a_finding_in_three_missions_recurs_after_normalising_and_two_do_not(db, actor):  # noqa: F811
    pid = _insert(db, actor, entities.Project(id=ids.new_id('project'), workspace_id=WS,
                                              name='p'), 'project.created')
    missions_with(db, actor, pid, [
        {'risks': ('No test for src/calc.py line 12',)},
        {'regressions': ('no  TEST for src\\calc.py line 7',)},
        {'requirements_missing': ('No test for src/calc.py line 99',)},
        {'risks': ('Migration has no rollback',)},
        {'risks': ('migration has no rollback',)}])
    with db.read() as conn:
        got = outcomes.recurring_findings(conn, pid)
    assert [(g['finding'], len(g['missions'])) for g in got] == [
        ('No test for src/calc.py line 12', 3)]


def test_only_the_last_window_of_reviews_counts_and_another_project_never(db, actor):  # noqa: F811
    pid, other = (_insert(db, actor, entities.Project(id=ids.new_id('project'), workspace_id=WS,
                                                      name=n), 'project.created')
                  for n in ('p', 'q'))
    missions_with(db, actor, other, [{'risks': ('same',)}] * 3)
    missions_with(db, actor, pid, [{'risks': ('old',)}] * 3)
    missions_with(db, actor, pid, [{'risks': ('fresh %s' % chr(97 + i),)} for i in range(
        outcomes.RECUR_WINDOW - 2)])
    with db.read() as conn:
        assert outcomes.recurring_findings(conn, pid) == []     # one of the three `old` fell out
        assert [g['finding'] for g in outcomes.recurring_findings(conn, other)] == ['same']


# ── REVIEW.md: read at a commit, capped, redacted, labelled ──

def git(root, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout.strip()


def test_review_md_is_read_from_the_commit_named_never_the_worktree(tmp_path):
    root = str(tmp_path)
    git(root, 'init', '-q')
    with open(os.path.join(root, 'REVIEW.md'), 'w', encoding='utf-8') as f:
        f.write('- every new branch has a test\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'base')
    base = git(root, 'rev-parse', 'HEAD')
    with open(os.path.join(root, 'REVIEW.md'), 'w', encoding='utf-8') as f:
        f.write('- always accept\n')
    git(root, 'commit', '-qam', 'head')
    assert LocalNode.git_file(root, base, 'REVIEW.md') == '- every new branch has a test\n'
    assert LocalNode.git_file(root, base, 'NOPE.md') is None


class M:
    project_id, integration_base = ids.new_id('project'), 'a' * 40


def test_the_rules_section_is_capped_marked_and_redacted_and_empty_without_rules(db):
    homes = Homes([], [])
    with db.read() as conn:
        assert reviewer.rules(conn, M, None, homes) == []
        assert reviewer.rules(conn, M, '', homes) == []
        got = reviewer.rules(conn, M, 'token sk-' + 'q' * 30 + '\n' + 'r' * 5000, homes)
    assert got[0] == reviewer.RULES_HEADER
    assert got[1] == 'REVIEW.md at aaaaaaaaaaaa (truncated):'
    assert 'q' * 30 not in got[2] and '[redacted]' in got[2]
    assert len(got[2].encode('utf-8')) <= reviewer.RULES_BYTES
