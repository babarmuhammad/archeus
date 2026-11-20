"""fyq213 probe for owner answer Q92: a dotted settings write under a non-object
key must be refused, not replace that key silently. Strict xfail until the fix
flips it. Runs in tmp_path with an explicit cfgdir, so no account is touched.
"""

import json

import pytest

from claude_sessions import ccsettings


@pytest.mark.xfail(strict=True, reason="Q92: _set_path replaces a non-object parent with {} and the write succeeds")
@pytest.mark.parametrize('legacy', ['legacy-string', ['allow-list']])
def test_q92_dotted_write_refuses_non_object_parent(tmp_path, legacy):
    path = tmp_path / 'settings.json'
    before = {'permissions': legacy, 'model': 'opus'}
    path.write_text(json.dumps(before), encoding='utf-8')
    ok, msg = ccsettings.write('permissions.defaultMode', 'plan', str(tmp_path))
    assert not ok, msg
    assert 'permissions' in msg
    assert json.loads(path.read_text(encoding='utf-8')) == before
