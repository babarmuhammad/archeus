"""The R52 third-wave fix mutation suite: break each source fix that landed after
pv20-int27 and had no mutant, run the test that guards it, and require it to fail.

    py tools/mutate_r52_d.py            every mutation
    py tools/mutate_r52_d.py D01 D05    only these

Same runner as tools/mutate_r52.py (tools/mutate_p11.py's snippet engine: each
snippet occurs once, the guarding tests pass on the unmutated tree first, files
are restored whatever happens). Fixes already guarded elsewhere are not repeated:
the NaN and Infinity refusals (X03-X05, M01), the HTTPError closes (L01, L04), the
scrub of registered homes in the planner (X08) and the failover relay (L08).
It edits sources: run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

RED = 'archeus/core/redact.py'
MEX = 'archeus/core/memory_export.py'
LOC = 'archeus/node/local.py'
PROC = 'claude_sessions/proc.py'
GRAPH = 'archeus/core/application/graph.py'
ENT = 'archeus/core/domain/entities.py'
SESS = 'tests/v1/unit/test_r52_hunt_sessions_1.py::'
HARNESS = 'tests/v1/unit/test_r52_hunt_harness_1.py::'
PINS = 'tests/v1/unit/test_r52_mutants_d_pins.py::'

MUTATIONS = [
    ('D01', 'a passphrase value is kept as a keyed secret', [(RED,
     "(?i:ss(?:word|wd|phrase|code))",
     "(?i:ss(?:word|wd|code))")],
     [SESS + 'test_a_passphrase_value_is_redacted_in_every_shape']),
    ('D02', 'a --passphrase long flag value is kept', [(RED,
     "pass(?:word|wd|phrase)?",
     "pass(?:word|wd)?")],
     [SESS + 'test_a_passphrase_value_is_redacted_in_every_shape']),
    ('D03', 'an hf_, dckr_pat_, dop_v1_, shpat_ or sbp_ token is kept', [(RED,
     "    r'(?:hf|dckr_pat|dop_v1|shpat|sbp)_[A-Za-z0-9]{8,}',\n",
     "")],
     [SESS + 'test_a_vendor_token_with_an_unambiguous_prefix_is_redacted']),
    ('D04', 'the memory export keeps an unregistered user-profile path shape', [(MEX,
     "H.scrub_shape(H.scrub_text(redact.redact(_CONTROL.sub('', text)), homes)) if text else ''",
     "H.scrub_text(redact.redact(_CONTROL.sub('', text)), homes) if text else ''")],
     [HARNESS + 'test_an_unregistered_user_profile_path_is_scrubbed_from_the_export']),
    ('D05', 'a torn UTF-8 byte in the process registry hides every other line', [(LOC,
     ", errors='replace') as f:  # a torn byte must not hide the other lines",
     ") as f:  # a torn byte must not hide the other lines")],
     [HARNESS + 'test_a_torn_utf8_byte_in_the_process_registry_keeps_the_other_lines']),
    ('D06', 'run_capped times out only its direct child', [(PROC,
     "timer = threading.Timer(timeout, lambda: kill_tree(p))",
     "timer = threading.Timer(timeout, p.kill)")],
     [HARNESS + 'test_run_capped_returns_at_its_timeout_when_a_grandchild_holds_stdout']),
    ('D07', 'proc.run times out only its direct child', [(PROC,
     "        kill_group(p)\n        t.join(3)",
     "        p.kill()\n        t.join(3)")],
     [HARNESS + 'test_proc_run_returns_at_its_timeout_when_a_grandchild_holds_stdout']),
    ('D08', 'proc.run answers its output after the timeout expired', [(PROC,
     "            p.wait(1)\n        except subprocess.TimeoutExpired:\n            pass\n        _runs.timed_out = True\n        return None",
     "            p.wait(1)\n        except subprocess.TimeoutExpired:\n            pass\n        _runs.timed_out = True\n        return subprocess.CompletedProcess(args, p.returncode, *box[0]) if box else None")],
     [PINS + 'test_proc_run_answers_none_when_its_timeout_expires']),
    ('D09', 'the reverse depends_on read matches a key as a substring of a string', [(GRAPH,
     "me.entity.key in _deps(t.entity.depends_on)",
     "me.entity.key in (t.entity.depends_on or ())")],
     ['tests/v1/unit/test_r52_t221x_3.py::test_a_string_depends_on_that_only_contains_the_key_is_not_a_holder']),
    ('D10', 'a non-int Mission.priority is stored', [(ENT,
     "        if not (isinstance(self.priority, int) and not isinstance(self.priority, bool)):\n"
     "            raise ValueError('Mission.priority is an integer: %r' % (self.priority,))\n",
     "")],
     ['tests/v1/unit/test_r52_t221x_4.py::test_a_mission_priority_that_is_not_an_int_is_refused']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
