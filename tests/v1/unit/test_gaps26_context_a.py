"""T-1761: context-assembly probes for archeus/core/context/assemble.py and levels.py,
the branches the earlier gaps files leave open (test_gaps_core_context_assemble.py,
test_gaps21_assemble_a.py, test_gaps16_context_assemble_a.py, test_context_units.py).

Probes, with the source they read:
  1. assemble.py:239-247  a message package lists a project of another workspace (strict xfail)
  2. assemble.py:249-256  a message package lists a mission of another workspace (strict xfail)
  3. assemble.py:257-263  a message package lists an idea of another workspace (strict xfail)
  4. assemble.py:70-77,84  a message keeps only its own workspace's DECISIONs and drops a project FACT (pass)
  5. assemble.py:135-137  a message package drops a meeting of another workspace (pass)
  6. assemble.py:475-489  memory_text stays within the package budget (strict xfail)
  7. assemble.py:391-409  per-level and total used tokens never exceed the limit (pass)
  8. assemble.py:440-460  fresh() goes False once a project a message package lists changes (strict xfail)

Database-backed probes use tmp_path through the v1 conftest; no harness, model, network or home dir.
"""

import pytest

from archeus.core.application import resources
from archeus.core.context import assemble as A
from archeus.core.context import levels as P
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from claude_sessions.lexical import tokens_estimate

AS_OF = '2026-09-25T12:00:00.000Z'
OTHER_WS = ids.new_id('workspace')


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _do(db, write):
    who = Ref('user_device', ids.new_id('principal'))
    db.writer.execute(lambda tx, **_: write(tx, who), {})
    return who


def _event(type_, subject, actor, project=None):
    return new_event(type_, Ref(subject[0], subject[1]), actor, payload={}, at=AS_OF,
                     project=project)


def _head(db):
    with db.read() as conn:
        r = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'events'").fetchone()
    return r['seq'] if r else 0


def _message_fixture(db, extra):
    """A conversation with one message, plus whatever *extra* writes (tx, who) adds."""
    conv, msg = ids.new_id('conversation'), ids.new_id('message')

    def write(tx, who):
        tx.insert(entities.Conversation(id=conv, kind='primary'), actor=who)
        tx.insert(entities.Message(id=msg, conversation_id=conv, author='user', text='hello'),
                  actor=who)
        extra(tx, who)
        tx.append(_event('message.created', ('message', msg), who))
    _do(db, write)
    return msg


def _refs(gathered):
    return {(c['ref']['kind'], c['ref']['id']) for c in gathered['candidates']}


def _gather_message(db, msg):
    with db.read() as conn:
        return A.gather(conn, 'message', msg)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="assemble.py:239 `rows.where(conn, entities.Project)` "
                   "has no workspace filter: a message lists another workspace's project at L1")
def test_probe1_a_message_package_lists_no_project_of_another_workspace(db):
    """assemble.py:239-247: `rows.where(conn, entities.Project)` has no workspace filter, so an
    ACTIVE project of another workspace becomes an L1 candidate of a GLOBAL-scoped message.
    The docs (context-and-knowledge.md:78) say L1 is "the workspace's projects"."""
    other = ids.new_id('project')

    def extra(tx, who):
        tx.insert(entities.Project(id=other, workspace_id=OTHER_WS, name='Other project'),
                  actor=who)
    msg = _message_fixture(db, extra)
    g = _gather_message(db, msg)
    assert ('project', other) not in _refs(g)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="assemble.py:249 open missions are read with no "
                   "workspace filter: a message lists another workspace's mission at L2")
def test_probe2_a_message_package_lists_no_mission_of_another_workspace(db):
    """assemble.py:249-256: open missions are read unfiltered by workspace."""
    mid = ids.new_id('mission')

    def extra(tx, who):
        tx.insert(entities.Mission(id=mid, workspace_id=OTHER_WS, title='Other mission',
                                   objective='o'), actor=who)
    msg = _message_fixture(db, extra)
    g = _gather_message(db, msg)
    assert ('mission', mid) not in _refs(g)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="assemble.py:257 live ideas are read with no workspace "
                   "filter: a message lists another workspace's idea at L2")
def test_probe3_a_message_package_lists_no_idea_of_another_workspace(db):
    """assemble.py:257-263: live ideas are read unfiltered by workspace."""
    iid = ids.new_id('idea')

    def extra(tx, who):
        tx.insert(entities.Idea(id=iid, workspace_id=OTHER_WS, text='an idea', title='i'),
                  actor=who)
    msg = _message_fixture(db, extra)
    g = _gather_message(db, msg)
    assert ('idea', iid) not in _refs(g)


def test_probe4_a_message_takes_confirmed_decisions_only_from_its_own_workspace(db):
    """assemble.py:70-77 and 84-86: for a message a CONFIRMED DECISION counts only from the
    message's workspace (L2). A plain FACT of a project is out of the message's scope."""
    own_p, other_p = ids.new_id('project'), ids.new_id('project')
    own_dec, other_dec, own_fact = (ids.new_id('knowledge_item') for _ in range(3))

    def extra(tx, who):
        tx.insert(entities.Project(id=own_p, workspace_id=ids.GLOBAL_WORKSPACE, name='Own'),
                  actor=who)
        tx.insert(entities.Project(id=other_p, workspace_id=OTHER_WS, name='Other'), actor=who)
        for kid, ws, pid, kind in ((own_dec, ids.GLOBAL_WORKSPACE, own_p, 'DECISION'),
                                   (other_dec, OTHER_WS, other_p, 'DECISION'),
                                   (own_fact, ids.GLOBAL_WORKSPACE, own_p, 'FACT')):
            tx.insert(entities.KnowledgeItem(id=kid, workspace_id=ws, type=kind, title='t',
                                             text='body', project_id=pid, state='CONFIRMED'),
                      actor=who)
    msg = _message_fixture(db, extra)
    g = _gather_message(db, msg)
    refs = _refs(g)
    assert ('knowledge_item', own_dec) in refs
    assert ('knowledge_item', other_dec) not in refs
    assert ('knowledge_item', own_fact) not in refs


def test_probe5_a_message_package_drops_a_meeting_of_another_workspace(db):
    """assemble.py:135-137: a projectless meeting is in a message's scope only when its
    workspace is the message's (or global)."""
    mid = ids.new_id('meeting')

    def extra(tx, who):
        tx.insert(entities.Meeting(id=mid, workspace_id=OTHER_WS, name='Other meeting'),
                  actor=who)
    msg = _message_fixture(db, extra)
    g = _gather_message(db, msg)
    assert ('meeting', mid) not in _refs(g)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="assemble.py:478 docstring says the package budget is the "
                   "size cap, but the rendered header and per-item prefixes (489) are not counted")
def test_probe6_memory_text_stays_within_the_package_budget_it_was_selected_under(db):
    """assemble.py:478 says "The package's budget is the size cap". The rendered prompt text
    adds a header and a `- TYPE title:` prefix per item, which tokens_estimate of the item
    text does not count: a package filled to its limit renders over it."""
    kids = [ids.new_id('knowledge_item') for _ in range(3)]
    pid = ids.new_id('project')
    texts = ['x' * 200, 'y' * 260, 'z' * 120]

    def write(tx, who):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='P'),
                  actor=who)
        for kid, text in zip(kids, texts):
            tx.insert(entities.KnowledgeItem(id=kid, workspace_id=ids.GLOBAL_WORKSPACE,
                                             type='FACT', title='t', text=text,
                                             project_id=pid, state='CONFIRMED'), actor=who)
        tx.append(_event('project.created', ('project', pid), who, project=pid))
    _do(db, write)
    limit = sum(tokens_estimate(t) for t in texts)
    pkg_id = ids.new_id('context_package')
    items = tuple({'ref': {'kind': 'knowledge_item', 'id': k}, 'tokens': tokens_estimate(t)}
                  for k, t in zip(kids, texts))

    def store(tx, who):
        tx.insert(entities.ContextPackage(id=pkg_id, workspace_id=ids.GLOBAL_WORKSPACE,
                                          subject_kind='mission', subject_id=ids.new_id('mission'),
                                          project_id=pid, as_of_seq=_head(db), query='',
                                          levels=P.LEVELS, budget={'limit_tokens': limit,
                                                                   'used_tokens': limit},
                                          items=items), actor=who)
        tx.append(_event('context_package.created', ('context_package', pkg_id), who))
    _do(db, store)
    with db.read() as conn:
        text = A.memory_text(conn, pkg_id, resources.homes(conn, None, ()))
    assert text and tokens_estimate(text) <= limit


def test_probe7_per_level_and_total_used_tokens_never_exceed_the_limit_for_any_budget(db):
    """assemble.py:391-409: the quotas (int share plus carry) must not add up past the limit,
    and each level's used tokens must not pass its own quota, for every small limit."""
    sizes = [40, 120, 260, 8, 800, 33, 512, 75, 1, 300]
    cands = []
    for lvl in P.LEVELS:
        for n, size in enumerate(sizes):
            cands.append(A._cand({'kind': 'knowledge_item', 'id': '%s%02d' % (lvl, n)}, lvl,
                                 'knowledge', 'FACT', 'knowledge_item', '%s%02d' % (lvl, n),
                                 AS_OF, 'w' * size, 'confirmed', 'because'))
    gathered = {'query': '', 'as_of_at': AS_OF, 'candidates': cands, 'excluded': [],
                'missing_information': []}
    for limit in range(1, 120):
        body = A.select(gathered, limit_tokens=limit)
        assert body['budget']['used_tokens'] <= limit, limit
        assert body['budget']['used_tokens'] == sum(i['tokens'] for i in body['items'])
        for lvl, b in body['budget']['levels'].items():
            assert b['used_tokens'] <= b['limit_tokens'], (limit, lvl, b)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="assemble.py:454-455 fresh() checks only package.project_id, "
                   "which is None for a message, so a listed project's event never stales it")
def test_probe8_a_message_package_is_stale_once_a_project_it_lists_changes(db):
    """assemble.py:440-460: a message package lists the workspace's projects (name, roots,
    repositories) at L1, but `fresh` only checks events of `package.project_id` (None here),
    the mission's work and knowledge. A user-visible project event after the snapshot leaves
    the package reported fresh while its listed project changed."""
    pid = ids.new_id('project')

    def extra(tx, who):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='Listed'),
                  actor=who)
    msg = _message_fixture(db, extra)
    snap = _head(db)
    pkg = entities.ContextPackage(id=ids.new_id('context_package'),
                                  workspace_id=ids.GLOBAL_WORKSPACE, subject_kind='message',
                                  subject_id=msg, project_id=None, as_of_seq=snap, query='')

    def change(tx, who):
        tx.append(_event('project.created', ('project', pid), who, project=pid))
    _do(db, change)
    with db.read() as conn:
        assert A.fresh(conn, pkg) is False
