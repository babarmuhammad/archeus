"""R52 owner questions 122 and 123: a non-finite number written out as a bare NaN or
Infinity token, which strict JSON readers (Claude Code's settings parser, downstream
JSON tools) reject.

Sources: claude_sessions/config.py:873 (write_json_atomic, json.dumps with the default
allow_nan) and archeus/cli/main.py:848 (automation show, why and simulate print
json.dumps(redact_json(out)) with the default allow_nan). The 122 writer now refuses (its
probe passes); the 123 probe stays a strict xfail until the owner answers.
"""

import json

import pytest

from archeus.cli import main
from claude_sessions import config as _c


def _refuse_constant(name):
    raise ValueError('%s is not JSON' % name)


@pytest.mark.parametrize('bad', [float('nan'), float('inf')])
def test_a_non_finite_value_is_refused_and_the_old_file_is_kept(tmp_path, bad):
    p = tmp_path / 'settings.json'
    p.write_text('{"keep": 1}', encoding='utf-8')
    with pytest.raises(ValueError):
        _c.write_json_atomic(str(p), {'x': bad})
    assert p.read_text(encoding='utf-8') == '{"keep": 1}'
    assert [f.name for f in tmp_path.iterdir()] == ['settings.json']


def test_the_refusal_names_the_key_that_holds_the_non_finite_number(tmp_path):
    with pytest.raises(ValueError, match=r'\$\.hooks\[1\]\.cost'):
        _c.write_json_atomic(str(tmp_path / 's.json'),
                             {'hooks': [{'cost': 1.0}, {'cost': float('nan')}]})


def test_a_non_finite_number_in_shown_json_is_not_printed_as_a_nan_token(monkeypatch, capsys):
    monkeypatch.setattr(main, '_running', lambda: {'port': 9})
    monkeypatch.setattr(main, '_get', lambda info, method, path, body=None, **kw: {
        'id': 'a1', 'score': float('nan')})
    rc = main.automation('show', 'a1')
    out = capsys.readouterr().out
    if out.strip():
        json.loads(out, parse_constant=_refuse_constant)
    assert rc != 0
