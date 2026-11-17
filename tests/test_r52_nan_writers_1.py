"""R52 owner questions 122 and 123: a non-finite number written out as a bare NaN or
Infinity token, which strict JSON readers (Claude Code's settings parser, downstream
JSON tools) reject.

Sources: claude_sessions/config.py:873 (write_json_atomic, json.dumps with the default
allow_nan) and archeus/cli/main.py:848 (automation show, why and simulate print
json.dumps(redact_json(out)) with the default allow_nan). Both probes are strict xfails
until the owner answers: the expected behaviour is a refusal, not a silent token.
"""

import json

import pytest

from archeus.cli import main
from claude_sessions import config as _c


def _refuse_constant(name):
    raise ValueError('%s is not JSON' % name)


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/config.py:873 write_json_atomic writes a bare NaN/Infinity token into "
    "the file (json.dumps default allow_nan); owner question 122"))
@pytest.mark.parametrize('bad', [float('nan'), float('inf')])
def test_a_non_finite_value_is_refused_and_the_old_file_is_kept(tmp_path, bad):
    p = tmp_path / 'settings.json'
    p.write_text('{"keep": 1}', encoding='utf-8')
    with pytest.raises(ValueError):
        _c.write_json_atomic(str(p), {'x': bad})
    assert p.read_text(encoding='utf-8') == '{"keep": 1}'
    assert [f.name for f in tmp_path.iterdir()] == ['settings.json']


@pytest.mark.xfail(strict=True, reason=(
    "archeus/cli/main.py:848 automation show prints json.dumps(redact_json(out)) with the "
    "default allow_nan, so a NaN number reaches stdout and the command exits 0; owner "
    "question 123"))
def test_a_non_finite_number_in_shown_json_is_not_printed_as_a_nan_token(monkeypatch, capsys):
    monkeypatch.setattr(main, '_running', lambda: {'port': 9})
    monkeypatch.setattr(main, '_get', lambda info, method, path, body=None, **kw: {
        'id': 'a1', 'score': float('nan')})
    rc = main.automation('show', 'a1')
    out = capsys.readouterr().out
    if out.strip():
        json.loads(out, parse_constant=_refuse_constant)
    assert rc != 0
