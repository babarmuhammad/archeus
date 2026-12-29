"""Guard for gen_ui writes (triage r54 T-9068 F7): a failed write replaces no generated
file. Every changed file goes to a temp file first and is replaced only when all temps
are written. The targets are temp files and the failure is injected."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import gen_ui  # noqa: E402


@pytest.mark.parametrize('bad', ['one.ts', 'two.ts'])
def test_a_failed_ui_write_replaces_no_generated_file(tmp_path, monkeypatch, capsys, bad):
    one = tmp_path / 'one.ts'
    two = tmp_path / 'two.ts'
    one.write_text('old one\n', encoding='utf-8')
    two.write_text('old two\n', encoding='utf-8')
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({str(one): 'new one\n',
                                                     str(two): 'new two\n'}, []))
    real_mkstemp = gen_ui.tempfile.mkstemp
    calls = []

    def flaky(*args, **kwargs):
        calls.append(kwargs.get('dir'))
        if len(calls) == ['one.ts', 'two.ts'].index(bad) + 1:
            raise OSError('disk full')
        return real_mkstemp(*args, **kwargs)
    monkeypatch.setattr(gen_ui.tempfile, 'mkstemp', flaky)

    assert gen_ui.main([]) == 1
    assert one.read_text(encoding='utf-8') == 'old one\n'
    assert two.read_text(encoding='utf-8') == 'old two\n'
    assert not [p for p in os.listdir(tmp_path) if p.endswith('.tmp')]
    assert 'disk full' in capsys.readouterr().err
