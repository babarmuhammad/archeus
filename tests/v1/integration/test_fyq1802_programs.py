"""fyq1802: each tool's update row names the program names looked for, never a path."""

from archeus.core.application import updates
from archeus.core.routing import router as R
from claude_sessions import harnesses
from v1.unit.test_routing_units import harness, own, snap, task

from .test_fyq1775_updates import feeds, installed  # noqa: F401  (fixtures)


def test_each_tool_names_the_programs_looked_for(feeds, installed):  # noqa: F811
    rows = {r['id']: r for r in updates.report()['tools']}
    assert rows['archeus']['programs'] == []
    for row_id, hid in (('claude_code', 'claude'), ('codex', 'codex'), ('pi', 'pi')):
        assert rows[row_id]['programs'] == list(harnesses.descriptor(hid)['exe_names'])
        assert not any('/' in n or '\\' in n for n in rows[row_id]['programs'])


def test_a_task_runs_on_the_tools_own_sign_in_when_no_account_is_added():
    """What the "no account" line says rests on: Core does route there."""
    d = R.route(task(), snap([harness('h', exempt=False)], [own('h')],
                             terms={'h': {'headless': 'permitted'}}))
    assert (d['result'], d['account_id'], d['account_ref']) == ('selected', None, 'h:default')
