"""The R52 seventh-wave fix mutation suite: break each guard the batch-2 fixes added
(the policy stream-name read, the render and hook label guards, the wrong-typed
settings reads, the claude_md result guard, the usage ledger skip, the extra-paths
comment skip, the T-2239 infra fixes, the T-2233 intent fixes, the T-2235 export,
anchor, call-record and ports fixes, and the loop parked guard) and require the
test that guards it to fail.

    py tools/mutate_r52_h.py            every mutation
    py tools/mutate_r52_h.py H01 H24    only these

Same snippet engine as tools/mutate_r52_g.py (tools/mutate_p11.py), run by
tools/mutate_p18.py's runner because a guard can be a `node:` TypeScript test
(H24, clients/app/test/graph-loop-fyq142.test.ts, runs from clients/app). That
runner also keeps one run per tree (a lock file) and refuses an unknown id.
It edits sources: run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p18  # noqa: E402  (its runner, on mutate_p11's snippet engine)

RULES = 'archeus/core/policy/rules.py'
RENDER = 'claude_sessions/render.py'
HOOKS = 'claude_sessions/hooks.py'
HARNESSES = 'claude_sessions/harnesses.py'
GUI = 'claude_sessions/gui.py'
CLAUDE_MD = 'claude_sessions/claude_md.py'
EXECUTIONS = 'archeus/core/application/executions.py'
SESSIONS = 'claude_sessions/sessions.py'
DB = 'archeus/infra/db/__init__.py'
BACKUP = 'archeus/infra/db/backup.py'
ROWS = 'archeus/infra/db/rows.py'
PATHS = 'archeus/infra/paths.py'
INTENT = 'archeus/core/missions/intent.py'
MEMORY_EXPORT = 'archeus/core/memory_export.py'
CALLS = 'archeus/core/calls.py'
PORTS = 'archeus/core/ports.py'
LOOP = 'clients/app/src/graph/loop.ts'

H = 'tests/test_r52_hunt_n.py::'
O = 'tests/test_r52_hunt_o.py::'
K = 'tests/v1/unit/test_r52_hunt_k.py::'
T2224C = 'tests/test_r52_t2224_c.py::'
CODEX5A = 'tests/v1/unit/test_r52_codex_hunt5_a.py::'
T2228D = 'tests/test_r52_t2228_d.py::'
T2239A = 'tests/v1/unit/test_r52_t2239_a.py::'
T2233A = 'tests/v1/unit/test_r52_t2233_a.py::'
T2235A = 'tests/v1/unit/test_r52_t2235_a.py::'
R = 'tests/test_r52_hunt_r.py::'
LOOP_TS = 'node:test/graph-loop-fyq142.test.ts'

MUTATIONS = [
    # ── policy: a restrictive path_glob also reads the file a stream name names ──
    ('H01', 'a restrictive path_glob no longer reads the file a stream name names (rules.matches)', [(RULES,
     "            if loose and key == 'path_glob':\n"
     "                # a restrictive rule also reads the file a stream names (`.env::$DATA` is `.env`)\n"
     "                # and the long name of an 8.3 short one (`ENV~1` is `.env`)\n"
     "                found = [x for x in (_long_name(v) for v in vals) if x]\n"
     "                vals = vals + [_without_streams(v) for v in vals + found]\n",
     "            if loose and key == 'path_glob':\n"
     "                found = [x for x in (_long_name(v) for v in vals) if x]\n"
     "                vals = vals + found\n")],
     [K + 'test_a_deny_on_an_env_file_also_covers_its_alternate_data_stream']),
    # ── render and hooks (test_r52_hunt_n.py) ──
    ('H02', 'a separator label keeps its terminal escapes (render.sep_line)', [(RENDER,
     "trunc(sgr_safe(label), content_width() - 2)",
     "trunc(label, content_width() - 2)")],
     [H + 'test_skill_detail_keeps_terminal_escapes_out_of_the_frame']),
    ('H03', 'a hand-edited hook_labels list is read as a map (hooks._label_map)', [(HOOKS,
     "    return dict(raw) if isinstance(raw, dict) else {}",
     "    return dict(raw or {})")],
     [H + 'test_hook_label_survives_a_list_where_a_map_belongs']),
    # ── wrong-typed harness, provider and world settings (test_r52_hunt_o.py) ──
    ('H04', 'a nested item in harnesses_disabled reaches set() (harnesses._name_list)', [(HARNESSES,
     "        return [h for h in raw if isinstance(h, str)]",
     "        return list(raw)")],
     [O + 'test_r52_hunt_o_a_disabled_list_with_a_nested_item_is_read_as_no_id']),
    ('H05', 'a provider with a non-string id concatenated into its launch key (harnesses.launch_targets)', [(HARNESSES,
     "        if not isinstance(pid, str) or not pid or pid in off_p:",
     "        if not pid or pid in off_p:")],
     [O + 'test_r52_hunt_o_b_a_provider_with_a_numeric_id_is_skipped_not_fatal']),
    ('H06', 'a scalar harnesses_disabled reaches the boot payload (gui.state_payload)', [(GUI,
     "        'harnesses_disabled': _harnesses._name_list(s.get('harnesses_disabled')),",
     "        'harnesses_disabled': list(s.get('harnesses_disabled') or []),")],
     [O + 'test_r52_hunt_o_c_a_scalar_harnesses_disabled_does_not_fail_the_boot_payload']),
    ('H07', 'a scalar providers_disabled reaches the boot payload (gui.state_payload)', [(GUI,
     "        'providers_disabled': _harnesses._name_list(s.get('providers_disabled')),",
     "        'providers_disabled': list(s.get('providers_disabled') or []),")],
     [O + 'test_r52_hunt_o_c_a_scalar_harnesses_disabled_does_not_fail_the_boot_payload',
      R + 'test_r52_hunt_r_a_scalar_providers_disabled_does_not_fail_the_boot_payload']),
    ('H08', 'a non-string world is tested for membership in WORLDS (gui.state_payload)', [(GUI,
     "        'world': s['world'] if isinstance(s.get('world'), str) and s['world'] in _themes.WORLDS else '',",
     "        'world': s.get('world', '') if s.get('world') in _themes.WORLDS else '',")],
     [O + 'test_r52_hunt_o_c_a_list_as_the_world_does_not_fail_the_boot_payload']),
    # ── claude_md: only a string result is the final answer (test_r52_t2224_c.py) ──
    ('H09', 'a non-string claude -p result is taken as the final answer (claude_md.ai_scaffold_claude_md)', [(CLAUDE_MD,
     "if etype == 'result' and isinstance(ev.get('result'), str) and ev['result']:",
     "if etype == 'result' and ev.get('result'):")],
     [T2224C + 'test_a_non_string_result_falls_back_to_the_scaffold']),
    # ── usage ledger: an execution with a row takes no second usage fallback ──
    ('H10', 'a stopped execution that already has a ledger row writes its fallback usage again (executions._ledger)', [(EXECUTIONS,
     "        if held and (not u or held[0].entity.basis != 'none'):\n            return\n",
     "")],
     [CODEX5A + 'test_a_paused_execution_that_reported_usage_and_is_stopped_consumes_it_once']),
    # ── extra-paths: a comment line is no path (test_r52_t2228_d.py) ──
    ('H11', 'a comment line in extra-paths.txt is loaded as a path (sessions.load_extra_paths)', [(SESSIONS,
     "if l.strip() and not l.strip().startswith('#')]",
     "if l.strip()]")],
     [T2228D + 'test_load_extra_paths_skips_comment_lines']),
    # ── T-2239 infra (test_r52_t2239_a.py, plain tests) ──
    ('H12', 'two backups to one destination share one temp name (db.backup.backup)', [(BACKUP,
     "    tmp = '%s.%d.%s.tmp' % (dest, os.getpid(), secrets.token_hex(8))",
     "    tmp = dest + '.tmp'")],
     [T2239A + 'test_two_backups_to_one_destination_both_succeed']),
    ('H13', 'a replace over a file a reader holds open is not retried (db.backup._replace_when_free)', [(BACKUP,
     "            if time.monotonic() >= deadline:",
     "            if True:")],
     [T2239A + 'test_daily_waits_out_a_reader_of_todays_copy']),
    ('H14', 'where_not takes None in its exclusions (db.rows.where_not)', [(ROWS,
     "    if any(v is None for v in values):\n"
     "        raise ValueError('where_not excludes concrete values only: NOT IN never matches a NULL')\n",
     "")],
     [T2239A + 'test_where_not_refuses_a_none_exclusion']),
    ('H15', 'a permission error on the legacy worktree probe picks the other layout (paths._worktree)', [(PATHS,
     "    except (FileNotFoundError, NotPlainDir):",
     "    except OSError:")],
     [T2239A + 'test_an_unreadable_legacy_directory_is_not_bypassed']),
    ('H16', 'a pooled reader that fails to close stops the rest of the close (Database.close)', [(DB,
     "                with contextlib.suppress(Exception):",
     "                if True:")],
     [T2239A + 'test_a_failing_pooled_reader_still_stops_the_writer',
      R + 'test_r52_hunt_r_b_a_failing_pooled_reader_does_not_skip_the_others']),
    # ── T-2233 intent (test_r52_t2233_a.py, plain tests) ──
    ('H17', 'the apply-failure reason is stored without scrub_shape (Intents._brain)', [(INTENT,
     "'reason': scrub_shape(redact(",
     "'reason': (redact(")],
     [T2233A + 'test_f3_a_reading_that_cannot_be_applied_stores_a_redacted_reason']),
    ('H18', 'a turn of control characters is read as a message (Intents.read)', [(INTENT,
     "not in ('Cc', 'Cf')",
     "!= 'Cf'")],
     [T2233A + 'test_f10_a_control_only_turn_never_reaches_the_model']),
    # ── T-2235 (test_r52_t2235_a.py, plain tests) ──
    ('H19', 'an export write failure escapes as a traceback (memory_export.export)', [(MEMORY_EXPORT,
     "    try:\n"
     "        _write(out, text)\n"
     "    except OSError as e:\n"
     "        print('could not write %s: %s' % (out, e), file=sys.stderr)\n"
     "        return 1\n",
     "    _write(out, text)\n")],
     [T2235A + 'test_F8_export_to_a_directory_prints_and_returns_one']),
    ('H20', 'a newline in an anchor opens a heading in the export (memory_export.render)', [(MEMORY_EXPORT,
     "', '.join(_line(_clean(a, homes)) for a in anchors)",
     "', '.join(_clean(a, homes) for a in anchors)")],
     [T2235A + 'test_F12_newline_in_an_anchor_opens_no_heading']),
    ('H21', 'a workdir OSError reaches the call record without scrub_shape (calls.OwnCalls.run)', [(CALLS,
     "redact(scrub_shape(str(e)))",
     "redact(str(e))")],
     [T2235A + 'test_F12_workdir_error_keeps_the_home_path_out_of_the_call_record']),
    ('H22', 'a workdir OSError reaches the call record without redact (calls.OwnCalls.run)', [(CALLS,
     "redact(scrub_shape(str(e)))",
     "scrub_shape(str(e))")],
     [T2235A + 'test_F12_workdir_error_keeps_the_home_path_out_of_the_call_record',
      R + 'test_r52_hunt_r_d_a_workdir_error_token_is_redacted_in_the_call_record']),
    ('H23', 'a non-string legacy model setting is stripped (ports._text)', [(PORTS,
     "    return value.strip() if isinstance(value, str) else ''",
     "    return value.strip() if value else ''")],
     [T2235A + 'test_non_string_model_settings_are_ignored']),
    # ── loop.ts: the parked notice waits until no frame is pending (node:test) ──
    ('H24', 'Loop.tick reports parked while a frame is still pending (graph/loop.ts)', [(LOOP,
     "      if (this.frame === null) this.onState?.('parked'); // a frame the draw asked for is still owed",
     "      this.onState?.('parked');")],
     [LOOP_TS]),
]


if __name__ == '__main__':
    mutate_p18.MUTATIONS = MUTATIONS
    sys.exit(mutate_p18.run(sys.argv[1:]))
