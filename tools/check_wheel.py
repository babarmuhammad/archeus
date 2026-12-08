"""Check a built wheel carries the V1 SPA, and that the INSTALLED package
serves it with no Node anywhere (p3.5b design gate §9, §18.2, §10 P2).

    py tools/check_wheel.py dist/archeus-X.whl                    # the archive only
    py tools/check_wheel.py dist/archeus-X.whl --python VENV_PY   # and the install

The source tree always has the files, which is why only the built artefact
can prove anything: a package-data glob that matches nothing is silent, and
this repository has shipped an empty directory that way before.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

STATIC = 'archeus/api/static/'
REFS = re.compile(r'''(?:src|href)=["']/assets/([^"']+)["']''')

RUN = r'''
import hashlib, json, os, shutil, socket, sys, tempfile, urllib.request
os.environ['ARCHEUS_HOME'] = os.path.join(tempfile.mkdtemp(), 'home')
assert shutil.which('node') is None, 'node is on PATH: the check must run without it'
from archeus.api import server
from archeus.core import runtime
assert 'site-packages' in server.STATIC_DIR, 'not the installed package: ' + server.STATIC_DIR
s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
core = runtime.Core(port=port).start()
try:
    def get(path):
        r = urllib.request.urlopen('http://127.0.0.1:%d%s' % (port, path), timeout=10)
        return r.status, dict(r.headers), r.read()
    status, headers, body = get('/')
    assert status == 200 and b'not built' not in body, 'the installed Core has no SPA'
    assert "script-src 'self'" in headers['Content-Security-Policy']
    expect = json.loads(sys.argv[1])
    for name, digest in expect.items():
        status, headers, data = get('/assets/' + name)
        assert status == 200 and data, name
        assert hashlib.sha256(data).hexdigest() == digest, 'served bytes differ from the wheel: ' + name
        if name.endswith('.js'):
            assert headers['Content-Type'].startswith('text/javascript'), headers
    print('the installed Core serves the SPA without Node:', len(expect), 'assets')
finally:
    core.stop()
'''


def _require(ok, msg):
    # not `assert`: python -O strips asserts and the archive gate would pass an empty wheel
    if not ok:
        raise AssertionError(msg)


def check_archive(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        unsafe = [n for n in names if n.startswith('/') or ':' in n
                  or '..' in n.replace('\\', '/').split('/')]
        _require(not unsafe, 'unsafe member names in the wheel: %s' % unsafe[:5])
        bad = [n for n in names if n.endswith(('.map', '.ts', '.tsx', '/.gitignore'))
               or 'node_modules' in n or n.startswith('clients/')]
        _require(not bad, 'the wheel ships sources, maps or node_modules: %s' % bad[:5])
        _require(STATIC + 'index.html' in names, 'the wheel has no %sindex.html' % STATIC)
        html = z.read(STATIC + 'index.html').decode('utf-8')
        for root in ('sw.js', 'manifest.webmanifest'):
            _require(STATIC + root in names, 'the wheel has no %s%s' % (STATIC, root))
        icons = [i['src'].lstrip('/') for i in
                 json.loads(z.read(STATIC + 'manifest.webmanifest'))['icons']]
    lost = [i for i in icons if STATIC + i not in names]
    _require(not lost, 'the manifest names icons the wheel lacks: %s' % lost)
    refs = sorted(set(REFS.findall(html)))
    _require(any(r.endswith('.js') for r in refs), 'index.html references no script')
    missing = [r for r in refs if STATIC + 'assets/' + r not in names]
    _require(not missing, 'index.html references assets the wheel lacks: %s' % missing)
    _require(not re.search(r'<script\b[^>]*>\s*[^<\s]', html), 'inline script in index.html')
    print('%s: index.html and its %d assets, no maps, sources or node_modules'
          % (os.path.basename(path), len(refs)))
    return refs


def without_node(env):
    pathext = next((v for k, v in env.items() if k.upper() == 'PATHEXT'), '')
    exts = [''] + (pathext or '.COM;.EXE;.BAT;.CMD').lower().split(';')
    keep = [d for d in env.get('PATH', '').split(os.pathsep)
            if d and not any(os.path.isfile(os.path.join(d, n + e))
                             for n in ('node', 'npm') for e in exts)]
    # Windows keeps the key as 'Path' in os.environ: one PATH key, whatever its case.
    # PYTHONOPTIMIZE is dropped too: the child's bare asserts would be stripped and it
    # would report a broken install as installed. The PYTHON* path variables would let a
    # source tree or a fake package shadow the installed archeus the child must import.
    drop = ('PATH', 'PYTHONOPTIMIZE', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP',
            'PYTHONUSERBASE')
    return dict({k: v for k, v in env.items() if k.upper() not in drop},
                PATH=os.pathsep.join(keep))


def main(argv):
    wheel = argv[0]
    refs = check_archive(wheel)
    if '--python' in argv:
        i = argv.index('--python')
        if i + 1 == len(argv):
            raise SystemExit('--python needs the path of the venv python')
        py = os.path.abspath(argv[i + 1])    # it runs from elsewhere
        if not os.path.isfile(py):
            raise SystemExit('--python: no such file: %s' % py)
        with zipfile.ZipFile(wheel) as z:
            digests = {r: hashlib.sha256(z.read(STATIC + 'assets/' + r)).hexdigest()
                       for r in refs}
        r = subprocess.run([py, '-c', RUN, json.dumps(digests)], cwd=tempfile.gettempdir(),
                           env=without_node(os.environ), capture_output=True, text=True,
                           errors='replace', timeout=120)
        sys.stdout.reconfigure(errors='backslashreplace')    # child output may hold any text
        sys.stderr.reconfigure(errors='backslashreplace')
        sys.stdout.write(r.stdout)
        if r.returncode:
            sys.stderr.write(r.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
