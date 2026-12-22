"""Content-addressed blobs: `<ARCHEUS_HOME>/artifacts/ab/cd/<sha256>` (domain-model §7.9).

The address IS the content's sha256, so a blob is immutable, writing the same
bytes twice stores them once, and a reader can verify what it got. A blob is
written under a temporary name and renamed into place, so a crash never leaves
a partial file at a real address. Files only: the `Artifact` row that describes
a blob (media type, producer, label) arrives with the first phase that records
one, in the same command as the event that produced it.
"""

import contextlib
import hashlib
import os
import re
import threading
import time

from .. import paths

_SHA = re.compile(r'[0-9a-f]{64}')
_REPLACE_TRIES = 5


def root(home=None):
    return os.path.join(paths.archeus_home() if home is None else home, 'artifacts')


def path_for(sha, home=None):
    if not (isinstance(sha, str) and _SHA.fullmatch(sha)):
        raise ValueError('not a sha256: %r' % (sha,))
    return os.path.join(root(home), sha[:2], sha[2:4], sha)


def _intact(path, sha):
    try:
        digest = hashlib.sha256()
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                digest.update(chunk)
        return digest.hexdigest() == sha
    except OSError:
        return False


def intact(sha, home=None):
    try:
        return _intact(path_for(sha, home), sha)
    except ValueError:
        return False


def put(data, home=None):
    """Store *data* (bytes); returns its sha256. A blob already at the address
    is kept only while its bytes still hash to it, else the same bytes replace it."""
    sha = hashlib.sha256(data).hexdigest()
    dest = path_for(sha, home)
    if not _intact(dest, sha):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = '%s.%d.%d.tmp' % (dest, os.getpid(), threading.get_ident())
        try:
            fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | getattr(os, 'O_BINARY', 0),
                         0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(_REPLACE_TRIES):
                try:
                    os.replace(tmp, dest)
                    break
                except OSError:
                    # on Windows a rename onto dest fails while another writer or a
                    # reader holds it open; the same bytes are already published, so
                    # the put still succeeds. Otherwise retry for a moment.
                    if _intact(dest, sha):
                        with contextlib.suppress(OSError):    # the finally below retries it
                            os.remove(tmp)
                        break
                    if attempt == _REPLACE_TRIES - 1:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        finally:
            with contextlib.suppress(OSError):
                os.remove(tmp)
    return sha


def get(sha, home=None):
    """The bytes at *sha*, verified: a blob that no longer hashes to its
    address is reported, never returned."""
    with open(path_for(sha, home), 'rb') as f:
        data = f.read()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError('artifact %s is corrupt on disk' % sha)
    return data
