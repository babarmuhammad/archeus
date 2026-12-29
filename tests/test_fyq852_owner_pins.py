import ast
import importlib
import os
import sys

import pytest

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
sys.path.insert(0, TOOLS)
SD = importlib.import_module('set_domain')
VMR = importlib.import_module('verify_model_routing')


@pytest.mark.xfail(strict=True, reason='OWNER: shot_gui discards audit_page and audit_widths '
                   'verdicts; whether they gate the exit code is an owner call')
def test_shot_gui_page_audit_verdicts_are_consumed():
    with open(os.path.join(TOOLS, 'shot_gui.py'), encoding='utf-8') as f:
        tree = ast.parse(f.read())
    discarded = [n.value.func.id for n in ast.walk(tree)
                 if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                 and isinstance(n.value.func, ast.Name)
                 and n.value.func.id in ('audit_page', 'audit_widths')]
    assert discarded == []


@pytest.mark.xfail(strict=True, reason='OWNER: rewrite() skips undecodable files by pin '
                   '(test_gaps16_tools_set_domain_a); main refusing them is an owner call')
def test_set_domain_rewrite_refuses_an_unreadable_file_that_names_the_old_host(monkeypatch,
                                                                              tmp_path):
    (tmp_path / 'bad.bin').write_bytes(b'\xff\xfe ' + SD.CURRENT.encode('ascii'))
    (tmp_path / 'ok.txt').write_text(SD.CURRENT + '\n', encoding='utf-8')
    monkeypatch.setattr(SD, 'ROOT', str(tmp_path))
    monkeypatch.setattr(SD, 'SKIP', set())
    monkeypatch.setattr(SD, 'untracked_files', lambda: [])
    monkeypatch.setattr(SD, 'link_skipped', lambda: [])
    monkeypatch.setattr(SD, 'tracked_text_files', lambda: ['bad.bin', 'ok.txt'])
    assert SD.main(['set_domain.py', 'new.example.test']) != 0


@pytest.mark.xfail(strict=True, reason='OWNER: load_assistant_turns tolerating bad lines is '
                   'pinned (test_load_assistant_turns_keeps_assistant_lines_and_tolerates_gaps); '
                   'whether the verdict fails on them is an owner call')
def test_verify_model_routing_fails_when_a_transcript_line_is_unreadable(monkeypatch, capsys,
                                                                        tmp_path):
    path = tmp_path / 't.jsonl'
    path.write_text('\n'.join([
        '{"type": "assistant", "message": {"model": "deepseek-v3"}, "uuid": "m1"}',
        '{"type": "assistant", "message": {"model": "claude-opus-4"}, "uuid": "lost"',
    ]) + '\n', encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['verify', str(path)])
    with pytest.raises(SystemExit) as exc:
        VMR.main()
    assert exc.value.code == 1
