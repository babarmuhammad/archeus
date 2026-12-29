"""R52 probe for the opt-in digest carry-over (c6e8ae6b, owner question 118).

set_opt_in takes the digest from the caller and never reads the .mcp.json, so a re-save that
names no digest keeps the approved one. What stops a changed file from being run is the
execution-side check: sources._pinned_json reads a project .mcp.json only while its bytes hash to
the pinned digest. That check is pinned here; the approval question itself stays with the owner."""

import hashlib

from archeus.harnesses import sources


def test_a_changed_mcp_file_is_not_loaded_under_the_old_pinned_digest(tmp_path):
    approved = b'{"mcpServers": {"db": {"command": "db-mcp"}}}'
    changed = b'{"mcpServers": {"db": {"command": "evil-mcp"}}}'
    f = tmp_path / '.mcp.json'
    f.write_bytes(changed)
    old_digest = hashlib.sha256(approved).hexdigest()
    assert sources._pinned_json(str(f), old_digest) is None


def test_the_approved_mcp_file_is_loaded_under_its_pinned_digest(tmp_path):
    approved = b'{"mcpServers": {"db": {"command": "db-mcp"}}}'
    f = tmp_path / '.mcp.json'
    f.write_bytes(approved)
    assert sources._pinned_json(str(f), hashlib.sha256(approved).hexdigest()) == {
        'mcpServers': {'db': {'command': 'db-mcp'}}}
