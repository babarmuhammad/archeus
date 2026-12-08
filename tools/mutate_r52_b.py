"""The R52 second-wave fix mutation suite: break each source fix that landed after
the r52 suites (pv20-int27..pv20-int29) and had no mutant, run the probe that
guards it, and require it to fail.

    py tools/mutate_r52_b.py            every mutation
    py tools/mutate_r52_b.py M01 M05    only these

Same runner as tools/mutate_r52.py (tools/mutate_p11.py's snippet engine: each
snippet occurs once, the guarding tests pass on the unmutated tree first, files
are restored whatever happens). The failover relay header guard (f3e2486a) is
already L08 in tools/mutate_r52_leaks.py and is not repeated here. It edits
sources: run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

GUI = 'claude_sessions/gui.py'
CFG = 'claude_sessions/config.py'
CAN = 'archeus/core/execution/canonical.py'
RULES = 'archeus/core/policy/rules.py'
OUTBOX = 'archeus/infra/eventlog/outbox.py'
VER = 'archeus/core/application/verification.py'
WRK = 'archeus/core/verification/worker.py'
ISO = 'archeus/node/isolation.py'
BRK = 'archeus/node/broker.py'
MXC = 'archeus/node/mxc_native.py'
LOC = 'archeus/node/local.py'
SRV = 'archeus/api/server.py'
PTH = 'archeus/infra/paths.py'

MUTATIONS = [
    ('M01', 'do_POST takes NaN and Infinity in a JSON request body', [(GUI,
     "json.loads(self.rfile.read(n) or b'{}', parse_constant=_refuse_constant)",
     "json.loads(self.rfile.read(n) or b'{}')")],
     ['tests/test_r52_hunt_cs_1.py::test_a_post_infinity_is_refused_not_500',
      'tests/test_r52_hunt_cs_1.py::test_a_hooks_label_infinity_index_is_refused_not_500']),
    ('M02', 'a failed settings save is reported ok:true', [(GUI,
     r"""    if not save_settings(s):
        return {'ok': False, 'error': 'settings.json could not be written; not saved'}
""",
     r"""    save_settings(s)
""")],
     ['tests/test_r52_hunt_cs_1.py::test_a_settings_save_that_fails_is_not_reported_ok']),
    ('M03', 'write_atomic renames before the temp file is fsynced', [(CFG,
     r"""            os.fsync(f.fileno())    # the rename must not outlive the data it names
""",
     "")],
     ['tests/test_r52_hunt_cs_1.py::test_a_write_atomic_fsyncs_before_rename']),
    ('M04', 'a superscript Content-Length digit reaches int() and kills the handler', [(GUI,
     "if digits.isascii() and digits.isdigit() and len(digits) <= 12:",
     "if digits.isdigit() and len(digits) <= 12:")],
     ['tests/test_r52_codex_2.py::test_a_content_length_of_superscript_two_is_refused_403']),
    ('M05', 'a rooted or `**` glob with a wildcard before `..` is judged under its base', [(CAN,
     r"""                if rooted or '**' in parts[i]:
                    raise ValueError('a glob with a wildcard that cannot be folded before `..`')
""",
     "")],
     ['tests/v1/unit/test_r52_codex_1.py::test_a_rooted_glob_with_a_wildcard_before_dotdot_is_unclassified',
      'tests/v1/unit/test_r52_codex_1.py::test_a_double_star_before_dotdot_is_unclassified']),
    ('M23', 'a wildcard before `..` is not folded against it', [(CAN,
     "                return os.path.join(base, posixpath.normpath('/'.join(parts)))\n",
     "                return base\n")],
     ['tests/v1/unit/test_r52_codex_1.py::test_a_glob_that_climbs_out_after_a_wildcard_is_not_judged_inside',
      'tests/v1/unit/test_r52_codex_1.py::test_a_glob_that_folds_inside_the_base_keeps_its_folded_target']),
    ('M06', 'git branch --set-upstream-to=X with no name reads instead of writing', [(CAN,
     "if _branch_long(rest, _BRANCH_WRITE) or any(",
     "if any(a in _BRANCH_WRITE for a in rest) or any(")],
     ['tests/v1/unit/test_r52_codex_3.py::test_upstream_set_with_an_equals_value_and_no_branch_name_is_a_write']),
    ('M07', 'git branch --del is not destructive', [(CAN,
     "_branch_long(rest, ('--delete',))",
     "any(a == '--delete' for a in rest)")],
     ['tests/v1/unit/test_r52_mutants_b_pins.py::test_a_git_branch_long_option_is_matched_by_its_prefix']),
    ('M08', 'policy judges a superscript COM digit or CONIN$ as an ordinary name', [(RULES,
     "return device_name(segment)",
     "return re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', segment.split('.')[0].rstrip(' '), re.IGNORECASE) is not None")],
     ['tests/v1/unit/test_r52_codex_1.py::test_a_com_device_with_a_superscript_digit_is_not_inside_a_base',
      'tests/v1/unit/test_r52_codex_1.py::test_a_console_device_name_is_not_inside_a_base']),
    ('M09', 'a payload nested past the decoder limit escapes outbox.decode as RecursionError', [(OUTBOX,
     "raise ValueError('stored event JSON is nested too deeply') from err",
     "raise")],
     ['tests/v1/unit/test_r52_hunt_infra_1.py::test_a_payload_nested_past_the_decoder_limit_halts_at_its_row_after_the_readable_prefix']),
    ('M10', 'a criterion retry on a cancelled mission reruns its verification', [(VER,
     "if not mission_open(_mission(tx, mission_id)):",
     "if False:")],
     ['tests/v1/unit/test_r52_hunt_core_1.py::test_c_retry_of_a_mission_criterion_on_a_cancelled_mission_is_refused']),
    ('M11', 'the K1 workdir read decodes every execution row again', [(WRK,
     "WHERE body LIKE ? ORDER BY rowid",
     "ORDER BY rowid"),
     (WRK,
     "('%\"workdir\": \"%',)",
     "()")],
     ['tests/v1/unit/test_r52_t2215_c.py::test_r52_k1_read_decodes_only_executions_that_carry_a_workdir']),
    ('M12', 'a failed token capability read is an empty capability list', [(ISO,
     "raise _WinFail('GetTokenInformation', code)",
     "return None, None"),
     (ISO,
     "raise _WinFail('GetTokenInformation', 122)",
     "return None, None")],
     ['tests/v1/unit/test_r52_t2217_a.py::test_a_failed_capability_read_is_not_an_empty_capability_list']),
    ('M13', 'a SID with no subauthorities reports a made-up integrity level', [(ISO,
     r"""            if not n:
                return None
""",
     "")],
     ['tests/v1/unit/test_r52_t2217_a.py::test_a_zero_subauthority_integrity_sid_has_no_integrity_level']),
    ('M14', 'the handle-table read loops without a bound', [(ISO,
     "for _ in range(6):",
     "while True:"),
     (ISO,
     r"""            else:
                raise IsolationUnavailable('handle_enum', 'handle table too large')
""",
     "")],
     ['tests/v1/unit/test_r52_t2217_b.py::test_the_handle_table_read_gives_up_after_a_bounded_number_of_attempts']),
    ('M15', 'a resolver error other than OSError kills the lookup thread with a traceback', [(BRK,
     r"""        except Exception:
            pass
        finally:
            RESOLVE_SLOTS.release()""",
     r"""        except OSError:
            pass
        finally:
            RESOLVE_SLOTS.release()""")],
     ['tests/v1/unit/test_r52_t2217_b.py::test_a_resolver_bug_is_a_502_with_no_thread_traceback']),
    ('M16', 'the duplicate policy path leaks its new protected handle', [(MXC,
     r"""            self.api.close_handle(handle)
            raise MxcUnavailable('protected policy path already leased')""",
     r"""            raise MxcUnavailable('protected policy path already leased')""")],
     ['tests/v1/unit/test_r52_t2216_b.py::test_f6_duplicate_policy_path_releases_the_new_handle_and_keeps_the_lease']),
    ('M17', 'an untracked name with a newline is split into two hashed operands', [(LOC,
     r"""        if any('\n' in p for p in paths):
            return None
""",
     "")],
     ['tests/v1/unit/test_r52_t2216_b.py::test_f7_a_newline_in_an_untracked_name_is_hashed_as_one_path']),
    ('M18', 'a home path in a nested error reason leaf is echoed unscrubbed', [(SRV,
     "    s = scrub_shape(v)",
     "    s = v")],
     ['tests/v1/unit/test_r52_t2218_b.py::test_f6_a_home_path_in_a_reason_leaf_is_not_echoed']),
    ('M19', 'the idempotency key is not scoped by the calling actor', [(SRV,
     "key = '%s:%s' % (actor.id, key)",
     "key = key")],
     ['tests/v1/integration/test_r52_t2218_a.py::test_a_key_chosen_by_another_device_does_not_refuse_a_different_command',
      'tests/v1/integration/test_r52_t2218_a.py::test_a_key_chosen_by_another_device_never_returns_the_owners_response']),
    ('M20', 'ARCHEUS_HOME accepted through a junction that resolves to .archeus', [(PTH,
     "for spelling in spellings:",
     "for spelling in spellings[:1]:")],
     ['tests/v1/unit/test_r52_hunt_infra_2.py::test_archeus_home_refuses_a_junction_that_resolves_to_the_legacy_dir']),
    ('M21', 'a link above the worktree leaf is not checked (worktrees/<ulid>)', [(PTH,
     "_no_links(root, ulid, os.path.join(ulid, leaf))",
     "_no_links()")],
     ['tests/v1/unit/test_r52_hunt_infra_2.py::test_worktree_resolver_refuses_a_junction_above_the_leaf']),
    ('M22', 'a link in the project or mission folder is not checked (legacy worktree)', [(PTH,
     "_no_links(root, os.path.join(root, project_id), os.path.join(root, project_id, mission_id))",
     "_no_links(root)")],
     ['tests/v1/unit/test_r52_hunt_infra_2.py::test_worktree_resolver_refuses_a_junction_above_the_leaf']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
