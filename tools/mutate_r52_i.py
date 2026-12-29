"""The R52 eighth-wave fix mutation suite: break each guard the 19 and 20 Nov fixes
added (the model-id and prompt-default reads, the unreadable-file refusal, the
UTF-8 BOM reads, the block-scalar description rewrite, the skill install and
scan readers, the stale-stamp checks, the link and junction skips, the response
id count, the gateway timeout and host folding, the graph page fill, the crontab
read, the render clean, the diff index read, the expiry overflow, the execution
canonicaliser and pressure guards, and the client graph and estop fixes) and
require the test that guards it to fail.

    py tools/mutate_r52_i.py            every mutation
    py tools/mutate_r52_i.py I01 I30    only these

Same snippet engine as tools/mutate_r52_h.py (tools/mutate_p11.py), run by
tools/mutate_p18.py's runner because the client guards are `node:` TypeScript
tests (clients/app/test/r52-t2237.test.ts, r52-t2238.test.ts, run from clients/app;
the TypeScript mutants need clients/app/node_modules). That runner also keeps one
run per tree (a lock file) and refuses an unknown id. It edits sources: run it
with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p18  # noqa: E402  (its runner, on mutate_p11's snippet engine)

CONFIG = 'claude_sessions/config.py'
UI = 'claude_sessions/ui.py'
SESSIONS = 'claude_sessions/sessions.py'
AGENTS = 'claude_sessions/agents.py'
SKILLSCAN = 'claude_sessions/skillscan.py'
SKILLS = 'claude_sessions/skills.py'
VERSIONS = 'claude_sessions/versions.py'
DISKGC = 'claude_sessions/diskgc.py'
GATEWAY = 'claude_sessions/gateway.py'
CONNECTIONS = 'claude_sessions/connections.py'
LOOPS = 'claude_sessions/loops.py'
REVIEW = 'claude_sessions/review.py'
TRANSCRIPT = 'claude_sessions/transcript.py'
DIFFVIEW = 'claude_sessions/diffview.py'
AUTH = 'archeus/core/application/authorization.py'
CANON = 'archeus/core/execution/canonical.py'
MANAGER = 'archeus/core/execution/manager.py'
NOW = 'clients/app/src/surfaces/Now.tsx'
MISSION = 'clients/app/src/surfaces/Mission.tsx'
GRAPHVIEW = 'clients/app/src/graph/GraphView.tsx'
RELATIONS = 'clients/app/src/graph/relations.ts'
ENCODING = 'clients/app/src/graph/encoding.ts'

S = 'tests/test_r52_hunt_s.py::'
U = 'tests/test_r52_hunt_u.py::'
V = 'tests/test_r52_hunt_v.py::'
W = 'tests/test_r52_hunt_w.py::'
X = 'tests/test_r52_hunt_x.py::'
Z = 'tests/v1/unit/test_r52_hunt_z.py::'
T2240 = 'tests/v1/unit/test_r52_t2240_a.py::'
R2 = 'tests/test_r52_hunt_r2.py::'
TS2237 = 'node:test/r52-t2237.test.ts'
TS2238 = 'node:test/r52-t2238.test.ts'

MUTATIONS = [
    # ── config.models: a non-str extra id is ignored (test_r52_hunt_s.py) ──
    ('I01', 'a non-str extra model id is str()-ed into the picker (config.models)', [(CONFIG,
     "        mid = mid.strip() if isinstance(mid, str) else ''",
     "        mid = str(mid).strip()")],
     [R2 + 'test_r52_hunt_r2_b_a_non_string_extra_model_id_is_not_listed']),
    # ── ui.text_input: a non-str default starts an empty buffer ──
    ('I02', 'a non-str default is listed into the input buffer (ui.text_input)', [(UI,
     "    buf = list('' if default is None else str(default))",
     "    buf = list(default)")],
     [S + 'test_settings_headless_model_row_opens_on_a_null_value']),
    # ── ui.paths_menu._load: an unreadable file is refused, not overwritten ──
    ('I03', 'an unreadable extra-paths file reads as empty, so a save overwrites it (ui.paths_menu)', [(UI,
     "            return None     # present but unreadable: a save would overwrite it",
     "            return []")],
     [S + 'test_paths_menu_add_keeps_a_line_it_could_not_read']),
    # ── sessions: extra-paths and add-dirs read as utf-8-sig ──
    ('I04', 'extra-paths.txt read as plain utf-8, so a BOM stays on its first path (sessions.read_extra_paths)', [(SESSIONS,
     "        with open(ep, 'r', encoding='utf-8-sig', errors='replace') as f:",
     "        with open(ep, 'r', encoding='utf-8', errors='replace') as f:")],
     [S + 'test_extra_paths_keeps_the_first_line_of_a_bom_file']),
    ('I05', 'add-dirs.txt read as plain utf-8, so a BOM stays on its first path (sessions.load_add_dirs)', [(SESSIONS,
     "        with open(os.path.join(proj_folder, 'add-dirs.txt'), 'r', encoding='utf-8-sig') as f:",
     "        with open(os.path.join(proj_folder, 'add-dirs.txt'), 'r', encoding='utf-8') as f:")],
     [S + 'test_add_dirs_keeps_the_first_line_of_a_bom_file']),
    # ── agents: the description rewrite consumes block-scalar continuation lines ──
    ('I06', 'a block-scalar description keeps its continuation lines after a rewrite (agents._with_description)', [(AGENTS,
     r"        fm = re.sub(r'(?m)^description:[^\r\n]*(?:\r?\n[ \t]+[^\r\n]*)*', lambda _m: line, fm, count=1)",
     r"        fm = re.sub(r'(?m)^description:[^\r\n]*', lambda _m: line, fm, count=1)")],
     [U + 'test_description_rewrite_drops_a_block_scalar_continuation']),
    ('I07', 'a library agent copied to a project is read as plain utf-8 (agents.sync_project_agents)', [(AGENTS,
     "            with open(src, encoding='utf-8-sig', errors='surrogateescape', newline='') as f:",
     "            with open(src, encoding='utf-8', errors='surrogateescape', newline='') as f:")],
     [U + 'test_routed_sync_strips_model_from_a_bom_agent']),
    # ── skillscan._read: a UTF-16 BOM file is also read as UTF-16 ──
    ('I08', 'a UTF-16 skill file is scanned only as UTF-8 (skillscan._read)', [(SKILLSCAN,
     r"        if utf16:",
     "        if False:")],
     [U + 'test_scan_reads_a_utf16_powershell_script']),
    # ── skills.install_skill: the old copy is renamed aside, not removed ──
    ('I09', 'a skill reinstall deletes the old copy before the new one is in place (skills.install_skill)', [(SKILLS,
     "            os.replace(dest, previous)",
     "            shutil.rmtree(dest)")],
     [U + 'test_failed_replace_leaves_the_installed_skill_whole']),
    # ── skills.install_from_git: a non-UTF-8 agent refused before any write ──
    ('I10', 'a non-UTF-8 agent file raises instead of refusing the install (skills.install_from_git)', [(SKILLS,
     "                except (OSError, UnicodeDecodeError):",
     "                except UnicodeEncodeError:")],
     [U + 'test_git_install_refuses_a_non_utf8_agent_without_raising']),
    # ── versions: a cache stamped in the future is stale ──
    ('I11', 'a released() cache stamped in the future is served (versions.released)', [(VERSIONS,
     "             and 0 <= time.time() - cached['fetched'] < CACHE_TTL)",
     "             and time.time() - cached['fetched'] < CACHE_TTL)")],
     [V + 'test_r52_hunt_v_b_a_released_cache_stamped_in_the_future_is_refetched']),
    ('I12', 'a self_released() cache stamped in the future is served (versions.self_released)', [(VERSIONS,
     "             and 0 <= time.time() - cached['fetched'] < SELF_TTL)",
     "             and time.time() - cached['fetched'] < SELF_TTL)")],
     [V + 'test_r52_hunt_v_c_a_self_cache_stamped_in_the_future_is_refetched']),
    # ── diskgc: links and junctions are not walked ──
    ('I13', 'the prune walk descends into links and junctions (diskgc._prune_tree)', [(DISKGC,
     "        dirs[:] = [d for d in dirs if _real_child(root, d)]",
     "        dirs[:] = [d for d in dirs]")],
     [V + 'test_r52_hunt_v_d_dry_run_does_not_count_files_behind_a_junction']),
    ('I14', 'a junction counts as a real child folder (diskgc._real_child)', [(DISKGC,
     "        == os.path.normcase(os.path.join(os.path.realpath(parent), n)))",
     "        == os.path.normcase(os.path.join(os.path.realpath(parent), n)) or True)")],
     [V + 'test_r52_hunt_v_d_dry_run_does_not_count_files_behind_a_junction']),
    # ── sessions: each response id counted once, and the stats schema is 3 ──
    ('I15', 'every line of a split response is counted, not once (sessions._parse_session)', [(SESSIONS,
     "        rid = _response_id(obj) if harness == _harnesses.DEFAULT else ''",
     "        rid = ''")],
     [V + 'test_r52_hunt_v_a_one_response_split_over_lines_counts_its_usage_once']),
    ('I16', 'a response id that is not a string is accepted (sessions._response_id)', [(SESSIONS,
     "    return mid if obj.get('type') == 'assistant' and isinstance(mid, str) else ''",
     "    return mid if obj.get('type') == 'assistant' else ''")],
     [R2 + 'test_r52_hunt_r2_c_a_non_string_response_id_does_not_break_the_count']),
    ('I17', 'the stats cache schema is 2, so a schema-2 cache entry is reused (sessions._STATS_SCHEMA)', [(SESSIONS,
     "_STATS_SCHEMA = 5",
     "_STATS_SCHEMA = 2")],
     [R2 + 'test_r52_hunt_r2_d_a_stats_cache_from_an_older_schema_is_not_served']),
    # ── gateway: a stalled client times out; full-stop variants fold to a dot ──
    ('I18', 'the gateway handler has no client socket timeout (gateway._Handler.timeout)', [(GATEWAY,
     "    timeout = 30",
     "    timeout = None")],
     [X + 'test_gateway_handler_has_a_client_socket_timeout']),
    ('I19', 'a full-width ideographic or halfwidth full stop is not folded to a dot (gateway.target_error)', [(GATEWAY,
     "        host = host.translate(_FULL_STOPS).encode('idna').decode('ascii').lower()",
     "        host = host.encode('idna').decode('ascii').lower()")],
     [X + 'test_gateway_target_refuses_full_stop_variants_of_anthropic_hosts']),
    # ── connections.render_html: one pass, so a placeholder name is not rescanned ──
    ('I20', 'the graph page fills its placeholders in sequence, so a node name is rescanned (connections.render_html)', [(CONNECTIONS,
     "    return re.sub('|'.join(map(re.escape, subs)), lambda m: subs[m.group(0)], _HTML_TEMPLATE)",
     "    out = _HTML_TEMPLATE\n"
     "    for k, v in subs.items():\n"
     "        out = out.replace(k, v)\n"
     "    return out")],
     [X + 'test_graph_page_keeps_a_node_named_like_a_placeholder']),
    # ── loops._cron_write: a failed crontab listing refuses the write ──
    ('I21', 'a failed crontab -l is read as an empty crontab and overwritten (loops._cron_write)', [(LOOPS,
     "    if r.returncode and not re.match(r'(crontab: )?no crontab', (r.stderr or '').strip().lower()):",
     "    if False:")],
     [W + 'test_a_failed_crontab_listing_is_refused_and_nothing_is_written']),
    # ── review.render_lines and transcript.metadata_lines: fields pass render.clean ──
    ('I22', 'a review category is written to the frame without render.clean (review.render_lines)', [(REVIEW,
     "        cat = render.clean(f.get('category', ''))",
     "        cat = f.get('category', '')")],
     [W + 'test_review_lines_carry_no_escape_from_a_model_field[category]']),
    ('I23', 'a session model name is written to the info header without render.clean (transcript.metadata_lines)', [(TRANSCRIPT,
     "render.clean(', '.join(str(m) for m in stats.get('models') or []))",
     "', '.join(str(m) for m in stats.get('models') or [])")],
     [W + 'test_session_info_header_carries_no_escape[stats0]']),
    # ── diffview._read_index: the index is read through jsonstore.load ──
    ('I24', 'the change index is read with plain json, so a damaged index is not kept aside (diffview._read_index)', [(DIFFVIEW,
     "    data = jsonstore.load(os.path.join(d, _INDEX), default=[], expect=list, quarantine=quarantine)",
     "    data = json.load(open(os.path.join(d, _INDEX), encoding='utf-8')) if os.path.exists(os.path.join(d, _INDEX)) else []")],
     [W + 'test_recording_a_change_keeps_a_damaged_index_on_disk']),
    # ── authorization._expiry: a timestamp past the calendar is a ValueError ──
    ('I25', 'a timestamp past the UTC calendar escapes as OverflowError (authorization._expiry)', [(AUTH,
     "    except (AttributeError, ValueError, OverflowError):",
     "    except (AttributeError, ValueError):")],
     [Z + 'test_an_expiry_at_the_edge_of_the_calendar_is_a_value_error']),
    # ── canonical: the held file command keeps its operand paths ──
    ('I26', 'a held file command drops its operand paths (canonical.canonicalise_hook)', [(CANON,
     "                        paths = (_paths([t.text for t in tokens[1:]], ctx)",
     "                        paths = (None")],
     [T2240 + 'test_f2_held_file_command_carries_its_operands']),
    ('I27', 'an operand no OS can open is not caught on a held file command (canonical)', [(CANON,
     "                    except (OSError, ValueError):",
     "                    except ZeroDivisionError:")],
     [R2 + 'test_r52_hunt_r2_e_an_operand_no_os_can_open_keeps_the_held_action']),
    # ── manager._pressure: an unknown window is asked again on the next report ──
    ('I28', 'an unknown window is never asked for (manager._pressure)', [(MANAGER,
     "        if p['window'] is None:",
     "        if False:")],
     [T2240 + 'test_f6_unknown_window_is_asked_again_on_the_next_report']),
    # ── manager._window: a model offer with no context window is not a window ──
    ('I36', 'a model offer with no context window counts toward the smallest window (manager._window)', [(MANAGER,
     "                 if not isinstance(m, str) and m.context_window}",
     "                 if not isinstance(m, str)}")],
     [R2 + 'test_r52_hunt_r2_a_model_with_no_window_is_not_the_smallest_window']),
    # ── manager.line_of: a tool with no command or path shows its key names only ──
    ('I29', 'a tool line with no command or path shows its whole input (manager.line_of)', [(MANAGER,
     "            what = what.get('command') or what.get('file_path') or ','.join(sorted(what))",
     "            what = what.get('command') or what.get('file_path') or str(what)")],
     [T2240 + 'test_f7_tool_line_without_command_or_path_names_keys_only']),
    # ── clients/app: estop gate, prefills, chip group, tier, edge words, attributes ──
    ('I30', 'the emergency stop button shows before Core says it is armed (Now.ChatEstop)', [(NOW,
     "      {st.data?.armed === true ? (",
     "      {st.data?.armed !== false ? (")],
     [TS2237]),
    ('I31', 'the routing preferences open blank, not with the saved lists (Mission.ResourcePreferences)', [(MISSION,
     "    const p = (m.resource_preferences ?? {}) as Prefs;",
     "    const p = {} as Prefs;")],
     [TS2237]),
    ('I32', 'the relationship chip group hides while a chip filter is set (GraphView)', [(GRAPHVIEW,
     "        {rels.length > 1 || only ? (",
     "        {rels.length > 1 ? (")],
     [TS2238]),
    ('I33', 'an unknown edge tier is read as a tier and recedes like a suggested edge (relations.tierOf)', [(RELATIONS,
     "  return Object.hasOwn(TIER_WORD, e.tier) ? (e.tier as Tier) : null;",
     "  return e.tier as Tier;")],
     [TS2238]),
    ('I34', 'a relations edge with no rel is named "undefined" (relations.edgeWords)', [(RELATIONS,
     "  if (field.startsWith('relations.')) return typeof rel !== 'string' ? field : holder ? rel : `${rel} (from)`;",
     "  if (field.startsWith('relations.')) return typeof rel !== 'string' ? (rel as unknown as string) : holder ? rel : `${rel} (from)`;")],
     [TS2238]),
    ('I35', 'a non-numeric eliminated attribute adds a count line (encoding.attrsText)', [(ENCODING,
     "    if (k === 'eliminated' && !Number.isFinite(v)) continue;",
     "    if (k === 'eliminated' && false) continue;")],
     [TS2238]),
]


if __name__ == '__main__':
    mutate_p18.MUTATIONS = MUTATIONS
    sys.exit(mutate_p18.run(sys.argv[1:]))
