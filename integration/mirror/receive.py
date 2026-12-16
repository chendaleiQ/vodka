"""Forced SSH command on the update origin. Only accept signed, versioned assets."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path('/srv/vodka-updates')
KEY = bytes.fromhex('33b138476fce9fad82cbae1f60e84d80ad5858e796d9e9c4881ef760e8302f13')
TAG = re.compile(r'v1\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})')
FILES = {'vodka-win64.zip': ('size', 'sha256'), 'VODKA-Setup.exe': ('setup_size', 'setup_sha256'),
         'SHA256SUMS.txt': (None, 'sums_sha256')}
KEEP = 10
LANES = 8
INDEX_LIMIT = 2 << 20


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


@contextmanager
def atomic_file(path):
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        staged = Path(work) / 'data'
        with staged.open('wb') as tmp:
            yield tmp
            tmp.flush()
            os.fsync(tmp.fileno())
        staged.chmod(0o644)
        staged.replace(path)


def copy_exact(source, output, length, sha=None):
    while length:
        block = source.read(min(length, 256 * 1024))
        check(block)
        if sha is not None:
            sha.update(block)
        output.write(block)
        length -= len(block)


def part_size(size, lane):
    return size * (lane + 1) // LANES - size * lane // LANES


def receive_part(root, stream, out, header):
    # Only an active, signature-verified transfer can issue this random ID.
    match = re.fullmatch(rb'PART ([0-9a-f]{32}) ([0-7])\n', header)
    check(match)
    lane = int(match[2])
    work = root / ('.parts-' + match[1].decode('ascii'))
    size = int((work / 'size').read_text())
    check(1 << 20 <= size <= 256 << 20)
    # A short retry must not replace an earlier, complete part.
    with atomic_file(work / str(lane)) as tmp:
        copy_exact(stream, tmp, part_size(size, lane))
        check(not stream.read(1))
    print('OK', file=out, flush=True)


def receive_parallel(root, stream, out, relative, size, tmp, sha):
    token = secrets.token_hex(16)
    work = root / ('.parts-' + token)
    work.mkdir(mode=0o700)
    try:
        (work / 'size').write_text(str(size))
        print(f'PARALLEL {token} {relative}', file=out, flush=True)
        check(stream.readline(16) == b'DONE\n')
        for lane in range(LANES):
            with (work / str(lane)).open('rb') as part:
                copy_exact(part, tmp, part_size(size, lane), sha)
    finally:
        shutil.rmtree(work)


def sync(root, stream, out, *, line=None, parallel=False):
    if line is None:
        line = stream.readline(INDEX_LIMIT + 1)
    check(len(line) <= INDEX_LIMIT and line.endswith(b'\n'))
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
            path.parent.mkdir(mode=0o755, exist_ok=True)
            sha = hashlib.sha256()
            with atomic_file(path) as tmp:
                if parallel and size and r[size] >= 1 << 20:
                    receive_parallel(root, stream, out, relative, r[size], tmp, sha)
                else:
                    print(relative, file=out, flush=True)
                    length = int(stream.readline(16))
                    check(length == r[size] if size else 0 < length <= 65536)
                    copy_exact(stream, tmp, length, sha)
                check(sha.hexdigest() == r[hash_key])
    # The index becomes visible only after all referenced recent files exist.
    for path in (saved, index):
        with atomic_file(path) as tmp:
            tmp.write(line)
    for path in root.iterdir():
        if TAG.fullmatch(path.name) and path.name not in keep and path.is_dir():
            for name in FILES:
                (path / name).unlink(missing_ok=True)
            if not any(path.iterdir()):
                path.rmdir()
    print('OK', file=out, flush=True)


def handle(root, stream, out):
    header = stream.readline(INDEX_LIMIT + 1)
    if header.startswith(b'PART '):
        return receive_part(root, stream, out, header)
    parallel = header == b'PARALLEL\n'
    with (root / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sync(root, stream, out, line=None if parallel else header, parallel=parallel)


if __name__ == '__main__':
    os.umask(0o022)
    handle(ROOT, sys.stdin.buffer, sys.stdout)
