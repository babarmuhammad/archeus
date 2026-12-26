"""T-3411: when an adapter's `capabilities()` raises inside `_account_offers`, the except
arm (resources.py:510-512) must log one WARNING naming the stage and the exception type,
not only stash the text in the account's note. The message itself never reaches the log
(it can carry paths); the account note keeps it as before. Fakes only: no database,
network or clock.
"""

import logging

from archeus.core.application import resources as R


class _BoomAdapter:
    """The adapter of a broken harness: every capabilities() call raises RuntimeError."""

    id = 'h'

    def capabilities(self, ref):
        raise RuntimeError('boom')


def _entry(id_='a', harness='h', home_ref=None):
    return {'id': id_, 'ref': None, 'harness': harness, 'home_ref': home_ref}


def test_account_offers_logs_one_warning_naming_the_stage(caplog):
    """resources.py:510-512: the failing probe leaves exactly one WARNING from this
    module whose text carries the stage name and the exception type, never the message;
    the account note stays exactly as it is today."""
    accounts = [_entry()]
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        R._account_offers(accounts, [_BoomAdapter()], [{'id': 'h', 'installed': True}])
    # the account note is unchanged from today's behaviour (the test proves the fix did
    # not move the text out of the note, only add the log line)
    assert accounts[0]['models'] == []
    assert accounts[0]['models_note'] == 'RuntimeError: boom'
    assert accounts[0]['usage_measures'] == []
    # exactly one WARNING record from this module, naming the stage and the type
    records = [r for r in caplog.records
               if r.name == 'archeus.core' and r.levelno == logging.WARNING]
    assert len(records) == 1, 'expected exactly one WARNING from archeus.core'
    text = records[0].getMessage()
    assert 'account_offers' in text
    assert 'RuntimeError' in text
    assert 'boom' not in text
