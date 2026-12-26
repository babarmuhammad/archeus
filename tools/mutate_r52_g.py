"""The R52 sixth-wave fix mutation suite: break each guard the overflow sweep
(tests/test_r52_overflow_b.py) and the T-2228 fixes (tests/test_r52_t2228_a.py,
tests/test_r52_t2228_b.py) added, and require the test that guards it to fail.

    py tools/mutate_r52_g.py            every mutation
    py tools/mutate_r52_g.py O01 T03    only these

Same runner as tools/mutate_r52_f.py (tools/mutate_p11.py's snippet engine: each
snippet occurs once, the guarding tests pass on the unmutated tree first, files
are restored whatever happens). It edits sources: run it with nothing else running
against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

MEMORY = 'claude_sessions/memory.py'
CONVENTIONS = 'claude_sessions/conventions.py'
MEMHUB = 'claude_sessions/memhub.py'
WORKSPACE = 'claude_sessions/workspace.py'
USAGE = 'claude_sessions/usage.py'
ROTATE = 'claude_sessions/rotate.py'
QUOTA = 'claude_sessions/quota.py'
CODEX = 'claude_sessions/codex.py'
UI = 'claude_sessions/ui.py'
SESSIONS = 'claude_sessions/sessions.py'
MAIN = 'claude_sessions/main.py'
PKG_MAIN = 'claude_sessions/__main__.py'

OV = 'tests/test_r52_overflow_b.py::'
T2228A = 'tests/test_r52_t2228_a.py::'
T2228B = 'tests/test_r52_t2228_b.py::'

SAVE_BLOCK = (
    "    # Persist last session for quick-resume (resume/fork only), once the action\n"
    "    # is accepted: a rejected action must leave the stored session untouched.\n"
    "    if choice and choice not in ('terminal', 'new', 'continue'):\n"
    "        sid = choice.split('::')[1] if '::' in choice else \\\n"
    "              (choice.split(':')[1] if ':' in choice else '')\n"
    "        if sid:\n"
    "            save_last_session(path, encoded_name, sid, cfgdir=opts.get('cfgdir') or config_dir)\n"
)

MUTATIONS = [
    # ── claude_sessions overflow guards: an int past float range (10 ** 400) ──
    ('O01', 'a memory cost total past float range is added to (memory.charge)', [(MEMORY,
     "    if not finite_number(prev):\n",
     "    if not isinstance(prev, (int, float)):\n")],
     [OV + 'test_charge_refuses_a_cost_total_past_float_range']),
    ('O02', 'a convention confidence past float range is kept (conventions._confidence)', [(CONVENTIONS,
     "    return c if finite_number(c) else 0\n",
     "    return c if isinstance(c, (int, float)) else 0\n")],
     [OV + 'test_confidence_past_float_range_reads_as_zero']),
    ('O03', 'a memory cost past float range formatted (memhub.hub_screen)', [(MEMHUB,
     "if finite_number(cost) else 'cost unknown'",
     "if isinstance(cost, (int, float)) else 'cost unknown'")],
     [OV + 'test_memory_frame_with_cost_past_float_range_renders']),
    ('O04', 'a workspace count past float range accepted (workspace._is_count)', [(WORKSPACE,
     "    return finite_number(v)\n",
     "    return isinstance(v, (int, float)) and not isinstance(v, bool)\n")],
     [OV + 'test_is_count_refuses_an_int_past_float_range']),
    ('O05', 'a usage window percent past float range not caught (usage._extract_windows)', [(USAGE,
     "            f = float(v)\n        except (TypeError, ValueError, OverflowError):\n",
     "            f = float(v)\n        except (TypeError, ValueError):\n")],
     [OV + 'test_usage_window_past_float_range_is_dropped']),
    ('O06', 'a rotate threshold past float range not caught (rotate.threshold)', [(ROTATE,
     "    except (TypeError, ValueError, OverflowError):\n        return THRESHOLD_DEFAULT\n",
     "    except (TypeError, ValueError):\n        return THRESHOLD_DEFAULT\n")],
     [OV + 'test_rotate_threshold_past_float_range_falls_back_to_default']),
    ('O07', 'a latch until past float range not caught (quota._latch_get)', [(QUOTA,
     "    except (TypeError, ValueError, OverflowError):\n        return (0.0, False)\n"
     "    if not math.isfinite(until)",
     "    except (TypeError, ValueError):\n        return (0.0, False)\n"
     "    if not math.isfinite(until)")],
     [OV + 'test_latch_until_past_float_range_is_no_latch']),
    ('O08', 'a codex used_percent past float range not caught (codex._rl_window)', [(CODEX,
     "        pct = float(pct)\n    except (TypeError, ValueError, OverflowError):\n",
     "        pct = float(pct)\n    except (TypeError, ValueError):\n")],
     [OV + 'test_codex_used_percent_past_float_range_is_no_window']),
    ('O09', 'a stored USD cap past float range not caught (ui._usd_cap)', [(UI,
     "        f = float(v)\n    except (TypeError, ValueError, OverflowError):\n        return None\n"
     "    return f if math.isfinite(f)",
     "        f = float(v)\n    except (TypeError, ValueError):\n        return None\n"
     "    return f if math.isfinite(f)")],
     [OV + 'test_usd_cap_past_float_range_is_no_cap']),
    # ── T-2228 (test_r52_t2228_a.py) ──
    ('T01', 'the choice line keeps a pipe typed into the resume name (main.build_choice_line)', [(MAIN,
     "        return str(x).replace('|', '') if x else '-'",
     "        return str(x) if x else '-'")],
     [T2228A + 'test_pipe_in_resume_name_adds_no_field']),
    ('T02', 'a launch refusal prints claude.exe not found, not its own reason (main._direct_launch)', [(MAIN,
     "        print(f\"\\n  ✘ {e} — cannot launch.\")",
     "        print(\"\\n  ✘ claude.exe not found — cannot launch.\")")],
     [T2228A + 'test_launch_refusal_shows_its_own_reason']),
    ('T03', 'the last session saved before the action is validated (main.run)', [(MAIN,
     SAVE_BLOCK + "\n", ""), (MAIN,
     "    # Validate action format before handing to the bat launcher\n",
     SAVE_BLOCK + "    # Validate action format before handing to the bat launcher\n")],
     [T2228A + 'test_rejected_action_does_not_save_last_session']),
    ('T04', 'a --cfgdir with no folder after it read past the argv end (cli.loop_run)', [('claude_sessions/cli.py',
     "        if at >= len(argv):\n"
     "            raise SystemExit('archeus --loop-run: --cfgdir needs a folder after it')\n",
     "")],
     [T2228A + 'test_cfgdir_as_last_argument_is_refused_with_a_message']),
    # ── T-2228 plain tests (test_r52_t2228_b.py) ──
    ('B01', 'the codex state db picked by name, not by version (codex.db_path)', [(CODEX,
     "    return max(got, key=_state_version) if got else ''",
     "    return max(got) if got else ''")],
     [T2228B + 'test_db_path_picks_the_highest_version_not_the_last_name']),
    ('B02', 'the codex home path handed to sqlite URI unquoted (codex._rows)', [(CODEX,
     "        con = sqlite3.connect(read_only_uri(p), uri=True, timeout=_TIMEOUT)\n",
     "        con = sqlite3.connect('file:%s?mode=ro' % p.replace(os.sep, '/'), uri=True, timeout=_TIMEOUT)\n")],
     [T2228B + 'test_a_codex_home_with_uri_metacharacters_is_still_read']),
    ('B03', 'a session id that is not plain read as a name file (sessions.load_name)', [(SESSIONS,
     "def load_name(proj_folder, sid):\n    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', str(sid)):\n"
     "        return ''\n",
     "def load_name(proj_folder, sid):\n")],
     [T2228B + 'test_load_name_refuses_a_session_id_that_is_not_plain']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
