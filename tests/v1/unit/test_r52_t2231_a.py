"""T-2231 Qwen review findings 1-8 under tools/: probes and pins.

Each probe runs the real tool function on tmp_path fixtures or on repo data that
the tool already reads. No account home, transcript store or credential file is
touched: verify_model_routing is driven only through CONFIG_PROJECTS pointed at
tmp_path.
"""

import importlib.util
import io
import json
import os
import sys

import pytest

from tools import verify_model_routing as V
from tools import set_domain as SD
from tools import gen_tour as GT
from tools import gen_ui as GU
from tools import fuzz_p20 as FZ


def _jsonl(path, lines):
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def _turn(model, sidechain=False, uuid='u'):
    obj = {'type': 'assistant', 'message': {'model': model}, 'uuid': uuid}
    if sidechain:
        obj['isSidechain'] = True
    return json.dumps(obj)


def _run_main(monkeypatch, capsys, argv):
    monkeypatch.setattr(sys, 'argv', argv)
    try:
        V.main()
    except SystemExit as exc:
        return exc.value.code, capsys.readouterr().out
    return 0, capsys.readouterr().out


# ── finding 1: no-argument run must not read the account home ─────────────

@pytest.mark.xfail(strict=True, reason='F1: with no argument verify_model_routing reads the newest '
                   'transcript under CONFIG_PROJECTS (the account home)')
def test_f1_no_argument_does_not_read_transcripts_from_the_account_home(monkeypatch, capsys, tmp_path):
    projects = tmp_path / 'account-projects'
    projects.mkdir()
    _jsonl(projects / 'private.jsonl', [_turn('deepseek-v3', uuid='m1')])
    monkeypatch.setattr(V, 'CONFIG_PROJECTS', str(projects))
    code, out = _run_main(monkeypatch, capsys, ['verify'])
    assert code not in (0, None) and 'private.jsonl' not in out


# ── finding 2: a gate that judged nothing must not print PASS ─────────────

@pytest.mark.xfail(strict=True, reason='F2: transcript with no assistant turns prints RESULT: PASS, exit 0')
def test_f2_transcript_with_no_assistant_turns_does_not_pass(monkeypatch, capsys, tmp_path):
    path = _jsonl(tmp_path / 'empty.jsonl', [json.dumps({'type': 'user', 'uuid': 'x'})])
    code, out = _run_main(monkeypatch, capsys, ['verify', str(path)])
    assert code not in (0, None), out


@pytest.mark.xfail(strict=True, reason='F2: assistant turns that carry no model id print RESULT: PASS')
def test_f2_turns_without_any_model_id_do_not_pass(monkeypatch, capsys, tmp_path):
    path = _jsonl(tmp_path / 'nomodel.jsonl', [
        json.dumps({'type': 'assistant', 'message': {}, 'uuid': 'a'}),
        json.dumps({'type': 'assistant', 'uuid': 'b'}),
    ])
    code, out = _run_main(monkeypatch, capsys, ['verify', str(path)])
    assert code not in (0, None), out


# ── finding 8: set_domain hyphen labels and the --check exit code ──────────

@pytest.fixture
def repo(monkeypatch, tmp_path):
    monkeypatch.setattr(SD, 'ROOT', str(tmp_path))
    monkeypatch.setattr(SD, 'SKIP', set())
    rels = []
    monkeypatch.setattr(SD, 'tracked_text_files', lambda: list(rels))
    return tmp_path, rels


@pytest.mark.xfail(strict=True, reason='F8: a host label ending in a hyphen (foo-.com) is accepted and rewritten')
def test_f8_host_label_with_trailing_hyphen_is_refused(repo, capsys):
    root, rels = repo
    rels.append('a.txt')
    (root / 'a.txt').write_text('on %s' % SD.CURRENT, encoding='utf-8')
    assert SD.main(['set_domain.py', 'foo-.com']) == 2
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'on %s' % SD.CURRENT


@pytest.mark.xfail(strict=True, reason='F8: a label with a hyphen next to a dot (foo.-bar.com) is accepted')
def test_f8_host_label_with_hyphen_after_a_dot_is_refused(repo, capsys):
    root, rels = repo
    rels.append('a.txt')
    (root / 'a.txt').write_text('on %s' % SD.CURRENT, encoding='utf-8')
    assert SD.main(['set_domain.py', 'foo.-bar.com']) == 2
    assert (root / 'a.txt').read_text(encoding='utf-8') == 'on %s' % SD.CURRENT


@pytest.mark.xfail(strict=True, reason='F8: --check returns 0 even when a tracked file cannot be scanned')
def test_f8_check_fails_when_a_tracked_file_cannot_be_scanned(repo, capsys):
    root, rels = repo
    rels.append('bad.bin')
    (root / 'bad.bin').write_bytes(b'\xff ' + SD.CURRENT.encode('ascii'))
    assert SD.main(['set_domain.py', '--check']) != 0


# ── finding 3: freshness of the WebP sibling is decided by size ───────────

@pytest.fixture
def opt(monkeypatch, tmp_path):
    pytest.importorskip('PIL.Image')
    spec = importlib.util.spec_from_file_location(
        'optimize_images_probe', os.path.join(os.path.dirname(V.__file__), 'optimize_images.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path))
    return mod


def _put(root, rel, data):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


@pytest.mark.xfail(strict=True, reason='F3: a same-size WebP with different bytes is kept as current')
def test_f3_same_size_different_content_is_rewritten(opt, tmp_path):
    out = _put(tmp_path, os.path.join('docs', 'x.webp'), b'a' * 500)
    _put(tmp_path, os.path.join('docs', 'x.png'), b's' * 2000)
    stale = []
    opt._write('docs/x.webp', 'docs/x.png', b'b' * 500, stale, False, 'n')
    assert open(out, 'rb').read() == b'b' * 500 and stale == ['docs/x.webp']


# ── finding 4: the e-stop clear must run on every fuzz iteration ──────────

@pytest.mark.xfail(strict=True, reason='F4: an iteration whose request raises skips LocalNode.clear_estop()')
def test_f4_estop_is_cleared_on_every_iteration_even_when_a_request_raises(monkeypatch):
    calls = []

    class _Fake:
        def __init__(self, api, method, path, raw, token):
            calls.append(path)
            self.wfile = io.BytesIO(b'HTTP/1.1 201 Created\r\n\r\n{"id": "msn_seed"}')
            if len(calls) == 3:
                raise RuntimeError('handler raised after engaging the e-stop')
            self._status = 200

    cleared = []
    monkeypatch.setattr(FZ, '_Request', _Fake)
    monkeypatch.setattr(FZ.LocalNode, 'clear_estop', staticmethod(lambda: cleared.append(1)))
    FZ.fuzz_routes(type('Api', (), {})(), 'tok', seed=1, budget=3)
    assert len(cleared) == 3


# ── finding 5: the baseline never records a held command ──────────────────

@pytest.mark.xfail(strict=True, reason='F5: classify(candidate=False) hard-codes held=False, so held-cap-removed '
                   'can never fire')
def test_f5_baseline_classification_records_the_command_cap(tmp_path):
    from archeus.core.execution import canonical
    import tools.p21_classifier_moves as P

    shapes = tmp_path / 'shapes.json'
    shapes.write_text(json.dumps({
        'context': {'workdir': str(tmp_path), 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}},
        'paths': {},
        'policies': {'none': {'stage': 'action', 'chain': {'TASK': 'proof-task'},
                              'candidates': [], 'task_classes': []}},
        'commands': [['PowerShell', 'ls']],
    }), encoding='utf-8')
    out = tmp_path / 'out.json'
    P.classify(str(tmp_path), str(shapes), str(out), candidate=False)
    row = json.loads(out.read_text(encoding='utf-8'))[0]
    assert canonical.needs_command_cap('PowerShell', {'command': 'ls'}, False)
    assert row.get('held_cap') is True, row


# ── finding 6: a bad tokens.json must produce a report, not a traceback ───

@pytest.mark.xfail(strict=True, reason='F6: tokens.json with a non-numeric space entry raises TypeError from a '
                   'renderer instead of returning a problem list')
def test_f6_bad_tokens_file_is_reported_not_raised(monkeypatch, capsys):
    real_load = GU.load
    tokens = real_load(GU.TOKENS)
    tokens['space'] = [['0'] for _ in tokens['space']]

    def fake_load(path):
        return tokens if path == GU.TOKENS else real_load(path)

    monkeypatch.setattr(GU, 'load', fake_load)
    assert GU.main(['gen_ui.py', '--check']) == 1


# ── finding 7: CRLF checkouts are current in both generators (refuted) ─────

def test_f7_gen_tour_treats_a_crlf_checkout_as_current(monkeypatch, tmp_path, capsys):
    out = tmp_path / 'tour.ts'
    out.write_bytes(GT.render().replace('\n', '\r\n').encode('utf-8'))
    monkeypatch.setattr(GT, 'OUT', str(out))
    assert GT.main(['--check']) == 0
    assert 'is current' in capsys.readouterr().out


def test_f7_gen_ui_treats_a_crlf_checkout_as_current(monkeypatch, tmp_path, capsys):
    out = tmp_path / 'tokens.ts'
    out.write_bytes(b'export const X = 1;\r\n')
    monkeypatch.setattr(GU, 'outputs', lambda: ({str(out): 'export const X = 1;\n'}, []))
    assert GU.main(['gen_ui.py', '--check']) == 0
