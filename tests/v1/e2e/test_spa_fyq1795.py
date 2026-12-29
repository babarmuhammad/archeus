"""Inventory row 48 (fyq1795) in a real browser against a real Core: reviewing the changes
of a worktree. Fake caller and a hand-made comparison."""

from archeus.core import engine, ports, runtime
from archeus.core.world import worktrees
from archeus.harnesses.fake import FakeCaller, FakeHarness

from v1.integration.test_fyq1791_worktrees import register, repo
from v1.integration.test_fyq1795_review import ANSWER, SECRET, comparison
from v1.judge.http import TempCore

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open


def test_the_changes_are_reviewed_from_the_screen(browser, archeus_home, tmp_path, monkeypatch):
    check = Checks()
    monkeypatch.setattr(worktrees, 'diff', lambda *a, **kw: comparison())
    caller = FakeCaller('fake', replies={'review': [{'parsed': ANSWER}]})
    core = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), callers=[caller],
        executors=[FakeHarness()])).start()
    try:
        main = repo(tmp_path / 'main')
        register(core, main)
        pid = core.http('GET', '/v1/projects').json()['projects'][0]['id']
        context, page, errors = _open(browser, core, viewport={'width': 1280, 'height': 900})
        _go(page, '#/world/' + pid)
        page.get_by_role('button', name='main', exact=True).click()
        page.get_by_role('button', name='Review these changes').click()
        section = page.get_by_role('region', name='Review', exact=True)
        wait(page, lambda: section.count() == 1 and '2 problems found' in section.inner_text(),
             what='the findings')
        text = section.inner_text()
        for said in ('critical', 'app.py:3', 'Small thing',
                     'for naming a file that is not in the comparison', 'opinion'):
            check(said in text, said)
        check(SECRET not in page.content(), 'the secret is masked')
        check(len([s for s, _p in caller.sent if s.purpose == 'review']) == 1, 'one call')
        page.set_viewport_size({'width': 390, 'height': 800})
        check(page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'),
              'no sideways scroll on a phone')
        check(errors == [], errors)
        context.close()
    finally:
        core.stop()
