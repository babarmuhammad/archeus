"""T-1833 · gap probes for claude_sessions/notify.py: text that must survive the
toast XML and the PowerShell here-string, the macOS and notify-send argv, the
settings switch read through the real loader, a spawn failure that is not an
OSError, and the never-raises promise of send().

Source leaned on: notify.py:39-46 (enabled), 49-72 (_ps_toast: escape, the
single-quoted here-string, the argv), 75-91 (command: Windows, darwin esc,
notify-send), 94-106 (send), 109-117 (job_finished); config.py:428-445
(load_settings reads the raw value, no coercion), config.py:121 (settings_file).

Tests pinned elsewhere are not repeated: tests/test_gaps9_notify_a.py covers the
closer line, the suite switch, the settings load failure, markup escape for < > &,
the Windows hidden flag, None and int stringified (on purpose), the AppleScript
backslash-quote, notify-send separate argv items, DEVNULL, an OSError spawn, the
threshold and the blank detail.

Every spawn is a recorder on notify.subprocess.Popen. shutil.which, proc.WINDOWS
and sys.platform are set per test. The settings file lives under tmp_path. No real
notifier runs and no socket opens.
"""

import sys
import xml.etree.ElementTree as ET

import pytest

from claude_sessions import config, notify, proc


@pytest.fixture
def spawned(monkeypatch, tmp_path):
    monkeypatch.delenv('ARCHEUS_NO_NOTIFY', raising=False)
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(proc, 'WINDOWS', True)
    calls = []
    monkeypatch.setattr(notify.subprocess, 'Popen',
                        lambda argv, **kw: calls.append((argv, kw)))
    return calls


def _script(title, message=''):
    return notify.command(title, message)[-1]


def _body(script):
    """The XML between the here-string markers, exactly as PowerShell reads it."""
    return script.split("@'\n", 1)[1].rsplit("\n'@", 1)[0]


def _texts(script):
    root = ET.fromstring(_body(script))
    return [t.text for t in root.iter('text')]


# ── text inside the toast XML ────────────────────────────────

def test_a_single_quote_is_escaped_so_it_cannot_end_the_here_string(spawned):
    """notify.py:58 maps ' to &apos;, and notify.py:61 applies it to both fields.
    Without that, a quote in a project name could close the literal here-string
    at notify.py:66."""
    script = _script("it's 'x'@ done", "ok'@")
    assert "'" not in _body(script)
    assert _texts(script) == ["it's 'x'@ done", "ok'@"]


def test_markup_and_double_quotes_round_trip_through_a_real_xml_parser(spawned):
    """notify.py:61 escapes &, < and > (saxutils default), so ]]> and <![CDATA[
    stay text. A double quote is legal in element text and is left alone.
    Round-trip through ElementTree proves the document is still well formed."""
    title = 'He said "hi" & <![CDATA[x]]> ]]>'
    message = '<text id="9">&amp;</text>'
    assert _texts(_script(title, message)) == [title, message]


def test_powershell_metacharacters_stay_inside_the_literal_here_string(spawned):
    """notify.py:66 uses @'...'@, a single-quoted here-string: $(), backtick, ; and
    braces are not expanded. Each payload must sit between the markers and nowhere
    in the code around them (notify.py:63-70)."""
    payload = '$(Remove-Item -Recurse C:\\x) `n ; { }'
    script = _script('t', payload)
    start = script.index("@'\n") + len("@'\n")
    end = script.index("\n'@")
    assert start < script.index(payload) < end
    assert payload not in script[:start]
    assert payload not in script[end:]


def test_a_newline_in_the_message_stays_inside_its_text_element(spawned):
    """notify.py:66 puts the XML on its own lines inside the here-string. A message
    newline must land in the message text node, not split the document."""
    message = 'line one\nline two\n\nline four'
    assert _texts(_script('Build', message)) == ['Build', message]


def test_a_very_long_message_is_passed_whole_and_still_spawns(spawned):
    """notify.py has no length cap, so a long detail reaches the toast untouched.
    The truncation (main.py:103 uses failed[:120]) lives in the callers. Whether
    Windows drops an over-long toast is outside what a fake can show."""
    long_text = 'x' * 5000
    assert notify.send('Build', long_text) is True
    assert _texts(spawned[0][0][-1])[1] == long_text


# ── argv shape ───────────────────────────────────────────────

def test_send_hands_the_backend_a_list_and_never_asks_for_a_shell(spawned, monkeypatch):
    """notify.py:102 passes the argv as a list with no shell= keyword, so a title
    holding ; $(...) or quotes is data, not a command line. Checked for both argv
    builders."""
    notify.send('a; rm -rf x', '$(id) "q"')
    argv, kw = spawned[0]
    assert isinstance(argv, list)
    assert 'shell' not in kw

    import shutil
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(sys, 'platform', 'linux')
    monkeypatch.setattr(shutil, 'which', lambda n: '/usr/bin/notify-send')
    notify.send('a; rm -rf x', '$(id) "q"')
    argv, kw = spawned[1]
    assert isinstance(argv, list)
    assert 'shell' not in kw


def test_a_spawn_failure_that_is_not_an_os_error_is_still_false(spawned, monkeypatch):
    """notify.py:101-106 catches Exception, not just OSError. A ValueError from
    Popen (for example an embedded NUL in an argument) must return False."""
    def bad(argv, **kw):
        raise ValueError('embedded null byte')
    monkeypatch.setattr(notify.subprocess, 'Popen', bad)
    assert notify.send('t', 'm') is False


# ── the switches ─────────────────────────────────────────────

def test_an_empty_suite_switch_does_not_disable_notifications(spawned, monkeypatch):
    """notify.py:40 tests truthiness, so ARCHEUS_NO_NOTIFY= (empty) is not a switch."""
    monkeypatch.setenv('ARCHEUS_NO_NOTIFY', '')
    assert notify.enabled() is True


@pytest.mark.parametrize('value', [None, 0, False])
def test_settings_values_that_mean_off_turn_it_off_through_the_real_loader(
        spawned, tmp_path, value):
    """Written to the file and read by the real load_settings: the raw JSON value
    reaches notify.py:44 with no coercion, and bool() of a falsy value is off."""
    import json
    (tmp_path / 'archeus.json').write_text(json.dumps({'notifications': value}), encoding='utf-8')
    assert notify.enabled() is False
    assert notify.job_finished('Build', 'done', 90) is False
    assert spawned == []


# ── job_finished detail ──────────────────────────────────────

def test_a_none_detail_gets_the_default_line_not_the_word_none(spawned):
    """notify.py:116-117 use `detail or default`, so None takes the default, the
    same as ''."""
    notify.job_finished('Build', 'error', 30, None)
    notify.job_finished('Build', 'done', 30, None)
    assert _texts(spawned[0][0][-1]) == ['Build — failed', 'See the job banner for the error.']
    assert _texts(spawned[1][0][-1]) == ['Build — done', 'Finished in 30s.']


# ── defects ──────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: notify.py:44 bool() on the raw settings value, so the '
                          'string "false" from a hand-edited archeus.json leaves toasts on')
def test_the_string_false_in_the_settings_file_turns_it_off(spawned, tmp_path):
    """notify.py:44 applies bool() to the raw value. The string "false" is truthy,
    so a hand-edited archeus.json with "notifications": "false" keeps toasts on."""
    import json
    (tmp_path / 'archeus.json').write_text(json.dumps({'notifications': 'false'}), encoding='utf-8')
    assert notify.enabled() is False


@pytest.mark.xfail(strict=True, raises=ET.ParseError,
                   reason='defect: notify.py:58-61 escape() does not drop XML-invalid control '
                          'characters, so LoadXml rejects the whole toast (notify.py:66)')
def test_a_control_character_in_the_title_does_not_drop_the_whole_toast(spawned):
    _texts(_script('Build\x07 done', 'ok'))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: notify.py:90 notify-send gets no "--" before the title and '
                          'message, so a title such as --urgency=critical is read as an option')
def test_a_leading_dash_in_the_title_is_not_read_as_a_notify_send_option(monkeypatch):
    import shutil
    monkeypatch.delenv('ARCHEUS_NO_NOTIFY', raising=False)
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(sys, 'platform', 'linux')
    monkeypatch.setattr(shutil, 'which', lambda n: '/usr/bin/notify-send')
    argv = notify.command('--urgency=critical', 'done')
    assert '--' in argv


class _Unprintable:
    def __str__(self):
        raise RuntimeError('no text for this object')


@pytest.mark.xfail(strict=True, raises=RuntimeError,
                   reason='defect: notify.py:98 command() runs outside the try at notify.py:101, '
                          'so a title whose str() raises escapes send(), which promises never to raise')
def test_a_title_that_cannot_be_turned_into_text_does_not_escape_send(spawned):
    assert notify.send(_Unprintable(), 'm') is False
