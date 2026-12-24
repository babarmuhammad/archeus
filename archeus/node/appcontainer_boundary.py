"""The AppContainer boundary (ADR-0054): the OS facts `Isolation` reads. It has no launch yet,
and nothing builds it.

The profile lives for one process: `AppContainerLaunch` creates and deletes it. Core's side of the
identity is the SID its name derives, and only a leftover the ledger shows as this execution's is
deleted here. Nothing here writes an access list, so a grant holds only if it is already there.

Every native part comes in through the constructor. A missing one refuses, and every error of one
is `IsolationUnavailable`, so a sweep never sees a raw one.
"""
from . import appcontainer_launch, appcontainer_spec, isolation as iso, local, mxc, mxc_ledger
from .isolation import IsolationUnavailable
from .mxc_boundary import CoreHeld
from .pv20_switches import checked, enabled


class _Part:
    def __init__(self, part):
        self._part = iso.UnavailableBoundary() if part is None else part

    def __getattr__(self, name):
        call = getattr(self._part, name)

        def run(*args):
            try:
                return call(*args)
            except IsolationUnavailable:
                raise
            except Exception as err:
                raise IsolationUnavailable(name, str(err)) from err
        return run


class AppContainerBoundary(CoreHeld):
    id = 'appcontainer'

    def __init__(self, *, bindings=None, jobs=None, ledger=None, process_reader=None,
                 watchdog=None, switches=None):
        self.switches = checked(switches)
        self._complete = None not in (bindings, jobs, ledger, process_reader, watchdog)
        self.bindings, self.jobs = _Part(bindings), _Part(jobs)
        self.ledger, self.process_reader, self.watchdog = ledger, process_reader, watchdog

    def available(self):
        return enabled(self.switches, 'native_run', mxc.NATIVE_RUN_ENABLED) is True \
            and self._complete

    def reconcile(self):
        if self.ledger is None or self.process_reader is None:
            return {}
        return local.mxc_reconcile(self.ledger, self.process_reader,
                                   appcontainer_launch.profile_reader(self.bindings.profile_exists))

    # ── the identity ──

    def derive_sid(self, execution_id):
        return self.bindings.derive_sid(iso.validated_profile(execution_id))

    def create_profile(self, execution_id):
        """Makes no OS object: the launch does, and refuses a name already standing."""
        name = iso.validated_profile(execution_id)
        self._require_ended(iso.principal(execution_id).key)
        return {'profile': name, 'sid': self.derive_sid(execution_id), 'created': True,
                'existed': self.bindings.profile_exists(name) is not False, 'package_dir': ''}

    def delete_profile(self, execution_id):
        name = iso.validated_profile(execution_id)
        if self.bindings.profile_exists(name) is False:
            return
        if not self._left_by(iso.principal(execution_id).key, name):
            raise IsolationUnavailable('profile_unowned',
                                       'no journal shows %s as left by this execution' % name)
        self.bindings.delete_profile(name)

    def profile_exists(self, execution_id):
        return self.bindings.profile_exists(iso.validated_profile(execution_id))

    def _left_by(self, key, name):
        """The latest journal owns the profile *name* and records no disposal of it."""
        try:
            generations = self._generations(key)
            if not generations:
                return False
            journal = generations[-1][0]
            records, invalid = mxc_ledger.read_records(self.ledger.journals([journal])[journal],
                                                       journal)
        except OSError as err:
            raise IsolationUnavailable('mxc_ledger', str(err)) from err
        tag = appcontainer_launch._PROFILE_TAG + name
        return (not invalid
                and any(r['op'] == 'ownership' and tag in r['owned'] for r in records)
                and not any(r['op'] == 'disposal' for r in records))

    # ── the grants: read, never written ──

    def grant_established(self, path, sid, access):
        try:
            mxc.scan_grant(path)
        except mxc.MxcUnavailable:
            return False
        return self.jobs.grant_established(path, sid, access)

    def granted_to(self, path, sid):
        return self.jobs.granted_to(path, sid)

    def broad_write_grant(self, path, sid):
        return self.jobs.broad_write_grant(path, sid)

    def capability_grants(self):
        return appcontainer_spec.CAPABILITIES
