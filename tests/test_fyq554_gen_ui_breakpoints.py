"""fyq554: tokens_problems reports a non-integer breakpoint before render_css formats it with %d."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(TOOLS))


def _load_gen_ui():
    spec = importlib.util.spec_from_file_location('gen_ui', TOOLS / 'gen_ui.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen_ui = _load_gen_ui()


def _tokens():
    return json.loads((ROOT / 'clients' / 'app' / 'tokens' / 'tokens.json').read_text(encoding='utf-8'))


def test_gen_ui_reports_a_string_breakpoint():
    t = _tokens()
    t['breakpoints']['tablet'] = '600'
    assert any('breakpoints' in line and 'tablet' in line for line in gen_ui.tokens_problems(t))
