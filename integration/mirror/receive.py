"""Forced SSH command on the update origin. Only accept signed, versioned assets."""
import concurrent.futures
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import sys
import tempfile
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path('/srv/vodka-updates')
KEY = bytes.fromhex('33b138476fce9fad82cbae1f60e84d80ad5858e796d9e9c4881ef760e8302f13')
TAG = re.compile(r'v1\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})')
FILES = {'vodka-win64.zip': ('size', 'sha256'), 'VODKA-Setup.exe': ('setup_size', 'setup_sha256'),
         'SHA256SUMS.txt': (None, 'sums_sha256')}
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


def release_target(relative, context):
    for _ in range(3):
        github = http.client.HTTPSConnection('github.com', timeout=10, context=context)
        try:
            github.request('GET', '/chendaleiQ/vodka/releases/download/' + relative,
                           headers={'User-Agent': 'VODKA-Release-Mirror'})
            response = github.getresponse()
            target = urlsplit(response.getheader('Location', ''))
            if (response.status in (301, 302, 307, 308) and target.scheme == 'https'
                    and target.netloc in ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')):
                return target
        except (OSError, http.client.HTTPException):
            pass
        finally:
            github.close()
    raise OSError('Could not resolve release asset')


def fetch_asset(relative, size, expected, seconds=390):
    """Only use the signed release path. Resume interrupted ranges independently."""
    tag, name = relative.split('/')
    check(TAG.fullmatch(tag) and name in FILES)
    deadline = time.monotonic() + seconds
    context = ssl.create_default_context()
    target = release_target(relative, context)
    span = 256 * 1024

    def part(offset):
        end = min(size, offset + span) - 1
        wanted = end - offset + 1
        data = bytearray()
        for _ in range(7):
            if time.monotonic() >= deadline:
                break
            start = offset + len(data)
            connection = http.client.HTTPSConnection(target.netloc, timeout=12, context=context)
            try:
                connection.request('GET', target.path + '?' + target.query, headers={
                    'Range': f'bytes={start}-{end}', 'User-Agent': 'VODKA-Release-Mirror'})
                response = connection.getresponse()
                if response.status in (429, 403):
                    raise ValueError('Release asset unavailable')
                if response.status != 206:
                    continue
                check(response.getheader('Content-Range') == f'bytes {start}-{end}/{size}')
                while len(data) < wanted and time.monotonic() < deadline:
                    block = response.read1(min(65536, wanted - len(data)))
                    if not block:
                        break
                    data.extend(block)
                if len(data) == wanted:
                    return data
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
        raise OSError('Incomplete release range')

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        data = b''.join(pool.map(part, range(0, size, span)))
    check(len(data) == size and hashlib.sha256(data).hexdigest() == expected)
    return data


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
            if size and r[size] > 65536:
                # A GitHub runner sends the signed index first. Pull the large
                # assets only on publication, after authenticating the index.
                try:
                    data = fetch_asset(relative, r[size], r[hash_key])
                except (ValueError, OSError, http.client.HTTPException):
                    pass  # The same signed SSH session can still push the file.
                else:
                    store(path, data)
                    del data
                    continue
            print(relative, file=out, flush=True)
            length = int(stream.readline(16))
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
