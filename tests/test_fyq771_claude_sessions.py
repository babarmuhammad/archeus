"""Red pins for the security review triage of cards T-9396 and T-9397 (fyq771)."""
import os
import urllib.request

import pytest

from archeus.core.redact import redact
from claude_sessions import config as _c
from claude_sessions import loops, mcp, memory, migrate, omniroute, plan_execute, proc


def test_mcp_doc_carrying_another_servers_marker_is_refused(tmp_path):
    cfg = str(tmp_path)
    doc = '<!-- MCP:other:START -->\n## MCP: other\nplanted\n<!-- MCP:other:END -->'
    assert mcp.update_global_claude_md_mcp('svc', doc, cfgdir=cfg) is False
    assert not os.path.exists(_c.global_claude_md_for(cfg))


def test_claudemd_digest_is_redacted_before_it_is_written(monkeypatch):
    from claude_sessions import claude_md
    secret = 'AKIA' + 'Z' * 16
    assert redact(secret) != secret
    mem = {'entities': [{'repo': 'r', 'module': 'm'}],
           'summaries': {'r/m': 'config holds key ' + secret}}
    written = []

    def fake_write(project_path, text):
        written.append(text)
        return False, '', ''
    monkeypatch.setattr(_c, 'load_settings', lambda: {'memory_to_claudemd': True})
    monkeypatch.setattr(claude_md, 'write_memory_block', fake_write)
    memory.sync_to_claudemd('/nowhere', 'nowhere', mem)
    assert written and secret not in written[0]


def test_connection_test_refuses_an_id_that_reads_as_an_option(monkeypatch):
    calls = []
    monkeypatch.setattr(omniroute, '_cli', lambda args, timeout=15: calls.append(args))
    ok, _msg = omniroute.cli_test_connection('--json')
    assert ok is False
    assert calls == []


def test_the_crontab_sweep_keeps_a_users_line_that_only_mentions_the_prefix(monkeypatch, tmp_path):
    home = tmp_path / '.claude'
    monkeypatch.setattr(_c, 'settings_file', str(home / 'archeus.json'))
    loops._save([{'id': 'abc123', 'interval': '1h', 'cfgdir': str(home)}], str(home))
    mine = '0 3 * * * /usr/local/bin/%sbackup.sh >> /var/log/bak.log' % migrate.OLD_TASK_PREFIX
    old = '*/15 * * * * python -m claude_sessions --loop-run abc123 # %sabc123' % (
        migrate.OLD_TASK_PREFIX)
    written = []
    table = {'text': mine + '\n' + old + '\n'}

    class _R:
        def __init__(self, returncode=0, stdout=''):
            self.returncode, self.stdout, self.stderr = returncode, stdout, ''

    def fake_run(argv, stdin=None, **kw):
        if argv == ['crontab', '-l']:
            return _R(0, table['text'])
        if argv == ['crontab', '-']:
            written.append(stdin or '')
            table['text'] = stdin or ''
        return _R(0)
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'run', fake_run)
    migrate._sweep_loops(str(home), [], [])
    assert written and mine in written[-1]
    assert migrate.OLD_TASK_PREFIX + 'abc123' not in written[-1]


def test_endpoint_probe_refuses_a_non_http_scheme(monkeypatch):
    seen = []
    from claude_sessions import netsafe
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    monkeypatch.setattr(urllib.request, 'urlopen', lambda url, timeout=None: seen.append(url))
    with pytest.raises(RuntimeError):
        plan_execute.check_endpoint('file:///etc/hosts')
    assert seen == []


def test_gui_mcp_add_refuses_an_env_value_that_reads_as_an_option(monkeypatch):
    from claude_sessions import gui_api
    calls = []
    monkeypatch.setattr(mcp, 'mcp_cli', lambda args, cfgdir=None, timeout=30: calls.append(args) or (True, ''))
    out = gui_api.api_mcp_add({}, {'name': 'svc', 'transport': 'stdio',
                                   'env': '--out=x', 'command': 'npx svc'})
    assert out['ok'] is False
    assert calls == []


def test_gui_mcp_add_refuses_a_header_that_reads_as_an_option(monkeypatch):
    from claude_sessions import gui_api
    calls = []
    monkeypatch.setattr(mcp, 'mcp_cli', lambda args, cfgdir=None, timeout=30: calls.append(args) or (True, ''))
    out = gui_api.api_mcp_add({}, {'name': 'svc', 'transport': 'http',
                                   'headers': '-s', 'url': 'https://x.example/mcp'})
    assert out['ok'] is False
    assert calls == []
