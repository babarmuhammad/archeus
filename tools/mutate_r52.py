"""The R52 fix mutation suite: break each r52 fix that had no mutant, run the test
that guards it, and require it to fail.

    py tools/mutate_r52.py            every mutation
    py tools/mutate_r52.py X01 X05    only these

Same runner as tools/mutate_p11.py: each mutation replaces exact snippets (each
must occur once), runs its tests, and restores the files whatever happens; a
mutation the tests do not catch ("survived") fails the run. It edits sources:
run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

FAIL = 'claude_sessions/failover.py'
EPOCH = 'archeus/core/sessions/service.py'
SRV = 'archeus/api/server.py'
GUI = 'claude_sessions/gui.py'
PB = 'claude_sessions/proxy_base.py'
MIG = 'archeus/infra/db/migrate.py'
KW = 'archeus/core/knowledge/worker.py'
PLAN = 'archeus/core/planning/planner.py'

MUTATIONS = [
    ('X01', 'a failed upstream open leaves its connection open', [(FAIL,
     r"""        except BaseException:
            conn.close()
            raise
""",
     r"""        except BaseException:
            raise
""")],
     ['tests/test_r52_failover_leak_1.py::test_a_failed_upstream_reply_closes_the_connection_it_opened']),
    ('X02', '_epoch reads only the whole-second strptime form again', [(EPOCH,
     r"""        t = datetime.fromisoformat(iso.replace('Z', '+00:00'))
""",
     r"""        t = datetime.strptime(iso, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
""")],
     ['tests/v1/unit/test_r52_t2214_a.py::test_a_millisecond_utc_stamp_gives_its_instant',
      'tests/v1/unit/test_r52_t2214_a.py::test_an_offset_stamp_gives_the_same_instant_as_its_utc_form']),
    ('X03', 'the API reply writes NaN and Infinity as JSON', [(SRV,
     r"""json.dumps(obj, separators=(',', ':'), allow_nan=False)""",
     r"""json.dumps(obj, separators=(',', ':'))""")],
     ['tests/v1/unit/test_r52_output_nan_1.py::test_a_reply_with_a_non_finite_number_is_strict_json_or_a_server_error']),
    ('X04', 'the GUI reply writes NaN and Infinity as JSON', [(GUI,
     r"""json.dumps(body, allow_nan=False).encode('utf-8')""",
     r"""json.dumps(body).encode('utf-8')""")],
     ['tests/test_r52_claude_sessions_12.py::test_a_gui_reply_with_a_non_finite_number_is_strict_json_or_a_server_error']),
    ('X05', 'the relayed proxy reply writes NaN and Infinity as JSON', [(PB,
     r"""        body = json.dumps(obj, allow_nan=False).encode('utf-8')""",
     r"""        body = json.dumps(obj).encode('utf-8')""")],
     ['tests/test_r52_claude_sessions_13.py::test_a_relayed_reply_with_a_non_finite_number_is_strict_json_or_a_server_error']),
    ('X06', 'listing the migrations leaves the file open', [(MIG,
     r"""    with open(path, encoding='utf-8-sig') as fh:
        return fh.read()
""",
     r"""    fh = open(path, encoding='utf-8-sig')
    return fh.read()
""")],
     ['tests/v1/unit/test_r52_unclosed_1.py::test_listing_the_migrations_leaves_no_file_open']),
    ('X07', 'a failing knowledge pass records its error text unredacted', [(KW,
     r"""            return redact('error: %s: %s' % (type(x).__name__, x))""",
     r"""            return 'error: %s: %s' % (type(x).__name__, x)""")],
     ['tests/v1/unit/test_r52_t2214_b.py::test_f2_a_failing_pass_records_its_error_with_secrets_redacted']),
    ('X08', 'the planner prompt carries world context lines unscrubbed', [(PLAN,
     r"""        if scrub:
            text = scrub(text)
""",
     r"""        if scrub:
            text = text
""")],
     ['tests/v1/unit/test_r52_t2215_b.py::test_the_planner_prompt_carries_no_registered_home_from_a_world_item',
      'tests/v1/unit/test_r52_t2215_d.py::test_a_registered_home_straddling_the_400_character_cut_leaks_no_prefix']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
