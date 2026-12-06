"""fyq774 OWNER pin: codex.launch_argv keeps an option-shaped add-dir and cwd as list items
(test_gaps27_cs_harnesses_a.py pins that ruling). Guarding them with launch._value, as the
Claude builder does, changes the pinned behaviour, so it waits for the owner.
"""

import pytest

from claude_sessions import codex


@pytest.mark.xfail(strict=True, reason='OWNER: codex add-dir/cwd unguarded; pin test_gaps27_cs_harnesses_a.py')
def test_codex_launch_refuses_option_shaped_add_dir_and_cwd():
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex.exe', 'new', {'add_dirs': ['-x']}, '')
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex.exe', 'new', {}, '-x')
