"""R52 probe: a settings file with a repeated key is refused with a reason that names the repeated
key, not the generic 'not JSON' (harnesses/sources.py _parse, commit 9fbd742a)."""

import pytest

from archeus.harnesses import sources


def test_a_settings_file_with_a_repeated_key_says_so(tmp_path):
    f = tmp_path / 'settings.json'
    f.write_text('{"mcpServers": {"a": {}}, "mcpServers": {"b": {}}}', encoding='utf-8')
    got, reason = sources._json(str(f))
    assert got is None
    assert 'repeated' in reason
