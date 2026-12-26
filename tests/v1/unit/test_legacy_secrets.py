"""What a snapshot may keep of one old file (P22-H step H2). Every key here is
built at run time and made up."""

import json
import tracemalloc

import pytest

from archeus.legacy import secrets

TOKEN = 'ghp_' + 'fake0' * 6
PLAIN = 'made-up-' + 'value' * 3            # a secret no pattern knows: only its field name says so
BEARER = 'Bearer ' + 'fake1' * 5
PEM = '\n'.join(['-' * 5 + 'BEGIN PRIVATE KEY' + '-' * 5, 'FAKE' * 16, 'FAKE' * 16,
                 '-' * 5 + 'END PRIVATE KEY' + '-' * 5])


def cleaned(value, **kw):
    data = value.encode() if isinstance(value, str) else json.dumps(value).encode()
    out, where, reason = secrets.clean(data, **kw)
    assert reason is None, reason
    return out.decode(), where


def test_text_with_no_secret_stays_byte_for_byte():
    for data in (b'\xef\xbb\xbfa lesson\r\n', b'{ "a" :1,\r\n "b":"\\u00e9 plain"}\n', b''):
        assert secrets.clean(data, settings=False) == (data, [], None)


def test_the_old_settings_lose_their_secret_fields_by_name():
    value = {'theme': 'x', 'provider_api_key': PLAIN, 'otel_headers': 'h=' + PLAIN,
             'providers': [{'id': 'p', 'api_key': PLAIN, 'gateway_target_api_key': PLAIN}],
             '_unknown': {'omniroute_api_key': PLAIN}, 'api_key': ''}
    out, where = cleaned(value, settings=True)
    assert PLAIN not in out
    assert json.loads(out)['theme'] == 'x' and json.loads(out)['api_key'] == ''
    assert where == [{'field': f} for f in (
        'provider_api_key', 'otel_headers', 'providers[0].api_key',
        'providers[0].gateway_target_api_key', '_unknown.omniroute_api_key')]


def test_only_the_secret_bytes_of_a_json_file_are_rewritten():
    text = '{ "n" : 1.50,\r\n  "note":"%s",\r\n "k": "\\u00e9" }\r\n' % TOKEN
    out, where = cleaned(text, settings=False)
    assert out == text.replace(TOKEN, '[redacted]')
    assert where == [{'field': 'note'}]


@pytest.mark.parametrize('spelled', (
    '{"a": ["\\u0067hp_%s"]}' % TOKEN[4:],                      # escaped in JSON
    '{"a": ["%s\\n%s"]}' % (TOKEN[:12], TOKEN[12:]),            # split over two lines
    '{"%s": 1}' % TOKEN,                                        # a key, not a value
    json.dumps({'a': [PEM]}),
    json.dumps({'env': {'AUTH_TOKEN': PLAIN}}),
    json.dumps([BEARER]),
))
def test_a_secret_in_parsed_json_is_found_however_it_is_spelled(spelled):
    out, where = cleaned(spelled, settings=False)
    parsed = json.dumps(json.loads(out))
    for piece in (TOKEN[:12], TOKEN[12:], PLAIN, 'fake1fake1', 'FAKEFAKE'):
        assert piece not in parsed
    assert where and TOKEN not in json.dumps(where)


@pytest.mark.parametrize('text', (
    'one\ntoken is %s here\n' % TOKEN, '# plan\n%s\n%s\n' % (TOKEN[:12], TOKEN[12:]),
    'x\n%s\ny\n' % PEM, 'password=%s\n' % PLAIN, 'Authorization: %s\n' % BEARER,
))
def test_a_secret_in_plain_text_is_cut_and_its_line_said(text):
    out, where = cleaned(text, settings=False)
    for piece in (TOKEN[12:], PLAIN, 'fake1fake1', 'FAKEFAKE'):
        assert piece not in out
    assert where and all(set(w) == {'line'} for w in where)
    assert '[redacted]' in out.split('\n')[where[0]['line'] - 1]


@pytest.mark.parametrize('data,settings,word', (
    (b'\xff\xfe\x00k', False, 'text'),
    ('ab\0cd'.encode('utf-16-le'), False, 'text'),
    (b'{not json', True, 'parse'),
    (b'{"api_key": "a", "api_key": "b"}', True, 'twice'),
    (('[' * 100000).encode(), True, 'parse'),
    (('{broken "a": "\\u0067hp_%s"' % TOKEN[4:]).encode(), False, 'escape'),
), ids=('not-utf8', 'utf16', 'settings-broken', 'twice', 'deep', 'escaped-in-broken'))
def test_what_cannot_be_told_apart_is_not_kept(data, settings, word):
    out, where, reason = secrets.clean(data, settings=settings, name='x.json')
    assert (out, where) == (None, [])
    assert word in reason


def test_pieces_are_the_exact_bytes_of_the_stored_file():
    one = '{ "name":"a", "type" : "module" }'
    lesson = '{"type":"lesson","name":"\\u00e9"}'
    rel = '["a",  "uses", 1.50]'
    data = ('\ufeff{"schema_version": 3, "entities": [%s,\r\n %s], "relations":[%s]}'
            % (one, lesson, rel)).encode()
    assert secrets.pieces('memory-graph', data) == (None, [
        ('entity', 'entities[0]', one.encode()), ('lesson', 'entities[1]', lesson.encode()),
        ('relation', 'relations[0]', rel.encode())])
    entry = '{"session_id": "s",  "files": []}'
    assert secrets.pieces('worklog', ('[%s]' % entry).encode()) == (
        None, [('worklog-entry', '[0]', entry.encode())])
    assert secrets.pieces('plan', data) == (None, [])
    assert secrets.pieces('memory-graph', b'{"entities": [') == ('corrupt', [])
    assert secrets.pieces('worklog', b'{}') == ('corrupt', [])
    assert secrets.pieces('memory-graph', b'{"schema_version": 4, "entities": []}') == ('newer', [])


@pytest.mark.parametrize('settings', (False, True))
def test_whatever_stands_under_a_secret_name_is_masked_numbers_too(settings):
    value = {'password': 12345678, 'token': 998877665544, 'secret': {'a': [1.5, 'x y', None, True]},
             'pin': 4321, 'api_key': [7], 'max_tokens': 5000, 'tokens_in': 12, 'spin': 2,
             'secret_flag': None}
    out, where = cleaned(value, settings=settings)
    got = json.loads(out)
    for piece in ('12345678', '998877665544', '4321', '1.5', 'x y'):
        assert piece not in out
    assert got['password'] == got['token'] == got['pin'] == secrets.MASK
    assert (got['max_tokens'], got['tokens_in'], got['spin']) == (5000, 12, 2)
    assert got['secret']['a'][2:] == [None, True]
    assert {'field': 'password'} in where


HALF = 'fake2' * 3
BROKEN = {
    '\\n': '{"a":"%s\\n%s"}\n{"b":1}\n' % (TOKEN[:12], TOKEN[12:]),       # split over two lines
    '\\t': '{broken "a": "password=\\t%s"' % PLAIN,
    '\\r': '{broken "a": "password=\\r\\n%s"' % PLAIN,
    '\\/': '{broken "a": "Bearer abcd\\/%s"' % HALF,
    '\\"': '{broken "a": "run --token \\"%s\\""' % PLAIN,
}


@pytest.mark.parametrize('escape', BROKEN, ids=('n', 't', 'r', 'slash', 'quote'))
def test_a_secret_that_shows_only_when_a_broken_file_is_decoded_is_not_kept(escape):
    out, _where, reason = secrets.clean(BROKEN[escape].encode(), settings=False, name='x.jsonl')
    assert out is None, out
    assert 'escape' in reason


def test_a_broken_file_with_escapes_and_no_hidden_secret_is_kept():
    data = b'{broken "a": "one\\ntwo \\"q\\" a\\/b c:\\\\new\\\\t"'
    assert secrets.clean(data, settings=False, name='x.json') == (data, [], None)


def test_scanning_non_ascii_text_does_not_cost_memory_per_character_in_python_ints():
    text = 'a line of plain made up notes – with one dash\n' * 4000
    tracemalloc.start()
    try:
        assert secrets.clean(text.encode(), settings=False)[1] == []
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 45 * len(text), '%d bytes a character' % (peak // len(text))


@pytest.mark.parametrize('settings', (False, True))
def test_text_that_is_not_utf8_and_names_no_secret_is_kept_byte_for_byte(settings):
    plain = b'{"note": "caff\xe8"}' if settings else b'caff\xe8 \x92quoted\x92\r\n'
    assert secrets.clean(plain, settings=settings) == (plain, [], None)
    assert secrets.encoding(plain) == 'latin-1' and secrets.encoding(b'plain') == 'utf-8'


@pytest.mark.parametrize('data', (
    b'password=fake\x85TAILTAIL9\n',                    # latin-1 reads 0x85 as a line end
    b'password=fake\xa0TAILTAIL9\n',                    # and 0xA0 as a space
    b'caff\xe8\npassword=fake\xc3\xa0TAILTAIL9\n',      # UTF-8 with one bad byte elsewhere
    b'caff\xe8\npassword\xef\xbc\x9dTAILTAIL9\n',       # a full-width equals sign
    b'caff\xe8\n\xef\xbd\x90assword\xef\xbc\x9dTAILTAIL9\n',        # and a full-width name
    b'caff\xe8 ' + TOKEN.encode(),
), ids=('nel', 'nbsp', 'mixed', 'wide-sign', 'wide-name', 'token'))
def test_a_secret_named_in_text_that_is_not_utf8_leaves_the_file_uncopied(data):
    out, where, reason = secrets.clean(data, settings=False)
    assert (out, where) == (None, [])
    assert 'not UTF-8' in reason and 'secret' in reason


def test_the_records_of_a_store_that_is_not_utf8_are_its_own_bytes():
    record = b'{"name":"caff\xe8"}'
    assert secrets.pieces('memory-graph', b'{"entities":[%s]}' % record) == (
        None, [('entity', 'entities[0]', record)])


@pytest.mark.parametrize('text', (
    'print("Password:\\nEnter it")\n', 'open C:\\new\\token=abc\n', '- see `Bearer\\tabcdefghij`\n',
), ids=('print', 'path', 'markdown'))
def test_a_backslash_in_an_ordinary_text_file_is_not_an_escape(text):
    out, _where, reason = secrets.clean(text.encode(), settings=False, name='notes/a.md')
    assert reason is None and out is not None


def test_json_lines_are_known_by_their_first_line_whatever_their_name():
    data = BROKEN['\\n'].encode()
    out, _where, reason = secrets.clean(data, settings=False, name='memory/hits.log')
    assert out is None and 'escape' in reason


def test_broken_json_is_known_by_its_first_sign_whatever_its_name():
    broken = '{\n  "content": "password:\\nfake-value-1",\n'
    out, _where, reason = secrets.clean(broken.encode(), settings=False, name='notes/a.txt')
    assert out is None and 'escape' in reason
