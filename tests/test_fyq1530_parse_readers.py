"""fyq1530 (follow-up of fyq1526): the two other readers of a serialised memory
graph parse a padded BOM-less UTF-16 file from the reading that parses, as
jsonstore.load does; and the web GUI names an account the disk sweep skipped."""
import json
import pathlib
import re

from claude_sessions import gui_api

APP_JS = pathlib.Path(__file__).resolve().parents[1] / 'claude_sessions' / 'web' / 'app.js'


def test_graph_shape_reads_a_padded_bomless_utf16_graph():
    # as in fyq1526: in BE the pad '䄀' is the bytes 41 00 inside a JSON string, but
    # read as LE those pairs are 200 ASCII 'A', so the LE reading scores best and does not parse
    obj = {'entities': [{'name': 'x'}], 'relations': [], 'lessons': [], 'p': '䄀' * 200}
    raw = json.dumps(obj, ensure_ascii=False).encode('utf-16-be')
    text = raw.decode('utf-8', 'surrogateescape')
    assert gui_api._graph_obj(text)['entities'] == [{'name': 'x'}]


def test_gc_run_names_a_skipped_account():
    src = APP_JS.read_text(encoding='utf-8')
    body = re.search(r'async function gcRun\(apply\)\{(.*?)\n\}', src, re.S).group(1)
    assert 'a.skipped' in body and 'a.file' in body


def test_gc_apply_writes_its_result_after_the_redraw():
    # Codex delta51 #2: drawPage rebuilds #gcOut empty, so a result written before it vanished
    src = APP_JS.read_text(encoding='utf-8')
    body = re.search(r'async function gcRun\(apply\)\{(.*?)\n\}', src, re.S).group(1)
    branch = body[body.index('if(apply)'):]
    branch = branch[:branch.index('return;')]
    assert "await drawPage('client')" in branch
    assert branch.index("await drawPage('client')") < branch.index('deleted ')
