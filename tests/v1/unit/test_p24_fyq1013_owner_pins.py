"""OWNER pins from triage fyq1013 (Qwen T-2552 F1). Strict xfail: a finding not yet fixed.

OWNER: an empty api_key drops ANTHROPIC_AUTH_TOKEN from provider_env, so a launch inherits an
ambient token from the parent environment and sends it to the profile's base URL.
Recommendation: always emit ANTHROPIC_AUTH_TOKEN (empty means unset to Claude Code) or pop it
in the launcher; this changes the pinned drop-falsy behaviour in test_omniroute.py and
test_gaps8_omniroute_a.py, so the owner decides."""
import pytest

from claude_sessions import config as c


@pytest.mark.xfail(strict=True, reason='OWNER: provider_env drops an empty ANTHROPIC_AUTH_TOKEN, '
                   'so an inherited ambient token reaches a third-party base URL')
def test_a_profile_without_a_key_does_not_leave_an_ambient_token_in_place():
    prof = c.new_profile(id='p', model='m', base_url='http://127.0.0.1:9', api_key='')
    env = c.provider_env(prof)
    assert env.get('ANTHROPIC_AUTH_TOKEN') == ''
