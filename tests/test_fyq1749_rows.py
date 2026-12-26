import os

import pytest

from archeus.core import doctor
from archeus.core.execution import manager
from claude_sessions import worklog


def test_a_hook_file_saved_with_a_bom_is_no_finding(tmp_path, monkeypatch, capsys):
    hook = tmp_path / 'hook.py'
    hook.write_bytes(b'\xef\xbb\xbfprint(1)\n')
    monkeypatch.setattr(manager, 'HOOK', str(hook))
    assert not doctor.doctor() & doctor.DOCTOR_HOOK
    assert 'the execution hook' not in capsys.readouterr().out


@pytest.mark.skipif(os.sep == '\\', reason='a backslash is a separator here')
def test_a_backslash_in_a_file_name_is_kept(tmp_path):
    f = tmp_path / 'a\\b.py'
    f.write_text('', encoding='utf-8')
    assert worklog._rel(str(f), str(tmp_path)) == 'a\\b.py'
    assert worklog._rel(str(f), '') == 'a\\b.py'
