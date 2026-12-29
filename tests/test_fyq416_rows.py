"""fyq416 rows from the Qwen T-2322 review (triage r55, branch pv20-fyq416).

One section per row that is real on this tree. Rows that are pinned on purpose or not
real are recorded in .collab/runs/triage-r55-T-2322.md, not here.
"""

import pytest

from claude_sessions import hooks


# ── Q-2322-10 hook identity strips every spelling of the interpreter ──────────

@pytest.mark.parametrize('command', [
    '"C:\\Program Files\\Python313\\python.exe" -m recall',
    'pythonw.exe -m recall',
    'python3.13t.exe -m recall',
    'python_d.exe -m recall',
    'py.exe -3.13 -m recall',
    'py -m recall',
])
def test_every_interpreter_spelling_reduces_to_the_same_hook_key(command):
    assert hooks._PYEXE.sub('', command) == '-m recall'
