"""fyq1237 (C-05): an adapter error that echoes a registered home never reaches the snapshot.

`resources.call_snapshot` stored `_adapter_error(e)` in `why_not`, scrubbed by shape
only, so a home path that is not in the `C:/Users/<name>` shape (here
`D:/srv/accounts/x`, a home the caller's own account declares) was written raw. The
registry lane (`_probe_reason`) scrubs with the bound homes; the snapshot sites must too.
"""

import os

from archeus.core import ports
from archeus.core.application import calls, resources
from archeus.harnesses.fake import FakeCaller
from v1.integration.test_routing import Rig
from v1.integration.test_t144_leak_sweep import HomeCaller

# absolute on this system: an account's home_ref is stored through abspath
HOME = ('D:' if os.name == 'nt' else '') + '/srv/accounts/x'


class Boom(FakeCaller):
    def __init__(self):
        super().__init__('boom')

    def default_account(self):
        raise ValueError('login failed under ' + HOME)


def test_a_snapshot_error_is_scrubbed_with_the_bound_homes(db):
    r = Rig(db)
    ok = HomeCaller(HOME)
    r.do(calls.decide_provider_terms, who=r.user, harness_id=ok.id, headless='permitted')
    with db.read() as conn:
        _req, snap, _ = resources.call_snapshot(
            conn, callers=[Boom(), ok], feed=r.feed, preference=ports.OwnCallPreference(),
            purpose='brain', schema=None, project_id=None, min_tier=None)
    boom = [a for a in snap['accounts'] if a['harness'] == 'boom']
    assert boom and boom[0]['why_not'] and HOME not in boom[0]['why_not']
    assert 'ValueError' in boom[0]['why_not']
