"""One execution's journal is read by name, not by reading every journal in the ledger
(triage r54 T-9051 #4)."""
import builtins
import os

from archeus.node import mxc_ledger as L

DIGEST = '0' * 64


def test_a_single_journal_lookup_opens_only_that_journal(tmp_path, monkeypatch):
    ledger = L.Ledger(tmp_path)
    for n in range(50):
        ledger.append('exec%d' % n, 'intent', requested_policy_digest=DIGEST,
                      planned=[], applied=[], observed={})
    expected = open(os.path.join(str(tmp_path), 'exec7.jsonl'), 'rb').read()

    opened = []
    real_open = builtins.open

    def counting(file, *args, **kwargs):
        if str(file).endswith('.jsonl'):
            opened.append(os.path.basename(str(file)))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, 'open', counting)
    assert ledger.journal('exec7') == expected
    assert opened == ['exec7.jsonl']


def test_a_journal_that_does_not_exist_is_none(tmp_path):
    assert L.Ledger(tmp_path).journal('nope') is None
