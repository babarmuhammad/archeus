"""The R52 fourth-wave fix mutation suite: break each source fix from T-2219 and
T-2220 and require the test that guards it to fail.

    py tools/mutate_r52_e.py            every mutation
    py tools/mutate_r52_e.py E01 E05    only these

Same runner as tools/mutate_r52_d.py (tools/mutate_p11.py's snippet engine: each
snippet occurs once, the guarding tests pass on the unmutated tree first, files
are restored whatever happens). It edits sources: run it with nothing else running
against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

CLI = 'archeus/cli/main.py'
GUI = 'archeus/cli/gui.py'
CLAUDE = 'archeus/harnesses/claude_code/adapter.py'
FAKE = 'archeus/harnesses/fake.py'
DB = 'archeus/infra/db/__init__.py'
FAKE_AGENT = 'archeus/harnesses/fake_agent.py'
SOURCES = 'archeus/harnesses/sources.py'
HOOK = 'archeus/harnesses/hook.py'
T19 = 'tests/v1/unit/test_r52_t2219_a.py::'
T20 = 'tests/v1/unit/test_r52_t2220_a.py::'
PINS = 'tests/v1/unit/test_r52_mutants_e_pins.py::'

MUTATIONS = [
    ('E01', 'an unreadable discovery file named as a stopped Core (T-2219 F1)', [(CLI,
     "        if discovery.discover()[0] == 'unreadable':",
     "        if False:")],
     [T19 + 'test_F1_b_an_unreadable_discovery_file_is_not_called_not_running']),
    ('E02', 'core --open opens the browser before --remote-host is checked (T-2219 F2)', [
     (CLI,
      "    from ..api import auth\n    try:\n        hosts = [auth.remote_host(h) for h in remote_hosts]\n"
      "    except ValueError as e:\n        print(str(e), file=sys.stderr)\n        return 2\n",
      "    from ..api import auth\n"),
     (CLI,
      "    return runtime.run(port=runtime.DEFAULT_PORT, open_browser=open_browser, remote_hosts=hosts)",
      "    try:\n        hosts = [auth.remote_host(h) for h in remote_hosts]\n"
      "    except ValueError as e:\n        print(str(e), file=sys.stderr)\n        return 2\n"
      "    return runtime.run(port=runtime.DEFAULT_PORT, open_browser=open_browser, remote_hosts=hosts)")],
     [T19 + 'test_F2_a_malformed_remote_host_is_refused_before_the_browser_opens']),
    ('E03', 'a tray notice row that is not an object is read (T-2219 F4)', [(GUI,
     "if isinstance(e, dict) and isinstance(e.get('seq'), int)]",
     "if isinstance(e.get('seq'), int)]")],
     [T19 + 'test_F4_b_a_non_object_event_does_not_raise']),
    ('E04', 'a tray notice row without an int seq is read (T-2219 F4)', [(GUI,
     "if isinstance(e, dict) and isinstance(e.get('seq'), int)]",
     "if isinstance(e, dict)]")],
     [T19 + 'test_F4_a_newest_event_without_a_seq_does_not_raise']),
    ('E05', 'the claude start writes its config before the spawn marker check (T-2220 F1)', [(CLAUDE,
     "        base.check_spawnable(spec)\n",
     "")],
     [T20 + 'test_r52_t2220_a_refused_claude_start_writes_no_config']),
    ('E06', 'the fake start builds its argv before the spawn marker check (T-2220 F1)', [(FAKE,
     "    def start(self, spec, step=0):\n        base.check_spawnable(spec)\n",
     "    def start(self, spec, step=0):\n")],
     [PINS + 'test_fake_start_refuses_a_spawn_marker_before_it_builds_argv']),
    ('E07', 'a read connection whose ROLLBACK failed is pooled (T-2220 F2)', [(DB,
     "            if self._closed or not clean:",
     "            if self._closed:")],
     [T20 + 'test_r52_t2220_a_failed_rollback_does_not_pool_the_connection']),
    ('E08', 'a fake Write of an absolute path is written (T-2220 F3)', [(FAKE_AGENT,
     "    if path[:1] in ('/', os.sep) or os.path.splitdrive(path)[0]:",
     "    if os.path.splitdrive(path)[0]:")],
     [PINS + 'test_fake_write_refuses_an_absolute_path_without_opening_it']),
    ('E09', 'a fake Write of a drive-relative path is written (T-2220 F3)', [(FAKE_AGENT,
     "    if path[:1] in ('/', os.sep) or os.path.splitdrive(path)[0]:",
     "    if path[:1] in ('/', os.sep):")],
     [PINS + 'test_fake_write_refuses_a_drive_relative_path_without_opening_it']),
    ('E10', 'a cut keeps the first items in order, not the loaded ones (T-2220 F6)', [(SOURCES,
     "'items': [items[i] for i in kept], 'truncated'",
     "'items': items[:MAX_ITEMS], 'truncated'")],
     [T20 + 'test_r52_t2220_a_truncation_keeps_the_loaded_mcp_server']),
    ('E11', 'a cut keeps an unloaded item over a not_excludable one (T-2220 F6)', [(SOURCES,
     "items[i]['status'] != 'not_excludable'))",
     "False))")],
     [PINS + 'test_a_cut_keeps_a_not_excludable_item_over_an_unloaded_one']),
    ('E12', 'precompact.json written in place, not through a tmp file (T-2220 F7)', [(HOOK,
     "tmp = os.path.join(box, '%s.%d.tmp' % (name, os.getpid()))",
     "tmp = os.path.join(box, name)"),
     (HOOK,
      "os.replace(tmp, os.path.join(box, name))",
      "pass")],
     [T20 + 'test_r52_t2220_a_precompact_record_survives_a_torn_write']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
