"""P24 fyq1312: owner answers Q118, Q119 and Q120.

Q118: the context digest's "Files touched" lists only files a tool changed, not files only read.
Q119: guard_hook refuses stdin that is non-empty but cannot be decoded or parsed; empty stdin is allowed.
Q120: _probe_reason scrubs with the bound homes, and falls back to shape-only scrub when that read fails.
"""

import io
import json
import sys
from types import SimpleNamespace

import pytest

from archeus.core.application import resources as R
from archeus.core.homes import Homes, scrub_shape
from archeus.core.redact import redact
from claude_sessions import context_inject as ci
from claude_sessions import guard_hook


def _jsonl(tmp_path, lines):
    path = tmp_path / 'session.jsonl'
    path.write_text('\n'.join(json.dumps(x) for x in lines) + '\n', encoding='utf-8')
    return str(path)


def _tool_use(name, inp):
    return {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'id': name, 'name': name, 'input': inp}]}}


def test_digest_lists_a_changed_file_and_not_a_read_only_one(tmp_path):
    path = _jsonl(tmp_path, [
        _tool_use('Read', {'file_path': '/p/read_only.py'}),
        _tool_use('Edit', {'file_path': '/p/edited.py'}),
    ])
    digest = ci._digest(path)
    assert '/p/edited.py' in digest
    assert '/p/read_only.py' not in digest


def test_digest_file_list_stays_bounded_with_edits(tmp_path):
    pad = 'x' * 300
    lines = [_tool_use('Edit', {'file_path': '/p/file-%06d-%s' % (i, pad)}) for i in range(5000)]
    digest = ci._digest(_jsonl(tmp_path, lines))
    assert 'file-004999' in digest and 'file-000000' not in digest
    assert len(digest) <= 1200 + 200


def _guard_on(monkeypatch, raw):
    monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', r'rm\s+-rf', 'blocked'])
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))
    return guard_hook.main()


@pytest.mark.parametrize('raw', [b'not json', b'{"tool_input":', b'\xff\xfe\x00bad', b'\x00\x01\x02\x03'])
def test_unparseable_or_undecodable_stdin_is_refused(monkeypatch, capsys, raw):
    assert _guard_on(monkeypatch, raw) == 2
    assert 'refused' in capsys.readouterr().err


@pytest.mark.parametrize('raw', [b'', b'   ', b'\n\t '])
def test_empty_stdin_is_allowed(monkeypatch, capsys, raw):
    assert _guard_on(monkeypatch, raw) == 0
    assert capsys.readouterr().err == ''


def test_missing_stdin_is_allowed(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', r'rm\s+-rf', 'blocked'])
    monkeypatch.setattr(sys, 'stdin', None)
    assert guard_hook.main() == 0


def test_probe_reason_falls_back_to_shape_scrub_when_the_homes_read_fails(monkeypatch):
    def fail(*_a, **_kw):
        raise OSError('registry read failed')
    monkeypatch.setattr(R, 'bound_homes', fail)
    detail = 'login refused for /home/someone/acct'
    tx = SimpleNamespace(conn=object(), live=(None, []))
    out = R._probe_reason(tx, {'detail': detail})
    assert out == scrub_shape(redact(detail))


def test_probe_reason_scrubs_with_the_bound_homes_when_the_read_works(monkeypatch):
    seen = {}

    def homes(conn, live):
        seen['called'] = True
        return Homes(shorts=lambda p: None)
    monkeypatch.setattr(R, 'bound_homes', homes)
    tx = SimpleNamespace(conn=object(), live=(None, []))
    assert R._probe_reason(tx, {'detail': 'probe ok'}) == 'probe ok'
    assert seen == {'called': True}
