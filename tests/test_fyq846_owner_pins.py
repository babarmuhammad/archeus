"""Strict xfail pins for the T-9324/T-9326 findings that conflict with a pinned
test or need an owner ruling. Each asserts the behaviour the review asks for;
it is expected to fail today, and it turns red (XPASS strict) the day the
ruling is made and the code changes, so the pin is removed then."""

import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


def test_web_api_helper_rejects_a_failed_status():
    src = _read('claude_sessions', 'web', 'app.js')
    head = src[src.index('const api=('): src.index('const post=')]
    assert 'r.ok' in head


@pytest.mark.xfail(strict=True, reason='owner: test_stream_parse_gaps Q173 pins that a dropped frame advances the cursor')
def test_a_dropped_stream_frame_does_not_advance_the_reconnect_cursor():
    src = _read('clients', 'app', 'src', 'api', 'stream.ts')
    branch = src[src.index('if (f.event === DROPPED) {'): src.index('if (f.event !== \'shutdown\')')]
    assert 'last = f.id' not in branch


@pytest.mark.xfail(strict=True, reason='owner: test_transport_sender_gaps pins an OK non-JSON body as network')
def test_an_ok_reply_with_an_unparseable_body_is_not_a_network_failure():
    src = _read('clients', 'app', 'src', 'api', 'transport.ts')
    assert "if (r.ok || (method === 'POST' && r.status >= 500)) throw new CoreError(0, 'network'" not in src
