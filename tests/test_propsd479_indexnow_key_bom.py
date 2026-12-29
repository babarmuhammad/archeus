"""T-3326 (review item 10, `.collab/QWEN-REVIEW-T-9469-qwen.md`): the BOM half
of "one of them is a file that is there".

`key_is_served` (tools/indexnow.py:71-76) answers its one question per host with
`_get(...).strip() == KEY`. `_get` decodes bytes with `r.read().decode('utf-8',
'replace')` (tools/indexnow.py:44-47) — a decode that KEEPS a UTF-8 BOM as
U+FEFF rather than removing it — and `str.strip()` removes only whitespace
(`'\ufeff'.isspace()` is False). So a key file saved or re-uploaded by an editor
or FTP client that writes a UTF-8 BOM serves `'\ufeff' + KEY`, the `==` fails,
and `key_is_served` answers False for a file the IndexNow endpoint itself
accepts (a conforming reader of a UTF-8 text file drops the BOM). `main` then
takes the refusal branch (tools/indexnow.py:104-108) — "the key is not readable
on this host; deploy it before submitting", `bad += 1`, `continue` — so the host
is SILENTLY dropped from submission; the only signal is one printed line in a
manual run.

RED on the unfixed source: probe 1 (`test_a_key_file_saved_with_a_bom_is_still_
the_key`), probe 2 (`test_a_bommed_key_file_does_not_take_the_host_out_of_the_
index`) and the third row of probe 5 (`'\ufeff' + KEY`, BOM without newline).
Probes 3 and 4 are green before and after: they pin that the fix does not
overreach (a BOM'd WRONG value is still refused) and that the four-shaped return
contract stays exactly as `tests/test_gaps19_indexnow.py:69-84` pins it.

Every network read goes through a patched `_get` and `submit` is patched in
every test that can reach it — including probe 2, whose between-host pause is
already neutralised by `_record_submits` via `monkeypatch.setattr(ix.time,
'sleep', sleeps.append)`. No socket, no sleep, no subprocess.
"""
import importlib.util
import io
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('indexnow', ROOT / 'tools' / 'indexnow.py')
ix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ix)


def _sitemap(host):
    return ('<urlset><url><loc>https://%s/a</loc></url>'
            '<url><loc>https://%s/b</loc></url></urlset>' % (host, host))


def _http_error(code, body=b''):
    return urllib.error.HTTPError('https://x', code, 'err', {}, io.BytesIO(body))


def _fake_get(unserved=(), bombed=()):
    def get(url):
        if url.endswith('.txt'):
            host = url.split('/')[2]
            if host in unserved:
                raise _http_error(404)
            if host in bombed:
                return '\ufeff' + ix.KEY
            return ix.KEY
        return _sitemap(url.split('/')[2])
    return get


def _record_submits(monkeypatch, plan=None):
    calls, sleeps = [], []
    plan = {k: list(v) for k, v in (plan or {}).items()}

    def submit(host, urls):
        calls.append((host, urls))
        step = plan.get(host, []).pop(0) if plan.get(host) else 'ok'
        if isinstance(step, int):
            raise _http_error(step, b'bad')
        return 202, 'ok'

    monkeypatch.setattr(ix, 'submit', submit)
    monkeypatch.setattr(ix.time, 'sleep', sleeps.append)
    return calls, sleeps


# --- probe 1: THE probe. RED today: .strip() leaves '\ufeff' + KEY, == fails.


def test_a_key_file_saved_with_a_bom_is_still_the_key(monkeypatch):
    monkeypatch.setattr(ix, '_get', lambda url: '\ufeff' + ix.KEY + '\n')
    assert ix.key_is_served('h') is True


# --- probe 2: the blast radius, through main. RED today: the run prints
# 'key served: False' plus 'the key is not readable on this host', submits
# nothing and exits 1 (compare test_unserved_key_skips_only_that_host,
# tests/test_gaps19_indexnow.py:95-102).


def test_a_bommed_key_file_does_not_take_the_host_out_of_the_index(monkeypatch, capsys):
    monkeypatch.setattr(ix, '_get', _fake_get(bombed=set(ix.HOSTS)))
    calls, _ = _record_submits(monkeypatch)
    assert ix.main(['--submit']) == 0
    assert [host for host, _ in calls] == list(ix.HOSTS)
    out = capsys.readouterr().out
    assert out.count('key served: True') == len(ix.HOSTS)
    assert 'the key is not readable on this host' not in out


# --- probe 3: the must-not-overreach pin (green today and after): a BOM'd
# WRONG value stays refused; guards against loosening == to a containment test.


def test_a_bommed_key_that_is_the_wrong_value_is_still_refused(monkeypatch):
    monkeypatch.setattr(ix, '_get', lambda url: '\ufeff' + ix.KEY[:-1] + '\n')
    assert ix.key_is_served('h') is False


# --- probe 4: GREEN control, the four rows of tests/test_gaps19_indexnow.py:69-84
# restated here so this card cannot be accused of changing the failure contract.


def test_the_four_answers_the_suite_already_pins_are_unchanged(monkeypatch):
    bodies = {'ok': ix.KEY + '\n', 'other': 'nope'}
    monkeypatch.setattr(ix, '_get', lambda url: bodies['ok'])
    assert ix.key_is_served('h') is True
    monkeypatch.setattr(ix, '_get', lambda url: bodies['other'])
    assert ix.key_is_served('h') is False

    def miss(url):
        raise _http_error(404)
    monkeypatch.setattr(ix, '_get', miss)
    assert ix.key_is_served('h') == 'HTTP 404'

    def boom(url):
        raise OSError('boom')
    monkeypatch.setattr(ix, '_get', boom)
    assert ix.key_is_served('h') == 'boom'


# --- probe 5: GREEN control for the kept strip(); the third row (BOM, no
# newline) is the second RED row.


def test_whitespace_around_the_key_is_still_tolerated(monkeypatch):
    monkeypatch.setattr(ix, '_get', lambda url: '  ' + ix.KEY + '  ')
    assert ix.key_is_served('h') is True
    monkeypatch.setattr(ix, '_get', lambda url: ix.KEY + '\r\n')
    assert ix.key_is_served('h') is True
    monkeypatch.setattr(ix, '_get', lambda url: '\ufeff' + ix.KEY)
    assert ix.key_is_served('h') is True
