"""The R52 fifth-wave fix mutation suite: break each source fix from the one-guard
fixes after 27e45098 and require the test that guards it to fail.

    py tools/mutate_r52_f.py            every mutation
    py tools/mutate_r52_f.py F01 F05    only these

Same runner as tools/mutate_r52_e.py (tools/mutate_p11.py's snippet engine: each
snippet occurs once, the guarding tests pass on the unmutated tree first, files
are restored whatever happens). It edits sources: run it with nothing else running
against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

HOOKS = 'claude_sessions/hooks.py'
RECALL = 'claude_sessions/recall.py'
SKILLS = 'claude_sessions/skills.py'
SKILLSCAN = 'claude_sessions/skillscan.py'
GUI_API = 'claude_sessions/gui_api.py'
GUI = 'claude_sessions/gui.py'
MEMRULES = 'claude_sessions/memrules.py'
WORKLOG = 'claude_sessions/worklog.py'
CTXAUDIT = 'claude_sessions/ctxaudit.py'
DISKGC = 'claude_sessions/diskgc.py'
LLMCALL = 'claude_sessions/llmcall.py'
MEMORY = 'claude_sessions/memory.py'
CONFIG = 'claude_sessions/config.py'
UI = 'claude_sessions/ui.py'
REPOS = 'claude_sessions/repos.py'
VERSIONS = 'claude_sessions/versions.py'
CONVENTIONS = 'claude_sessions/conventions.py'
CLAUDE_MD = 'claude_sessions/claude_md.py'
LESSONS = 'claude_sessions/lessons.py'
CHECKPOINTS = 'claude_sessions/checkpoints.py'
HARNESSES = 'claude_sessions/harnesses.py'
FAILOVER = 'claude_sessions/failover.py'
MEMHUB = 'claude_sessions/memhub.py'
CALLS = 'archeus/harnesses/calls.py'
CLI = 'archeus/cli/main.py'
LOCAL = 'archeus/node/local.py'
MXC_SCHEMA = 'archeus/node/mxc_schema.py'
MXC_HB = 'archeus/node/mxc_heartbeat.py'
WIN32 = 'archeus/node/win32_mxc.py'
SSE = 'archeus/api/sse.py'
GEN_METRICS = 'tools/gen_metrics.py'
GEN_PLUGIN = 'tools/gen_plugin.py'
VERIFY = 'tools/verify_model_routing.py'
SET_DOMAIN = 'tools/set_domain.py'
MUT_MIG = 'tools/_mut_migration.py'
SEO = 'tools/check_site_seo.py'

HUNT_B = 'tests/test_r52_hunt_b.py::'
HUNT_C = 'tests/test_r52_hunt_c.py::'
HUNT_D = 'tests/test_r52_hunt_d.py::'
HUNT_E = 'tests/test_r52_hunt_e.py::'
HUNT_I = 'tests/test_r52_hunt_i.py::'
HUNT_A = 'tests/test_r52_hunt_a.py::'
U_HUNT_G = 'tests/v1/unit/test_r52_hunt_g.py::'
U_HUNT_J = 'tests/v1/unit/test_r52_hunt_j.py::'
U_CODEX3A = 'tests/v1/unit/test_r52_codex_hunt3_a.py::'
U_CODEX2A = 'tests/v1/unit/test_r52_codex_hunt2_a.py::'
U_CODEX4B = 'tests/test_r52_codex_hunt4_b.py::'
T2221 = 'tests/test_r52_t2221_a.py::'
T2223 = 'tests/test_r52_t2223_b.py::'
T2224A = 'tests/test_r52_t2224_a.py::'
T2224B = 'tests/test_r52_t2224_b.py::'
T2225B = 'tests/test_r52_t2225_b.py::'
T2229B = 'tests/test_r52_t2229_b.py::'
U_T2230A = 'tests/v1/unit/test_r52_t2230_a.py::'
U_T2230B = 'tests/v1/unit/test_r52_t2230_b.py::'
U_T2231A = 'tests/v1/unit/test_r52_t2231_a.py::'
U_T2231B = 'tests/v1/unit/test_r52_t2231_b.py::'
MXC_HOST = 'tests/v1/unit/test_mxc_watchdog_host.py::'
CRLF_BLOCK = 'tests/test_claude_md_bytes.py::test_protected_block_keeps_its_crlf'

MUTATIONS = [
    ('F01', 'the hooks block that is not a list is appended to (hooks._ai_hook)', [(HOOKS,
     "    if not _holds(s, event, 'hooks'):\n",
     "    if False:\n")],
     [HUNT_D + 'test_ai_hook_leaves_a_non_object_hooks_block_alone']),
    ('F02', 'a failed skill copy replaces the installed copy (skills.install_skill)', [(SKILLS,
     "        previous = os.path.join(staged, name + '.previous')\n"
     "        moved = os.path.isdir(dest)\n"
     "        if moved:\n"
     "            os.replace(dest, previous)\n"
     "        try:\n"
     "            os.replace(os.path.join(staged, name), dest)\n",
     "        previous = os.path.join(staged, name + '.previous')\n"
     "        moved = os.path.isdir(dest)\n"
     "        if moved:\n"
     "            os.replace(dest, previous)\n"
     "        try:\n"
     "            shutil.copytree(src_dir, dest)\n")],
     [HUNT_C + 'test_failed_install_keeps_the_previous_copy']),
    ('F03', 'a bundle path that resolves outside the bundle is read (skillscan.scan_bundle)', [(SKILLSCAN,
     "        if not _contained(full, root):",
     "        if False:")],
     [HUNT_B + 'test_scan_bundle_does_not_read_outside_its_root']),
    ('F04', 'a non-string system prompt is written (gui_api.api_system_prompt_set)', [(GUI_API,
     "def api_system_prompt_set(q, body):\n    text = body['text']\n"
     "    if not isinstance(text, str):\n        raise BadRequest('text must be a string')",
     "def api_system_prompt_set(q, body):\n    text = body['text']\n"
     "    if False:\n        raise BadRequest('text must be a string')")],
     [HUNT_I + 'test_system_prompt_null_text_keeps_existing_file']),
    ('F05', 'a string "false" applies disk-gc (gui_api.api_disk_gc)', [(GUI_API,
     "apply=body.get('apply') is True,",
     "apply=bool(body.get('apply')),")],
     [HUNT_I + 'test_disk_gc_string_false_does_not_apply']),
    ('F06', 'a list memory budget is read instead of refused (gui_api.api_memory_toggles)', [(GUI_API,
     "        try:\n            budget = int(body['budget'] or 0)\n"
     "        except (TypeError, ValueError, OverflowError):\n            raise BadRequest('budget must be a whole number')\n",
     "        budget = int(body['budget'] or 0)\n")],
     [HUNT_I + 'test_memory_budget_list_is_bad_request']),
    ('F07', 'a non-string repo or module entity is synced (memrules.sync_rules)', [(MEMRULES,
     "\\\n                or not isinstance(e.get('repo', ''), str) or not isinstance(e.get('module', ''), str):",
     ":")],
     [HUNT_B + 'test_sync_rules_survives_unhashable_module_value']),
    ('F08', 'a non-string tool name is matched against the edit tools (worklog.summarize_transcript)', [(WORKLOG,
     "isinstance(block.get('name'), str) \\\n                        and ",
     "")],
     [HUNT_B + 'test_summarize_transcript_survives_list_tool_name']),
    ('F09', 'a non-int sessions cap is used as is (ctxaudit.audit_items)', [(CTXAUDIT,
     "        cap = _c.sessions_cap(settings)",
     "        cap = settings.get('claude_md_sessions_cap', 10)")],
     [HUNT_B + 'test_audit_items_survives_non_int_session_cap']),
    ('F10', 'an absurd retention age overflows the cutoff (diskgc.run)', [(DISKGC,
     "    days = min(max(0, days), MAX_DAYS)",
     "    days = max(0, days)")],
     [HUNT_B + 'test_run_survives_absurd_retention_days']),
    ('F11', 'an integer cost past float range raises (llmcall.unwrap_structured)', [(LLMCALL,
     "        try:\n            cost = float(c) if isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) else None\n"
     "        except OverflowError:       # an integer too large for a float is no cost at all\n"
     "            cost = None\n",
     "        cost = float(c) if isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) else None\n")],
     [HUNT_B + 'test_unwrap_structured_survives_huge_integer_cost']),
    ('F12', 'an int past float range counted as a cost (calls.is_cost)', [(CALLS,
     "    if not isinstance(v, (int, float)) or isinstance(v, bool):\n        return False\n"
     "    try:\n        return math.isfinite(v) and v >= 0\n"
     "    except OverflowError:   # an int past float range is no cost\n        return False",
     "    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0")],
     [U_CODEX3A + 'test_is_cost_refuses_an_int_past_float_range']),
    ('F13', 'a non-dict entity or relation kept from the fallback parse (memory._extract)', [(MEMORY,
     "                for e in _dicts(data['entities'])",
     "                for e in data['entities']")],
     [HUNT_E + 'test_extract_drops_non_dict_entities_from_fallback_parse']),
    ('F14', 'a non-dict provenance kept on migrate (memory._migrate)', [(MEMORY,
     "    if not isinstance(m['provenance'], dict):\n        m['provenance'] = {}\n",
     "")],
     [HUNT_E + 'test_migrate_replaces_non_dict_provenance']),
    ('F15', 'a non-numeric last_call_cost charged (memory.charge)', [(MEMORY,
     "if not c or not isinstance(c, (int, float)) or not math.isfinite(c):",
     "if not c or not math.isfinite(c):")],
     [T2224B + 'test_charge_ignores_a_non_numeric_cost']),
    ('F16', 'a non-string base_url breaks the profile name (config._profile_name_for)', [(CONFIG,
     "    url = raw.strip() if isinstance(raw, str) else ''",
     "    url = (raw or '').strip()")],
     [HUNT_E + 'test_profile_name_tolerates_non_string_base_url']),
    ('F17', 'a negative headless budget stored as no cap (gui._api_settings)', [(GUI,
     "        if not budget >= 0:\n            raise BadRequest('headless_budget_usd must be zero or more')",
     "        if False:\n            raise BadRequest('headless_budget_usd must be zero or more')")],
     [HUNT_E + 'test_negative_headless_budget_is_refused_not_stored_as_no_cap']),
    ('F18', 'a NaN headless budget accepted in the settings menu (ui.settings_menu)', [(UI,
     "if f is None or not math.isfinite(f):",
     "if f is None or math.isinf(f):")],
     [T2225B + 'test_f12_typed_nan_budget_is_refused']),
    ('F19a', 'a BOM-led .git file read with a BOM (repos: gitdir of a worktree)', [(REPOS,
     "with open(g, encoding='utf-8-sig', errors='ignore') as f:",
     "with open(g, encoding='utf-8', errors='ignore') as f:")],
     [T2229B + 'test_gitfile_with_byte_order_mark_resolves_its_gitdir']),
    ('F19b', 'a BOM-led HEAD read with a BOM (repos: branch of a repo)', [(REPOS,
     "with open(os.path.join(gd, 'HEAD'), encoding='utf-8-sig', errors='ignore') as f:",
     "with open(os.path.join(gd, 'HEAD'), encoding='utf-8', errors='ignore') as f:")],
     [T2229B + 'test_head_branch_survives_a_byte_order_mark']),
    ('F19c', 'a BOM-led HEAD read with a BOM (versions: _clone_head)', [(VERSIONS,
     "with open(os.path.join(root, '.git', 'HEAD'), encoding='utf-8-sig') as f:",
     "with open(os.path.join(root, '.git', 'HEAD'), encoding='utf-8') as f:")],
     [T2229B + 'test_clone_head_survives_a_byte_order_mark']),
    ('F19d', 'a BOM-led loose ref read with a BOM (versions: _clone_head ref file)', [(VERSIONS,
     "with open(path, encoding='utf-8-sig') as f:",
     "with open(path, encoding='utf-8') as f:")],
     ['tests/v1/unit/test_r52_qwen2242_a.py::test_clone_head_survives_a_byte_order_mark_on_the_ref_file']),
    ('F19e', 'a BOM-led packed-refs read with a BOM (versions: _clone_head packed-refs)', [(VERSIONS,
     "with open(os.path.join(root, '.git', 'packed-refs'), encoding='utf-8-sig') as f:",
     "with open(os.path.join(root, '.git', 'packed-refs'), encoding='utf-8') as f:")],
     ['tests/test_fyq387_rows.py::test_2311_f7_clone_head_reads_a_packed_ref_past_a_bom']),
    ('F20', 'a schedule trigger without a type printed by its type (cli automation list)', [(CLI,
     "            trigger = x['trigger'].get('type') or 'every %s' % x['trigger'].get('every')",
     "            trigger = x['trigger']['type']")],
     [U_CODEX2A + 'test_a_schedule_trigger_lists_as_a_row']),
    ('F21', 'a tuple key over a malformed end line raises (LocalNode.unended)', [(LOCAL,
     "            return json.dumps([x.get('execution_id'), x.get('process_seq')], sort_keys=True)",
     "            return (x.get('execution_id'), x.get('process_seq'))")],
     [U_CODEX2A + 'test_a_malformed_end_line_does_not_stop_the_e_stop_from_killing_a_valid_process']),
    ('F22', 'a non-numeric schema bound or item count accepted (mxc_schema._audit)', [(MXC_SCHEMA,
     "        if key in ('minimum', 'maximum') and (",
     "        if False and ("), (MXC_SCHEMA,
     "        if key in ('minItems', 'maxItems', 'minLength', 'maxLength') and (\n"
     "                type(value) is not int or value < 0):",
     "        if False:")],
     [U_T2230A + 'test_f6_a_non_numeric_bound_is_refused_when_the_validator_is_built']),
    ('F23', 'a proxy stands down a watch it did not register (mxc_heartbeat.WatchdogProxy.stand_down)', [(MXC_HB,
     "or len(report['recorded']) != 1\n                or report['recorded'][0] not in self.registered):",
     "or len(report['recorded']) != 1):")],
     [MXC_HOST + 'test_a_proxy_stands_down_only_from_a_sole_armed_job',
      MXC_HOST + 'test_a_proxy_cannot_stand_down_a_sole_watch_it_did_not_register']),
    ('F24', 'the base_url path dropped from failover upstream requests (failover._Handler)', [(FAILOVER,
     "u.path.rstrip('/') + self.path",
     "self.path")],
     [T2221 + 'test_f1_upstream_path_prefix_is_kept_when_failover_forwards']),
    ('F25', 'a 204 relayed with its content-length (failover._Handler)', [(FAILOVER,
     "if resp.status == 204 and k.lower() == 'content-length':",
     "if False:")],
     [T2221 + 'test_f5_a_204_is_relayed_without_content_length']),
    ('F26', 'a cancelled progress child killed without its tree (ui._cancel_child)', [(UI,
     "    terminate_tree(proc, proc.pid, budget=max(0, deadline - time.monotonic()))\n"
     "    render.render_frame(['', '  stopping...'])\n",
     "    proc.kill()\n    render.render_frame(['', '  stopping...'])\n")],
     [U_CODEX4B + 'test_esc_cancel_kills_the_tree_and_reaps_the_child']),
    ('F27', 'settings.json edits run without the shared lock (config.edits_settings)', [(CONFIG,
     "        with SETTINGS_EDIT:\n            return fn(*a, **kw)",
     "        return fn(*a, **kw)")],
     [U_CODEX4B + 'test_concurrent_add_hook_keeps_both_additions']),
    ('F28', 'the CRLF ending of a CLAUDE.md block not kept (claude_md.splice_block)', [(CLAUDE_MD,
     "cr = span[1] - 1 if text[span[1] - 1:span[1]] == '\\r' else span[1]",
     "cr = span[1]")],
     [CRLF_BLOCK, 'tests/test_claude_md_bytes.py::test_upsert_keeps_the_crlf_ending_after_the_replaced_block']),
    ('F29', 'the encoded mirror graph read before the working graph (conventions._iter_project_graphs)', [(CONVENTIONS,
     "            live = _parse_graph(work) if work and os.path.exists(work) else None\n"
     "            if live is None:        # no working copy, or one that does not parse: the mirror\n"
     "                if work and os.path.exists(work):\n"
     "                    ppath = ''      # a write must not replace the unparseable working copy\n"
     "                live = _parse_graph(store.workfile(folder, 'memory', 'graph.json'))\n"
     "            d = live if live and live.get('entities') else None",
     "            live = _parse_graph(store.workfile(folder, 'memory', 'graph.json'))\n"
     "            d = live if live and live.get('entities') else None")],
     [T2224B + 'test_pin_convention_does_not_revert_the_live_working_graph']),
    ('F30', 'a non-int lesson TTL passed to decay (lessons.apply_decay)', [(LESSONS,
     "    try:\n        ttl = int(ttl)\n    except (TypeError, ValueError, OverflowError):\n        ttl = 30\n",
     "")],
     [T2229B + 'test_string_ttl_does_not_crash_decay_and_uses_the_default']),
    ('F31', 'a zero-padded snapshot version listed as a checkpoint (checkpoints._VER)', [(CHECKPOINTS,
     r"_VER = re.compile(r'^([0-9a-f]{8,64})@v(0|[1-9][0-9]*)\Z')",
     r"_VER = re.compile(r'^([0-9a-f]{8,64})@v(\d+)\Z')")],
     [T2229B + 'test_zero_padded_snapshot_is_not_listed_as_a_version']),
    ('F32', 'a profile path with glob characters breaks the exe lookup (harnesses.exe)', [(HARNESSES,
     "os.path.join(_glob.escape(_c._USERPROFILE), pat % name)",
     "os.path.join(_c._USERPROFILE, pat % name)")],
     [T2229B + 'test_exe_found_under_a_profile_path_with_glob_characters']),
    ('F33', 'a reaped stuck job left without an end time (gui_api._reap_locked)', [(GUI_API,
     "            j['ended'] = now\n            j['error']",
     "            j['error']")],
     [T2223 + 'test_a10_reaped_job_has_an_end_time']),
    ('F34', 'a string providers or harnesses_disabled value read as a list (harnesses._name_list)', [(HARNESSES,
     "    if isinstance(raw, str):\n        return [raw] if raw else []\n",
     "")],
     [T2229B + 'test_string_providers_disabled_hides_the_provider']),
    ('F35', 'a memhub timestamp shown without render.clean (memhub.hub_screen)', [(MEMHUB,
     "gen = render.clean(mem.get('generated_at') or '')",
     "gen = str(mem.get('generated_at') or '')")],
     [HUNT_A + 'test_hub_frame_strips_escape_bytes_from_graph_timestamp']),
    ('F36', 'a blank project value kept in the SSE narrowing filter (sse.narrowing)', [(SSE,
     "    projects, types = frozenset(p for p in projects if p), tuple(types)",
     "    projects, types = frozenset(projects), tuple(types)")],
     [U_HUNT_J + 'test_blank_project_filter_keeps_every_project']),
    ('F37', 'a process that fails to launch leaves its handles open (win32_mxc)', [(WIN32,
     "self._close_all(handle for handle in (read.value, write.value) if handle)",
     "for handle in (read.value, write.value):\n"
     "                if handle:\n"
     "                    self.close_handle(handle)"), (WIN32,
     "self._close_all(handle for handle in (info.thread, info.process) if handle)",
     "for handle in (info.thread, info.process):\n"
     "                if handle:\n"
     "                    self.close_handle(handle)")],
     [U_T2230B + 'test_a_process_that_fails_to_launch_closes_both_handles']),
    ('F38', 'a zero badge count overwrites the committed badge (gen_metrics.write_badge)', [(GEN_METRICS,
     "    if not tests:\n        return\n",
     "")],
     [U_T2231B + 'test_f10_a_zero_count_does_not_overwrite_the_badge']),
    ('F39', 'a non-SKILL.md file beside a skill synced by gen_plugin', [(GEN_PLUGIN,
     "            if n != 'SKILL.md':\n                continue\n",
     "")],
     [U_T2231B + 'test_f9_sync_keeps_a_helper_file_beside_a_skill']),
    ('F40', 'a transcript with no model id passes verify_model_routing', [(VERIFY,
     "    failed = not judged or bool(result[\"main_violations\"] or result[\"agent_violations\"])",
     "    failed = bool(result[\"main_violations\"] or result[\"agent_violations\"])")],
     [U_T2231A + 'test_f2_turns_without_any_model_id_do_not_pass']),
    ('F41', 'a host label ending in a hyphen accepted by set_domain', [(SET_DOMAIN,
     "    if not re.fullmatch(r'([a-z0-9]+(-+[a-z0-9]+)*\\.)+[a-z0-9]+(-+[a-z0-9]+)*', new_host):",
     "    if not re.fullmatch(r'[a-z0-9-]+(\\.[a-z0-9-]+)+', new_host):")],
     [U_T2231A + 'test_f8_host_label_with_trailing_hyphen_is_refused']),
    ('F42', 'a run that catches no mutant counted as caught (_mut_migration)', [(MUT_MIG,
     "            caught = r.returncode == 1",
     "            caught = r.returncode != 0")],
     [U_HUNT_G + 'test_no_tests_collected_is_not_a_caught_mutant']),
    ('F43', 'escaped HTML counted in the description length (check_site_seo)', [(SEO,
     "    desc = unescape(meta.get('description', ''))",
     "    desc = meta.get('description', '')")],
     [U_HUNT_G + 'test_description_length_counts_rendered_text_not_escaped_source']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
