"""fyq770: the headless `claude -p` that reads an untrusted repo carries the same
--disallowedTools list as every other headless call (llmcall.DISALLOWED_TOOLS),
not only the prompt sentence and an empty allowlist."""
import types

from claude_sessions import claude_md as cm, llmcall, memory, quota, render


def test_ai_scaffold_passes_the_disallowed_tools_list(tmp_path, monkeypatch):
    seen = {}

    class _Recording:
        def __init__(self, argv, **kwargs):
            seen['argv'] = list(argv)
            raise OSError('stop after recording argv')

    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(
        Popen=_Recording, PIPE=-1, TimeoutExpired=Exception))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(render, 'render_frame', lambda f: None)
    monkeypatch.setattr(cm.time, 'sleep', lambda s: None)
    proj = tmp_path / 'p'
    proj.mkdir()
    (proj / 'README.md').write_text('# P\n', encoding='utf-8')
    try:
        cm.ai_scaffold_claude_md(str(proj), None)
    except Exception:
        pass
    argv = seen.get('argv', [])
    assert '-p' in argv
    i = argv.index('--disallowedTools')
    assert argv[i + 1] == llmcall.DISALLOWED_TOOLS
