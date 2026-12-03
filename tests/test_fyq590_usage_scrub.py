import os
import tempfile

_TMP = tempfile.mkdtemp(prefix='fyq590-')
os.environ['ARCHEUS_HOME'] = os.path.join(_TMP, 'archeus')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_TMP, 'claude')

from archeus.core.application.public import public_event
from archeus.core.homes import Homes

UNREGISTERED = 'C:\\Users\\alice\\.claude'


def test_fyq590_unregistered_profile_in_call_usage_is_not_read_back():
    env = {'type': 'archeus_call.ended', 'payload': {
        'purpose': 'brain', 'outcome': {'state': 'ok'}, 'usage': {'tokens_in': 1, 'note': UNREGISTERED}}}
    payload = public_event(env, Homes())['payload']
    assert 'alice' not in repr(payload).lower()
    assert payload['usage']['tokens_in'] == 1
