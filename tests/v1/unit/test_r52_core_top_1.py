"""R52 probes for the core top-level modules `archeus/core/redact.py` (secret shapes
built from fragments, JSON strings, unterminated keys, huge and Unicode text),
`archeus/core/homes.py` (the home-path scrub and the whole-value path form, Windows
and POSIX, spaces and trailing dots) and `archeus/core/memory_export.py` (the
markdown render of confirmed knowledge). Not probed in this round: metrics.py,
doctor.py, engine.py, runtime.py and calls.py. Pure functions only: no database,
no process, no network, no sleep. Secret-shaped values are built at runtime from
fragments, so no literal secret sits in this file.
"""

import re
from types import SimpleNamespace

import pytest

from archeus.core import homes as H
from archeus.core import memory_export as M
from archeus.core import redact

BEGIN = '-----BEGIN ' + 'PRIVATE KEY-----'
END = '-----END ' + 'PRIVATE KEY-----'


# ── redact: secret shapes ───────────────────────────────────────────────────

@pytest.mark.parametrize('value', [
    'sk-' + 'ant-' + 'x' * 20,
    'hook_' + 'A' * 43,
    'ghp_' + 'B' * 36,
    'AKIA' + 'C' * 16,
    'xox' + 'b-' + '1234-5678-abcd',
])
def test_a_credential_shape_in_plain_text_is_masked_whole(value):
    got = redact.redact('token seen: ' + value + ' end')
    assert value not in got and '[redacted]' in got


def test_a_password_in_a_url_is_masked_and_the_host_is_kept():
    got = redact.redact('clone https://' + 'ada:' + 'hunter2' + 'xyz' + '@git.example.invalid/r')
    assert 'hunter2xyz' not in got and 'git.example.invalid' in got


def test_a_password_assignment_keeps_its_name_and_masks_a_unicode_value():
    got = redact.redact('password=' + 'p\u00e4ssw\u00f6rd' + ' next')
    assert got.startswith('password=') and 'p\u00e4ssw\u00f6rd' not in got


def test_a_docker_uid_gid_pair_is_not_a_password():
    text = 'docker run -u app:app image'
    assert redact.redact(text) == text


def test_an_unterminated_key_masks_to_the_end_of_the_text():
    body = 'QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=\nMDEyMzQ1Njc4OWFiY2RlZmdoaWprbG1ub3A=\n'
    got = redact.redact('before ' + BEGIN + '\n' + body + 'tail words')
    assert 'QUJD' not in got and 'MDEy' not in got and got.startswith('before ')


def test_a_complete_key_masks_its_body_and_keeps_the_text_after_its_end():
    text = BEGIN + '\nQUJDREVG\n' + END + '\nafter the key'
    got = redact.redact(text)
    assert 'QUJDREVG' not in got and got.endswith('after the key')


def test_a_huge_text_with_no_secret_comes_back_unchanged_and_quickly():
    text = 'word ' * 400_000
    assert redact.redact(text) == text


def test_a_json_document_is_redacted_by_value_and_its_shape_is_kept():
    token = 'sk-' + 'ant-' + 'y' * 20
    doc = {'note': 'ok', 'items': [token, 3, None], 'nested': {'password': 'swordfish1'}}
    got = redact.redact_json(doc)
    assert got['items'][1:] == [3, None] and token not in repr(got)
    assert 'swordfish1' not in repr(got)
    assert set(got) == {'note', 'items', 'nested'}


# ── homes: the home-path scrub ─────────────────────────────────────────────

def test_a_posix_home_path_keeps_the_rest_of_the_path():
    assert H.scrub_shape('failed at /home/ada/proj/x.py') == 'failed at its home/proj/x.py'


def test_a_windows_home_path_in_any_case_keeps_the_rest_of_the_path():
    assert H.scrub_shape('at C:\\Users\\Ada\\proj') == 'at its home\\proj'
    assert H.scrub_shape('at c:/users/ada/proj') == 'at its home/proj'


@pytest.mark.xfail(strict=True, reason='archeus/core/homes.py:_SHAPE stops the user name at '
                   'the first space, so the rest of a two-word account name stays in the text')
def test_a_home_name_with_a_space_is_replaced_whole():
    got = H.scrub_shape('at C:\\Users\\Ada Lovelace\\proj')
    assert 'Lovelace' not in got and 'Ada' not in got


def test_a_whole_value_path_is_normalised_across_spellings():
    assert H.norm_path('C:\\Users\\Ada\\') == H.norm_path('c:/users/ada') == 'c:/users/ada'
    assert H.norm_path('file:///C:/Users/Ada') == 'c:/users/ada'
    assert H.norm_path('C:/Users/Ada/../Bob') == 'c:/users/bob'


def test_a_trailing_dot_is_kept_as_part_of_the_name_and_a_relative_path_is_refused():
    assert H.norm_path('C:\\Users\\Ada.') == 'c:/users/ada.'
    assert H.norm_path('relative/dir') is None
    assert H.norm_path('') is None


def test_a_path_with_spaces_in_a_folder_keeps_its_spaces():
    assert H.norm_path('C:\\Program Files\\Archeus') == 'c:/program files/archeus'


# ── memory_export: the markdown render ─────────────────────────────────────

def _homes():
    return SimpleNamespace(_key_rx=None, keys={}, patterns=[re.compile(r'C:/Users/Ada')])


def _item(**kw):
    base = {'id': 'kno_1', 'type': 'DECISION', 'state': 'CONFIRMED', 'purged': False,
            'title': 'Use WAL', 'text': 'Keep the write-ahead log.', 'origin': 'user',
            'observed_at': '2026-05-01T10:00:00Z', 'supersedes_id': None,
            'source_ref': None, 'anchors': []}
    base.update(kw)
    return base


def _project():
    return {'id': 'prj_1', 'name': 'Archeus'}


def test_only_confirmed_unpurged_items_are_written():
    items = [_item(), _item(id='kno_2', state='PROPOSED', title='Draft'),
             _item(id='kno_3', purged=True, title='Gone')]
    text = M.render(_project(), items, _homes())
    assert 'Use WAL' in text and 'Draft' not in text and 'Gone' not in text
    assert 'Confirmed knowledge only: 1 items.' in text


def test_the_render_is_the_same_whatever_order_the_rows_come_in():
    items = [_item(id='kno_2', title='Second'), _item(id='kno_1', title='First')]
    assert M.render(_project(), items, _homes()) == M.render(_project(), items[::-1], _homes())


def test_a_secret_and_a_home_path_in_knowledge_never_reach_the_export():
    token = 'hook_' + 'Z' * 43
    text = M.render(_project(), [_item(text='Token ' + token + ' lives in C:/Users/Ada/x')],
                    _homes())
    assert token not in text and 'C:/Users/Ada' not in text and 'its home' in text


def test_an_export_with_no_confirmed_knowledge_says_so():
    text = M.render(_project(), [_item(state='PROPOSED')], _homes())
    assert '_No confirmed knowledge for this project yet._' in text
