"""`python -m claude_sessions [...]`: the same dispatch as the `archeus` console
script (cli.dispatch), so both entry points answer every verb alike.

Exists so the detached background memory worker (memory.spawn_background_worker)
can re-invoke archeus without depending on the repo-root launcher script.
"""
import sys

from .cli import dispatch

dispatch(sys.argv)
