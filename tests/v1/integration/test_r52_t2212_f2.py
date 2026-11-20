"""R52 T-2212 F2 (owner question 140): the step-up PIN check runs on the HTTP thread,
never in the single writer. A wrong-PIN loop from a paired client then cannot stall
the writer behind 200 000 PBKDF2 rounds per device.
"""

import hashlib
import threading

import pytest

from v1.integration.test_gaps3_core_application_authorization_b import _paired, _waiting_plan_approval
from v1.integration.test_policy import Rig


@pytest.fixture
def rig(db):
    return Rig(db)


@pytest.mark.xfail(strict=True, reason="owner question 140: pin_matches runs the PBKDF2 inside the writer thread")
def test_f2_the_pin_kdf_does_not_run_on_the_writer_thread(rig, monkeypatch):
    mid, a = _waiting_plan_approval(rig)
    who, _dev = _paired(rig, name='phone', token_hash='b' * 64, pin='123456')
    threads = []
    real = hashlib.pbkdf2_hmac

    def spy(*args, **kw):
        threads.append(threading.current_thread().name)
        return real(*args, **kw)

    monkeypatch.setattr(hashlib, 'pbkdf2_hmac', spy)
    rig.decide(a, who=who, step_up='123456')
    assert threads, 'the paired device was never checked'
    assert 'archeus-writer' not in threads, threads
