"""fyq794 T-2521 F3: a zero-width character inside a key marker. Owner pin: the red-team
probes say no regex sees it on purpose (tests/v1/unit/test_redact_red_team.py XFAIL_OBFUSCATION),
so this stays a strict xfail until the owner rules otherwise."""
import pytest

from archeus.core.redact import last_mark, redact

OWNER = pytest.mark.xfail(strict=True, reason='owner pin: deliberate obfuscation, see '
                          'test_redact_red_team.py XFAIL_OBFUSCATION')


@OWNER
def test_zero_width_space_inside_a_dash_run_does_not_hide_the_begin_marker():
    assert last_mark('-\u200b-\u200b-\u200b-\u200bBEGIN RSA PRIVATE KEY-----') == 'BEGIN'


@OWNER
def test_zero_width_space_inside_a_marker_does_not_leak_the_key_body():
    text = '-\u200b-\u200b-\u200b-\u200bBEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEAsecretbody\n'
    assert 'MIIEpAIBAAKCAQEAsecretbody' not in redact(text)
