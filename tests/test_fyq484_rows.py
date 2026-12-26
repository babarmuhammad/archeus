import json
import threading

from claude_sessions import flowgraph


def _long_session(path, n):
    with open(path, 'w', encoding='utf-8') as fh:
        for i in range(n):
            fh.write(json.dumps({
                'type': 'user', 'uuid': 'u%d' % i,
                'message': {'role': 'user', 'content': 'prompt %d %s' % (i, 'x' * 200)},
            }) + '\n')


def test_flow_strip_reads_only_the_tail_of_a_big_transcript(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    from claude_sessions import gui_api

    f = tmp_path / 'session.jsonl'
    _long_session(f, 3000)
    full = list(flowgraph.build_events(str(f), harness='claude'))

    seen = []
    real_iter = flowgraph.iter_json

    def counting(path, **kw):
        for obj in real_iter(path, **kw):
            seen.append(obj)
            yield obj

    monkeypatch.setattr(flowgraph, 'iter_json', counting)
    strip = gui_api._strip_of(str(f), 'claude')

    assert len(seen) < 1000, 'strip parsed %d of 3000 lines' % len(seen)
    assert strip == [{'t': e.get('t') or 0, 'type': e['type'],
                      'name': e.get('name') or '', 'dur': e.get('dur') or 0}
                     for e in full[-gui_api._STRIP_EVENTS:]]


class _Style:
    def paint(self, text, *a, **k):
        return text

    def glyph(self, g):
        return g['glyph']


def test_top_line_says_unknown_attention_when_the_read_failed(monkeypatch):
    from archeus.cli.tui import app as tui
    monkeypatch.setattr(tui.time, 'strftime', lambda *a: '00:00')
    top = tui.App.__new__(tui.App)
    top.cache, top.st = {}, _Style()
    top.route, top.under, top.clock = {'view': 'home'}, {'view': 'home'}, lambda: 0
    line = top.top_line(200)
    assert 'unknown attention' in line and ' 0 attention' not in line


def test_pager_approval_asked_off_a_job_thread_refuses_instead_of_blocking(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    from claude_sessions import claude_md, gui_api  # noqa: F401 (installs the job bridge)

    out = {}

    def call():
        out['r'] = claude_md._pager_confirm('CLAUDE.md — approve to write', 'body')
    t = threading.Thread(target=call, daemon=True)
    t.start()
    t.join(5)
    assert not t.is_alive(), 'pager approval blocked a request thread on wait_event'
    assert out['r'] is False
