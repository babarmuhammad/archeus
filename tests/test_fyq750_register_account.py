"""SessionService.register asks the adapter for the named account's vocabulary.

Finding fyq750 #351-2. register() stores the adapter's models as facts, so it must
ask for the account it names (as launch, resume and handoff do), not for no account.
"""
from archeus.core.sessions.service import SessionService
from archeus.harnesses.base import AccountRef, Capabilities, ModelInfo


class _Fake:
    id = 'pi'

    def __init__(self):
        self.seen = []

    def discover(self):
        return type('D', (), {'installed': True})()

    def capabilities(self, account=None):
        self.seen.append(account)
        return Capabilities(frozenset({'interactive'}), 'none', models=[ModelInfo('model-b')])


def _service(tmp_path, fake, captured):
    svc = SessionService(None, system=None, adapters=[fake], node=None)
    svc._home = lambda account_id: {'acct-b': 'home-b'}.get(account_id)
    svc._do = lambda command, actor, key=None, **kw: captured.update(kw)
    return svc


def test_register_asks_the_adapter_for_the_named_accounts_vocabulary(tmp_path):
    fake, captured = _Fake(), {}
    _service(tmp_path, fake, captured).register(
        'user_device', harness_id='pi', account_id='acct-b', cwd=str(tmp_path),
        model='model-b', effort='low')
    assert fake.seen == [AccountRef('acct-b', 'home-b')]


def test_register_stores_the_models_the_named_account_offered(tmp_path):
    fake, captured = _Fake(), {}
    _service(tmp_path, fake, captured).register(
        'user_device', harness_id='pi', account_id='acct-b', cwd=str(tmp_path),
        model='model-b', effort='low')
    assert captured['models'] == ['model-b']


def test_register_without_an_account_still_asks_for_none(tmp_path):
    fake, captured = _Fake(), {}
    _service(tmp_path, fake, captured).register(
        'user_device', harness_id='pi', cwd=str(tmp_path), model='model-b', effort='low')
    assert fake.seen == [None]
