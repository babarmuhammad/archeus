"""Docs are pushed to a remote: a drive path (D:\\..., C:/...) names the machine they were
written on. Placeholders such as C:\\Users\\<u> are fine; a real local path is not."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[3]
DRIVE = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z]:[\\/](?![/\\])[^\s`)\]"\']*')
PLACEHOLDER = re.compile(r'<[^>]+>|\.\.\.|…')
# a bare drive root (`D:\`) or a made-up example folder is not a machine path
EXAMPLES = {'d:/x', 'C:\\Windows\\System32\\cmd.exe', 'C:\\Program', 'D:\\', 'D:\\X', 'D:/x', 'C:\\Users\\'}


def _hits():
    for sub in ('docs/research', 'docs/architecture'):
        for p in sorted((ROOT / sub).rglob('*.md')):
            for n, line in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                for m in DRIVE.finditer(line):
                    path = m.group().rstrip('.,;:')
                    if path in EXAMPLES or PLACEHOLDER.search(path):
                        continue
                    yield '%s:%d %s' % (p.relative_to(ROOT).as_posix(), n, path)


def test_docs_name_no_local_machine_path():
    assert list(_hits()) == []
