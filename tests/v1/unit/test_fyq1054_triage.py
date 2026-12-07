"""Triage pins for the Qwen review T-2562 (round-52 part 3) and fyq1054.

Red before the fix: the two launcher tests and the two slash tests. The xfail pins are
OWNER items (a fix would change a pinned behaviour or a policy); they must stay strict.
"""

import ast
import json
import pathlib

import pytest

from archeus.core.application import slash
from archeus.core.domain import entities, ids
from archeus.infra.db import rows
from archeus.node import appcontainer_launch as L
from archeus.node import appcontainer_spec as spec

LAUNCH = spec.launch_spec(['claude.exe', '-p'], 'C:/work', {'PATH': 'p'})


class Fake:
    def __init__(self, fail=None, in_job=True):
        self.log, self.fail, self.in_job = [], fail, in_job

    def _hit(self, name):
        self.log.append(name)
        if name == self.fail:
            raise OSError(name + ' failed')

    def create_profile(self, name):
        self._hit('create_profile')
        return 'S-1-15-2-fake', 'root'

    def create_job(self):
        self._hit('create_job')
        return 'job'

    def create_suspended(self, argv, env, cwd, sid):
        self._hit('create_suspended')
        return 'proc'

    def assign(self, job, proc):
        self._hit('assign')

    def is_in_job(self, job, proc):
        self._hit('is_in_job')
        return self.in_job

    def resume(self, proc):
        self._hit('resume')

    def wait(self, proc):
        self._hit('wait')
        return 0

    def terminate(self, proc):
        self._hit('terminate')

    def close_job(self, job):
        self._hit('close_job')

    def delete_profile(self, name):
        self._hit('delete_profile')


def test_a_truthy_non_bool_membership_answer_never_resumes():
    fb = Fake(in_job=1)
    with pytest.raises(L.LaunchError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'resume' not in fb.log


def test_a_failed_job_close_still_deletes_the_profile():
    fb = Fake(fail='close_job')
    with pytest.raises(OSError):
        L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert fb.log[-2:] == ['close_job', 'delete_profile']


@pytest.mark.xfail(strict=True, reason='OWNER: the launcher never closes the child process '
                   'handle; FULL_OK in test_appcontainer_launch.py pins the call log without '
                   'it. Rec: add close_process to the bindings contract and to that pin')
def test_the_child_process_handle_is_closed():
    fb = Fake()
    fb.close_process = lambda proc: fb._hit('close_process')
    L.AppContainerLauncher(fb).run(LAUNCH, 'probe')
    assert 'close_process' in fb.log


def test_by_name_resolves_the_name_in_any_case():
    assert slash.by_name('HELP') is slash.by_name('help')


def test_the_registry_invariant_is_not_an_assert():
    tree = ast.parse(pathlib.Path(slash.__file__).read_text(encoding='utf-8'))
    assert not [n for n in tree.body if isinstance(n, ast.Assert)]


def _mission_record(**over):
    body = {'id': ids.new_id('mission'), 'workspace_id': ids.GLOBAL_WORKSPACE,
            'title': 't', 'objective': 'o'}
    body.update(over)
    record = {'body': json.dumps(body), 'version': 1, 'created_at': '2026-11-17T10:00:00.000Z',
              'updated_at': '2026-11-17T10:00:00.000Z', 'created_by': 'x', 'updated_by': 'x'}
    return record


@pytest.mark.xfail(strict=True, reason='OWNER: Q109 read half. Owner answer 109 says coerce a '
                   'stored falsy scalar to no criteria; test_r52_rows_decode_1 pins that a '
                   'shape the constructor refuses never decodes silently. Rec: owner rules, '
                   'then update that pin')
def test_a_stored_falsy_scalar_reads_as_no_criteria():
    mission = rows.decode(entities.Mission, _mission_record(success_criteria=0))
    assert mission.success_criteria == ()
