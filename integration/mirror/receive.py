"""Forced SSH command on the update origin. Only accept signed, versioned assets."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path('/srv/vodka-updates')
KEY = bytes.fromhex('33b138476fce9fad82cbae1f60e84d80ad5858e796d9e9c4881ef760e8302f13')
TAG = re.compile(r'v1\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})')
FILES = {'vodka-win64.zip': ('size', 'sha256'), 'VODKA-Setup.exe': ('setup_size', 'setup_sha256'),
         'SHA256SUMS.txt': (None, 'sums_sha256')}
INCOMING = Path('/srv/vodka-incoming')
KEEP = 10


def check(condition):
    if not condition:
        raise ValueError('Invalid update stream')


def verify(line):
    envelope = json.loads(line)
    payload = envelope['payload'].encode()
    Ed25519PublicKey.from_public_bytes(KEY).verify(bytes.fromhex(envelope['signature']), payload)
    doc = json.loads(payload)
    check(doc['schema'] == 1 and 0 < len(doc['releases']) <= 100)
    previous = (65536, 0)
    for entry in doc['releases']:
        tag = TAG.fullmatch(entry['tag'])
        check(tag is not None)
        version = tuple(map(int, tag.groups()))
        check(max(version) <= 65535 and version < previous)
        previous = version
        for size, digest in FILES.values():
            check(re.fullmatch('[0-9a-f]{64}', entry[digest]))
            if size:
                check(type(entry[size]) is int and 0 < entry[size] <= 256 << 20)
    return doc['releases']


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def store(path, data):
    path.parent.mkdir(mode=0o755, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.chmod(tmp.name, 0o644)
    os.replace(tmp.name, path)


def sync(root, stream, out):
    line = stream.readline(2 * 1024 * 1024 + 1)
    check(len(line) <= 2 * 1024 * 1024 and line.endswith(b'\n'))
    entries = verify(line)
    index = root / 'index.json'
    # Keep an independently verified copy to repair a damaged public index
    # without losing the high-water mark or trusting unsigned metadata.
    saved = root / '.verified'
    previous = []
    for path in (index, saved):
        if path.exists():
            try:
                previous.append(verify(path.read_bytes()))
            except (InvalidSignature, ValueError, TypeError, KeyError, AttributeError):
                pass
    if index.exists() or saved.exists():
        check(previous)
    for current in previous:
        def order(r):
            return tuple(map(int, TAG.fullmatch(r['tag']).groups()))
        check(order(entries[0]) >= order(current[0]))
        old = {r['tag']: r for r in current}
        # Published tags are immutable, including their rollback archives.
        for r in entries:
            if r['tag'] in old:
                check(all(r[k] == old[r['tag']][k] for _, k in FILES.values()))
    keep = {r['tag'] for r in entries[:KEEP]}
    for r in entries[:KEEP]:
        for name, (size, hash_key) in FILES.items():
            relative = r['tag'] + '/' + name
            path = root / relative
            if path.is_file() and digest(path) == r[hash_key]:
                continue
            print(relative, file=out, flush=True)
            header = stream.readline(16)
            if header == b'staged\n':
                # The HTTP credential can only replace disposable staging slots.
                # The signed transaction still authenticates every byte.
                incoming = INCOMING / name
                check(not incoming.is_symlink() and incoming.is_file())
                length = incoming.stat().st_size
                check(length == r[size] if size else 0 < length <= 65536)
                with incoming.open('rb') as f:
                    data = f.read(length + 1)
            else:
                length = int(header)
                check(length == r[size] if size else 0 < length <= 65536)
                data = stream.read(length)
            check(len(data) == length and hashlib.sha256(data).hexdigest() == r[hash_key])
            store(path, data)
            del data
    # The index becomes visible only after all referenced recent files exist.
    store(saved, line)
    store(index, line)
    for path in root.iterdir():
        if TAG.fullmatch(path.name) and path.name not in keep and path.is_dir():
            for name in FILES:
                (path / name).unlink(missing_ok=True)
            if not any(path.iterdir()):
                path.rmdir()
    print('OK', file=out, flush=True)


if __name__ == '__main__':
    os.umask(0o022)
    with (ROOT / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sync(ROOT, sys.stdin.buffer, sys.stdout)
