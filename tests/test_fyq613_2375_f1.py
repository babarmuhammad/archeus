"""fyq613 2375-F1: a feed that returns a non-dict reading must not abort the candidate read.

_feed_reading_ok is the one guard every feed reading passes (resources.py caller ~428)."""
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq613_2375_')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

from archeus.core.application import resources  # noqa: E402


def test_non_dict_feed_reading_is_refused_not_raised():
    for reading in (['x'], 'x', 7):
        assert resources._feed_reading_ok(reading) is False
