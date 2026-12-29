"""Inventory row 22 (fyq1805) on the terminal screen: what Archeus knows about one
project, the list each number leads to, and the list's project filter."""

from archeus.core.application import knowledge
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.cli.tui import present as P

from v1.integration.test_fyq1782_projects import _hide, _project

from .conftest import app_on, press, row

PAST = '2020-01-01T00:00:00Z'


def _write(tc, fn):
    actor = Ref('user_device', tc.http('GET', '/v1/sync').json()['client']['principal_id'])
    return tc.core.db.writer.execute(lambda tx, **_: fn(tx, actor), {})


def _note(tc, title, pid=None, type='FACT', confirmed=False, **kw):
    def make(tx, actor):
        k = knowledge.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, type=type,
                               title=title, text=title + '.', source_kind='user',
                               project_id=pid, **kw)
        if confirmed:
            knowledge.confirm(tx, actor=actor, knowledge_item_id=k.id)
        return k.id
    return _write(tc, make)


def _open(app, text):
    row(app, lambda line: line['text'].strip() == text)
    return press(app, 'enter')


def test_the_project_page_counts_and_each_number_opens_that_list(core, tmp_path):
    pid = _project(core, tmp_path / 'alpha', 'alpha')
    _note(core, 'Plain fact', pid, confirmed=True)
    _note(core, 'Old fact', pid, confirmed=True, valid_until=PAST)
    _note(core, 'A proposal', pid, type='LESSON')
    _note(core, 'Everywhere rule', type='PREFERENCE', confirmed=True)
    got = core.http('GET', '/v1/knowledge?project=' + pid).json()['knowledge']
    assert {(k['project_id'], k['valid_until']) for k in got} == {(pid, None), (pid, PAST)}

    app = app_on(core, size=(100, 200))
    app.go({'view': 'world', 'project': pid})
    out = press(app)
    for said in ('What Archeus knows', '2 confirmed', '1 waiting for confirmation',
                 '1 confirmed item is past its valid-until date', 'fact: 2 confirmed',
                 'fact: 1 past its valid-until date', 'lesson: 1 waiting for confirmation',
                 'Review what waits', 'Show its relationships'):
        assert said in out, said
    assert 'preference' not in out

    out = _open(app, '1 confirmed item is past its valid-until date')
    assert 'State: confirmed, past its valid-until date' in out and 'Project: P alpha' in out
    assert 'Old fact' in out and 'Plain fact' not in out and 'Everywhere rule' not in out

    app.go({'view': 'world', 'project': pid})
    out = _open(app, 'lesson: 1 waiting for confirmation')
    assert 'State: candidate' in out and 'Type: lesson' in out
    assert 'A proposal' in out and 'Plain fact' not in out

    app.go({'view': 'world', 'project': pid})
    out = _open(app, 'Review what waits')
    assert '1 to review' in out and 'Project: P alpha' in out

    app.go({'view': 'world', 'project': pid})
    assert 'No recorded relationships.' in _open(app, 'Show its relationships')


def test_the_review_keeps_its_place_after_looking_at_an_item(core, tmp_path):
    pid = _project(core, tmp_path / 'alpha', 'alpha')
    _note(core, 'First proposal', pid)
    _note(core, 'Second proposal', pid)
    app = app_on(core, size=(100, 200))
    app.go({'view': 'world', 'project': pid})
    assert '2 to review' in _open(app, 'Review what waits')
    assert 'Second proposal.' in press(app, 'S')
    row(app, lambda line: line['target'] and line['target'][0] == 'open')
    press(app, 'enter')
    assert app.route['view'] == 'object'
    out = press(app, 'esc')
    assert '1 to review' in out and 'Second proposal.' in out


def test_the_list_filters_by_project_with_all_and_none(core, tmp_path):
    pid = _project(core, tmp_path / 'alpha', 'alpha')
    hidden = _project(core, tmp_path / 'secret', 'secret')
    _hide(core, hidden)
    _note(core, 'Alpha fact', pid)
    _note(core, 'Everywhere rule')
    app = app_on(core)
    app.go({'view': 'world'})
    app.ui['world'] = 'knowledge'
    out = press(app)
    assert 'Project: All projects' in out and 'Alpha fact' in out and 'Everywhere rule' in out
    out = press(app, 'p')
    assert 'Project: No project (rules that hold everywhere)' in out
    assert 'Everywhere rule' in out and 'Alpha fact' not in out
    out = press(app, 'p')
    assert 'Project: P alpha' in out and 'Alpha fact' in out and 'Everywhere rule' not in out
    out = press(app, 'p')                   # the hidden project is not offered
    assert 'Project: All projects' in out
    out = press(app, 't')
    assert 'Type: fact' in out and 'Alpha fact' in out
    out = press(app, 't')
    assert 'Type: decision' in out and 'Nothing matches these filters.' in out


def test_an_empty_project_says_so_in_words(core, tmp_path):
    pid = _project(core, tmp_path / 'alpha', 'alpha')
    app = app_on(core, size=(100, 200))
    app.go({'view': 'world', 'project': pid})
    out = press(app)
    assert 'Nothing known yet.' in out and 'Review what waits' not in out
    _note(core, 'One fact', pid, confirmed=True)
    app = app_on(core, size=(100, 200))
    app.go({'view': 'world', 'project': pid})
    out = press(app)
    assert 'Nothing waits for confirmation.' in out
    assert 'None of the confirmed is past its valid-until date.' in out


def test_a_far_future_date_has_not_passed():
    assert not P.past_due({'valid_until': '3500-01-01T00:00:00Z'}, 0)
    assert not P.past_due({'valid_until': '2027-01-01'}, 0)
    assert P.past_due({'valid_until': 'soon'}, 0)


def test_the_types_are_the_cores():
    assert P.KNOWLEDGE_TYPES == entities.KNOWLEDGE_TYPES
