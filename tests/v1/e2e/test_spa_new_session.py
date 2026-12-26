"""A new session started from the app, in a real browser against a real Core
whose terminal only records: nothing is opened and no tool runs."""
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


class Terminal(JudgeTerminal):
    """Records, after the moment a real window takes; `fail` is what opening says."""
    fail = None

    def open_terminal(self, argv, *, cwd, env, title=''):
        time.sleep(0.5)
        if self.fail:
            return None, self.fail
        return super().open_terminal(argv, cwd=cwd, env=env, title=title)


def _field(form, name):
    # a select's label holds its options too, so only its own first word names it
    return form.locator('label').filter(has_text=re.compile('^' + name)).locator('select')


def _fits(form):
    # the form's own width: a long repository path already widens the project page at 400 px
    return form.evaluate('f => [f, ...f.querySelectorAll("*")].every('
                         'e => e.getBoundingClientRect().right <= innerWidth)')


@pytest.fixture
def rig(archeus_home):
    def harness(id):
        return FakeHarness(id=id, capabilities=('interactive', 'resume', 'headless'),
                           models=('fake-model', 'fake-large'), efforts=('low', 'high'))
    gone = harness('fake_gone')
    gone.discover = lambda: base.HarnessInfo('fake_gone', False, None, None)
    terminal = Terminal(archeus_home)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[harness('fake_a'), gone],
        callers=[], sessions=[FakeSessions('fake_a')], terminal=terminal)).start()
    assert tc.core.sessions.node is terminal        # before anything is pressed
    tc.terminal = terminal
    yield tc
    tc.stop()


@pytest.mark.parametrize('width', [1280, 400])
def test_a_new_session_from_the_project_and_from_the_list(browser, rig, tmp_path, width):
    folder = tmp_path / 'work'
    subprocess.run(['git', 'init', '-q', str(folder)], check=True)
    r = rig.http('POST', '/v1/projects', body={'name': 'one', 'root_paths': [str(folder)],
                                               'idempotency_key': 'p1'})
    assert r.status == 200, r.body
    pid = r.json()['project']['id']
    check = Checks()
    context, page, errors = _open(browser, rig, viewport={'width': width, 'height': 900})
    posts = []
    page.on('request', lambda q: posts.append(q.post_data_json)
            if q.method == 'POST' and q.url.endswith('/v1/sessions') else None)

    _go(page, '#/world')
    page.locator('[data-project="%s"] a' % pid).click()
    page.locator('summary', has_text='New session').click()
    form = page.locator('details[data-new-session]')
    check('on the computer that runs Archeus' in form.inner_text(), 'it says where it opens')
    tool = _field(form, 'Tool')
    wait(page, lambda: tool.locator('option').count() == 1, what='the installed tools')
    check(tool.locator('option').all_inner_texts() == ['fake_a'], 'only the installed tool')
    _field(form, 'Model').select_option('fake-large')
    _field(form, 'Effort').select_option('high')
    start = form.get_by_role('button', name='Start session')
    check(_fits(form), 'the form fits')
    _shot(page, 'new-session-%d' % width)
    # both presses before the page can redraw the button as busy
    start.evaluate('b => { b.click(); b.click(); }')
    started = form.locator('[data-session]')
    started.wait_for()
    launched = rig.terminal.launches()
    check(len(posts) == 1 and len(launched) == 1, 'a double press opens one window')
    body = dict(posts[0])
    key = body.pop('idempotency_key')
    check(body == {'harness_id': 'fake_a', 'cwd': str(folder), 'launch': True, 'project_id': pid,
                   'account_id': None, 'model': 'fake-large', 'effort': 'high',
                   'permission_mode': None}, body)
    check(launched[0]['cwd'] == str(folder), 'in the project’s folder')

    rig.terminal.fail = 'no terminal here'
    start.click()
    wait(page, lambda: 'Launch failed: no terminal here' in form.inner_text(),
         what='the failed launch')
    check(form.get_by_role('button', name='Resume').is_visible(), 'it offers Resume')
    sid = started.get_attribute('data-session')
    check('Launch failed' in started.inner_text() and 'Open' not in started.inner_text(),
          started.inner_text())
    check(_fits(form), 'the failure fits')
    _shot(page, 'new-session-failed-%d' % width)

    _go(page, '#/control/sessions')
    row = page.locator('li[data-session="%s"]' % sid)
    row.wait_for()
    check('Launch failed' in row.inner_text() and 'Open' not in row.inner_text(), row.inner_text())
    rig.terminal.fail = None
    page.locator('summary', has_text='New session').click()
    form = page.locator('details[data-new-session]')
    check(_field(form, 'Project').input_value() == pid, 'the only project is chosen')
    wait(page, lambda: form.get_by_role('button', name='Start session').is_enabled(),
         what='one press is enough')
    form.get_by_role('button', name='Start session').click()
    wait(page, lambda: len(rig.terminal.launches()) == 2, what='the second window')
    check(not _overflows(page), 'the list fits')
    check(not errors, errors)
    context.close()

    context, page, errors = _open(browser, rig, scopes=('observe',),
                                  viewport={'width': width, 'height': 900})
    for where in ('#/control/sessions', '#/world'):
        _go(page, where)
        if where == '#/world':
            page.locator('[data-project="%s"] a' % pid).click()
            page.get_by_role('heading', name='one').wait_for()
        else:
            page.locator('li[data-session="%s"]' % sid).wait_for()
        check(not page.locator('details[data-new-session]').count(),
              'not offered without control: ' + where)
    context.close()


def test_two_launches_with_one_key_open_one_window(rig, tmp_path):
    """The route's guarantee behind the button, for a client that sends twice."""
    body = {'harness_id': 'fake_a', 'cwd': str(tmp_path), 'launch': True, 'idempotency_key': 'k1'}
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda _: rig.http('POST', '/v1/sessions', body=body), range(2)))
    assert [r.status for r in got] == [200, 200], [r.body for r in got]
    assert len(rig.terminal.launches()) == 1
    assert sorted(r.json()['launch']['launched'] for r in got) == [False, True]
