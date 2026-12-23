"""P22 row 24 (fyq1786) on the terminal screen: going through what Archeus
learned, one item after another."""

from archeus.core.application import knowledge
from archeus.core.domain import ids
from archeus.core.domain.values import Ref

from v1.integration.test_fyq1782_projects import _hide, _project

from .conftest import app_on, press


def _write(tc, fn):
    actor = Ref('user_device', tc.http('GET', '/v1/sync').json()['client']['principal_id'])
    return tc.core.db.writer.execute(lambda tx, **_: fn(tx, actor), {})


def _note(tc, title, supersedes=None):
    return _write(tc, lambda tx, actor: knowledge.new_item(
        tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, type='LESSON', title=title,
        text=title + ', in full.', source_kind='user', supersedes_id=supersedes).id)


def _state(tc, kid):
    return tc.http('GET', '/v1/knowledge/' + kid).json()['state']


def test_the_candidates_are_reviewed_one_after_another(core):
    old = _note(core, 'Deploys run on Friday')
    _write(core, lambda tx, actor: knowledge.confirm(tx, actor=actor, knowledge_item_id=old))
    a = _note(core, 'First learned')
    b = _note(core, 'Deploys run on Monday', supersedes=old)
    c = _note(core, 'Third learned')
    d = _note(core, 'Fourth learned')
    app = app_on(core)
    app.go({'view': 'world'})
    app.ui['world'] = 'knowledge'
    screen = press(app)
    assert 'To review · 4' in screen
    out = press(app, 'enter')
    assert '4 to review' in out and 'First learned, in full.' in out and 'cannot be brought back' in out

    out = press(app, 'C')
    assert _state(core, a) == 'CONFIRMED'
    assert 'Confirmed. 3 left.' in out
    assert 'would replace' in out and 'Deploys run on Friday, in full.' in out

    out = press(app, 'R')                    # one key: no question in between
    assert _state(core, b) == 'RETRACTED' and 'Rejected. 2 left.' in out

    _write(core, lambda tx, actor: knowledge.confirm(tx, actor=actor, knowledge_item_id=c))
    app.invalidate(lambda _p: True)
    out = press(app)
    assert 'already decided (confirmed)' in out and 'Fourth learned, in full.' in out

    out = press(app, 'S')
    assert _state(core, d) == 'CANDIDATE'
    assert 'None is left' in out and '1 was skipped' in out

    press(app, 'esc', 'enter')               # the next review holds the skipped one
    assert '1 to review' in press(app)


def test_without_control_only_skip_is_offered(core):
    a = _note(core, 'First learned')
    app = app_on(core)
    app.can = lambda scope: scope == 'observe'
    app.go({'view': 'world', 'review': True})
    out = press(app)
    assert '[S] Skip' in out and 'Confirm' not in out.replace('Confirmed', '') and '“control”' in out
    press(app, 'C', 'R')
    assert _state(core, a) == 'CANDIDATE'


def test_the_project_choice_leaves_out_a_hidden_project(core, tmp_path):
    shown = _project(core, tmp_path / 'a', 'Shown')
    hidden = _project(core, tmp_path / 'b', 'Tucked away')
    assert _hide(core, hidden).status == 200
    app = app_on(core)
    app.go({'view': 'world', 'review': True})
    press(app)
    seen = []
    for _ in range(3):
        press(app, 'p')
        seen.append(app.ui['review']['project'])
    assert shown in seen and hidden not in seen
