"""Control > Resources > Models in a real browser against a real Core: each
tool's offers in words, its catalogue apart, by keyboard, at phone and wide
width, light and dark."""

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeCaller, FakeHarness
from v1.judge.http import TempCore

from .test_spa_p16 import _go, _open
from .test_spa_resources import _account


@pytest.fixture
def models_core(archeus_home):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        callers=[FakeCaller()])).start()
    yield tc
    tc.stop()


@pytest.mark.parametrize('width,scheme', [(390, 'light'), (1280, 'dark')])
def test_models_are_grouped_by_tool_with_their_state_in_words(browser, models_core, width, scheme):
    off = _account(models_core)
    r = models_core.http('POST', '/v1/accounts/%s/state' % off,
                         body={'enabled': False, 'idempotency_key': 'off'})
    assert r.status == 200, r.body
    context, page, errors = _open(browser, models_core, color_scheme=scheme,
                                  viewport={'width': width, 'height': 800})
    _go(page, '#/control/resources')
    tool = page.locator('[data-model-tool="fake"]')
    tool.locator('[data-offer="fake-model"]').wait_for()
    said = tool.locator('[data-offer="fake-model"]').inner_text()
    assert 'Work laptop' in said and 'Turned off: You turned this account off.' in said
    summary = tool.locator('summary')
    assert summary.inner_text() == '1 model in its catalogue (built-in list)'
    listed = tool.locator('details p')
    assert not listed.is_visible()
    summary.focus()
    page.keyboard.press('Enter')
    assert listed.inner_text() == 'fake-model'
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    context.close()
