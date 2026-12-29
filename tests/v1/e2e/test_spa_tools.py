"""fyq1802 in a real browser against a real Core: Control > Resources says, per tool,
whether Archeus can use it and what to do, at a desktop and a phone width, and says the
same to a read-only client. Every account home is a temporary folder."""

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.calls import ClaudeCodeCaller, PiCaller
from claude_sessions import config, pi
from v1.integration.test_fyq1775_updates import feeds, installed  # noqa: F401  (fixtures)
from v1.judge.http import TempCore

from .test_spa_p16 import Checks, _go, _open


@pytest.fixture
def real(archeus_home, tmp_path, monkeypatch, installed, feeds):  # noqa: F811
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path))
    monkeypatch.setattr(pi, 'configured', lambda home=None: {'ok': False, 'why': 'not asked'})
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN),
        callers=[ClaudeCodeCaller(), PiCaller()])).start()
    yield tc
    tc.stop()


def _post(tc, path, **body):
    r = tc.http('POST', path, body=dict(body, idempotency_key='k-' + path))
    assert r.status == 200, r.body


def test_resources_says_what_is_missing_and_what_to_do(browser, real, tmp_path):
    check = Checks()
    _post(real, '/v1/provider-terms/claude_code', headless='permitted')
    (tmp_path / 'login').mkdir()
    _post(real, '/v1/accounts', harness_id='claude_code', label='Work',
          auth_kind='subscription_oauth', home_ref=str(tmp_path / 'login'))
    for width, scopes in ((1280, None), (400, None), (400, ('observe',))):
        more = {} if scopes is None else {'scopes': scopes}
        context, page, errors = _open(browser, real, viewport={'width': width, 'height': 900}, **more)
        _go(page, '#/control/resources')
        claude = page.locator('[data-tool-setup="claude_code"]')
        claude.wait_for()
        said = claude.inner_text()
        for words in ('Usable with limits', 'Work: Unauthenticated', 'Check login again',
                      'not checked yet', '2.1.200'):
            check(words in said, '%s at %d: %s' % (words, width, said))
        codex = page.locator('[data-tool-setup="codex"]').inner_text()
        check('Not usable' in codex and 'was not found' in codex and 'codex' in codex, codex)
        check('archeus terms pi permit' in page.locator('[data-tool-setup="pi"]').inner_text(),
              'pi says what to run')
        check(feeds_untouched(real), 'the screen asks no release list')
        check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'),
              'no sideways scroll at %d' % width)
        check(not errors, errors)
        context.close()


def feeds_untouched(tc):
    return all(t['checked_at'] is None for t in tc.http('GET', '/v1/updates').json()['tools'])
