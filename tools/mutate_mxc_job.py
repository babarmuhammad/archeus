"""The mxc_native Job suite: break the assignment, membership and single-resume rules that
archeus/node/mxc_native.py keeps for each child's Job object, run the test written for each,
and require it to fail.

    py tools/mutate_mxc_job.py          every mutation (J01-J05)
    py tools/mutate_mxc_job.py J01 J03  only these

It edits archeus/node/mxc_native.py and restores it whatever happens: run it with nothing
else against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p18  # noqa: E402

SOURCE = 'archeus/node/mxc_native.py'
TEST = 'tests/v1/unit/test_mxc_native.py::'

MUTATIONS = [
    ('J01', 'membership check removed', [(SOURCE,
     '            if self.in_job(job, child) is not True:',
     '            if False:')], [TEST + 'test_start_fault_terminates_and_closes']),
    ('J02', 'resume before assignment', [(SOURCE,
     '            self.assign_job(job, child)',
     '            self.resume(child)\n            self.assign_job(job, child)')],
     [TEST + 'test_start_orders_assignment_membership_and_single_resume']),
    ('J03', 'terminate on start fault removed', [(SOURCE,
     '        except BaseException:\n            child.terminate()\n            raise',
     '        except BaseException:\n            child.close()\n            raise')],
     [TEST + 'test_start_fault_terminates_and_closes']),
    ('J04', 'handle close on fault removed', [(SOURCE,
     '        try:\n            self.close()\n        finally:\n            if failure is not None:',
     '        try:\n            pass\n        finally:\n            if failure is not None:')],
     [TEST + 'test_start_fault_terminates_and_closes']),
    ('J05', 'resume once guard removed', [(SOURCE,
     '        if child.resumed:\n', '        if False:\n')],
     [TEST + 'test_start_orders_assignment_membership_and_single_resume']),
]


if __name__ == '__main__':
    mutate_p18.MUTATIONS = MUTATIONS
    sys.exit(mutate_p18.run(sys.argv[1:]))
