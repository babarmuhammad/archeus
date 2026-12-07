"""T-2558 F2: the print child's config-write check must count only the print child's own writes.

The config-dir snapshot used to be taken before the --version child ran, so a write made by
that child made a print child that wrote nothing look like a started CLI (PASS without evidence)."""
import json

from tools.pv20_appc import nd0_probe as P
from v1.unit.test_nd0_probe import OWNER, FakeBindings, real_cli


class VersionWritesConfig(FakeBindings):
    def create_suspended(self, argv, env, cwd, sid, stdout_path):
        if argv[1] == '--version':
            (self.root / 'config' / 'version-cache.json').write_text('{}')
        return super().create_suspended(argv, env, cwd, sid, stdout_path)


def test_print_child_that_wrote_nothing_is_not_credited_with_the_version_child_write(
        tmp_path, monkeypatch):
    monkeypatch.setenv(P.OWNER_ENV, OWNER)
    root = tmp_path / 'AC'
    root.mkdir()
    fb = VersionWritesConfig(root, codes=(0, 0), write_print=False)
    out = tmp_path / 'rec.json'
    P.main(['--run', '--cli', str(real_cli(tmp_path)), '--out', str(out)],
           bindings_factory=lambda: fb, owner=lambda: OWNER)
    rec = json.loads(out.read_text(encoding='utf-8'))
    assert rec['print']['config_dir_written'] is False
    assert rec['print']['verdict'] == 'INCONCLUSIVE'
