"""T-2231 Qwen tools review, findings F9-F12 (F1-F8 are in test_r52_t2231_a.py).

Strict xfail probes: each states the behaviour a fix must produce and fails
today for the reason in its marker. Every probe runs the real tool function on
tmp_path fixtures; no account home, transcript or credential file is opened.
"""

import ast
import pathlib
import types

import pytest

from tools import gen_metrics as GM
from tools import gen_plugin as GP
from tools import p21_classifier_moves as P

REPO = pathlib.Path(__file__).resolve().parents[3]


@pytest.fixture
def plugin_trees(monkeypatch, tmp_path):
    src = tmp_path / 'templates'
    dst = tmp_path / 'skills'
    (src / 'alpha').mkdir(parents=True)
    (src / 'alpha' / 'SKILL.md').write_text('---\nname: alpha\n---\nbody\n', encoding='utf-8')
    dst.mkdir()
    monkeypatch.setattr(GP, 'SRC', str(src))
    monkeypatch.setattr(GP, 'DST', str(dst))
    return dst


# ── finding 9: gen_plugin sync deletes files it does not own ──

@pytest.mark.xfail(strict=True, reason='F9: gen_plugin sync removes every file under plugin/skills that is '
                   'not a generated SKILL.md, including a helper a skill ships beside it')
def test_f9_sync_keeps_a_helper_file_beside_a_skill(plugin_trees):
    assert GP.main([]) == 0
    helper = plugin_trees / 'alpha' / 'helper.py'
    helper.write_text('print(1)\n', encoding='utf-8')
    GP.main([])
    assert helper.exists()


@pytest.mark.xfail(strict=True, raises=UnicodeDecodeError, reason='F9: --check reads every file under '
                   'plugin/skills as UTF-8, so one binary asset crashes the gate instead of passing it')
def test_f9_check_ignores_a_binary_asset_beside_a_skill(plugin_trees):
    assert GP.main([]) == 0
    (plugin_trees / 'alpha' / 'icon.bin').write_bytes(b'\xff\xfe\x00\x81')
    assert GP.main(['--check']) == 0


# ── finding 10: gen_metrics rewrites README with text-mode I/O ──

@pytest.mark.xfail(strict=True, reason='F10: write_badge reads README in text mode with errors=ignore and '
                   'writes it back as LF, so CRLF endings and invalid bytes do not survive the rewrite')
def test_f10_badge_rewrite_keeps_crlf_and_every_byte(monkeypatch, tmp_path):
    readme = tmp_path / 'README.md'
    original = b'# T\r\n\r\n[![tests](https://img.shields.io/badge/tests-100-green)](x)\r\n\xff end\r\n'
    readme.write_bytes(original)
    monkeypatch.setattr(GM, 'ROOT', str(tmp_path))
    monkeypatch.setattr(GM, 'README', str(readme))
    GM.write_badge(200)
    assert readme.read_bytes() == original.replace(b'tests-100', b'tests-200')


@pytest.mark.xfail(strict=True, reason='F10: write_badge(0) rewrites the badge to tests-0, overwriting the '
                   'last real count with the placeholder the fallback produces')
def test_f10_a_zero_count_does_not_overwrite_the_badge(monkeypatch, tmp_path):
    readme = tmp_path / 'README.md'
    original = b'[![tests](https://img.shields.io/badge/tests-1706-green)](x)\n'
    readme.write_bytes(original)
    monkeypatch.setattr(GM, 'ROOT', str(tmp_path))
    monkeypatch.setattr(GM, 'README', str(readme))
    GM.write_badge(0)
    assert readme.read_bytes() == original


# ── finding 11: inspect_cluster reads --node's value as the output path ──

@pytest.mark.xfail(strict=True, reason='F11: OUT is argv[1] whatever it is, so `--node 7` with no output '
                   'path writes the screenshot to a file named --node')
def test_f11_node_flag_is_not_taken_as_the_output_path():
    src = (REPO / 'tools' / 'inspect_cluster.py').read_text(encoding='utf-8')
    keep = [n for n in ast.parse(src).body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in ('OUT', 'NODE', 'LINK') for t in n.targets)]
    ns = {'sys': types.SimpleNamespace(argv=['inspect_cluster.py', '--node', '7']),
          'pathlib': pathlib}
    exec(compile(ast.Module(body=keep, type_ignores=[]), 'inspect_cluster', 'exec'), ns)
    assert ns['OUT'] == pathlib.Path('cluster.png')
    assert ns['NODE'] == 7


# ── finding 12: test literals folded into the classifier corpus unbounded ──

@pytest.mark.xfail(strict=True, reason='F12: static_string folds `"a" * 2_000_000` into a corpus command, so '
                   'a test literal of any size becomes a row of corpus.json (owner question: bound or keep)')
def test_f12_a_folded_test_literal_is_bounded_in_size():
    value = P.static_string(ast.parse("'a' * 2_000_000", mode='eval').body)
    assert value is None or len(value) <= 512
