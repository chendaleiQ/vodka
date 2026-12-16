"""Sign stable GitHub Releases and push missing assets over a pinned SSH connection."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = 'https://codex-reset.opentunnel.asia/vodka-updates'
REPO = 'chendaleiQ/vodka'
INDEX = 'vodka-index.json'
LATEST = f'https://github.com/{REPO}/releases/latest/download/{INDEX}'
ASSETS = {'vodka-win64.zip': ('size', 'sha256'), 'VODKA-Setup.exe': ('setup_size', 'setup_sha256'),
          'SHA256SUMS.txt': (None, 'sums_sha256')}
TAG = re.compile(r'v1\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def manifest(releases):
    records, assets = {}, {}
    for release in releases:
        tag = release['tag_name']
        match = TAG.fullmatch(tag)
        if not match or release['draft'] or release['prerelease']:
            continue
        version = tuple(map(int, match.groups()))
        require(max(version) <= 65535 and version not in records, 'Invalid release ' + tag)
        row = dict(tag=tag, name=release['name'] or tag, notes=release['body'] or '')
        for name, (size, digest) in ASSETS.items():
            asset, = [a for a in release['assets'] if a['name'] == name]
            url = f'https://github.com/{REPO}/releases/download/{tag}/{name}'
            require(asset['browser_download_url'] == url and asset['state'] == 'uploaded',
                    'Invalid asset URL or state for ' + name)
            require(0 < asset['size'] <= (256 << 20 if size else 65536), 'Invalid asset size')
            require(re.fullmatch('sha256:[0-9a-f]{64}', asset['digest'] or ''), 'Missing GitHub SHA-256')
            row[digest] = asset['digest'][7:]
            if size:
                row[size] = asset['size']
            assets[f'{tag}/{name}'] = (asset['size'], row[digest])
        records[version] = row
    require(0 < len(records) <= 100, 'No stable releases or too many releases')
    rows = [records[key] for key in sorted(records, reverse=True)]
    return dict(schema=1, releases=rows), assets


def sign(doc, key):
    payload = json.dumps(doc, separators=(',', ':'), ensure_ascii=False)
    # Ed25519 needs a seekable input with a known length.
    with tempfile.NamedTemporaryFile() as f:
        f.write(payload.encode())
        f.seek(0)
        sig = subprocess.check_output(['openssl', 'pkeyutl', '-sign', '-rawin', '-inkey', key, '-in', f.name])
    require(len(sig) == 64, 'Expected an Ed25519 signature')
    line = json.dumps(dict(payload=payload, signature=sig.hex()), ensure_ascii=False).encode() + b'\n'
    require(len(line) <= 2 << 20, 'Index too large')
    return line


def verify(index, tag):
    require(TAG.fullmatch(tag), 'Invalid tag')
    require(len(index) <= 2 << 20, 'Index too large')
    envelope = json.loads(index)
    with tempfile.TemporaryDirectory() as work:
        sig, data = Path(work) / 'signature', Path(work) / 'payload'
        sig.write_bytes(bytes.fromhex(envelope['signature']))
        data.write_bytes(envelope['payload'].encode())
        subprocess.run(['openssl', 'pkeyutl', '-verify', '-rawin', '-pubin',
                        '-inkey', Path(__file__).with_name('index.pub'), '-sigfile', sig,
                        '-in', data], check=True)
    doc = json.loads(envelope['payload'])
    require(doc['schema'] == 1 and doc['releases'][0]['tag'] == tag, 'Mirror is behind')
    return doc


def check_backup(index):
    backup = subprocess.check_output(['curl', '-fsSL', '--proto', '=https', '--max-redirs', '5',
                                      '--max-time', '20', '--max-filesize', '2097152', LATEST])
    require(backup == index, 'GitHub release index differs from the signed index')


def probe(tag):
    """Check both public copies and newest files before skipping a scheduled sync."""
    index = subprocess.check_output(['curl', '-fsS', '--max-time', '12', '--max-filesize', '2097152',
                                     ROOT + '/index.json'])
    verify(index, tag)
    check_backup(index)
    for name in ASSETS:
        status = subprocess.check_output(['curl', '-fsSI', '--max-time', '12', '-o', os.devnull,
                                          '-w', '%{http_code}', f'{ROOT}/{tag}/{name}'])
        require(status == b'200', 'Mirror asset unavailable')


def publish_backup(path, tag):
    index = path.read_bytes()
    doc = verify(index, tag)
    # The release may have advanced since signing. Never replace an asset based
    # on a failed download or a stale latest/download redirect.
    latest = json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/releases/latest']))
    require(manifest([latest])[0]['releases'] == doc['releases'][:1], 'Latest release changed')
    existing = [a for a in latest['assets'] if a['name'] == INDEX]
    require(len(existing) <= 1, 'Ambiguous release index')
    command = ['gh', 'release', 'upload', tag, str(path), '-R', REPO]
    if existing:
        asset = existing[0]
        if asset['state'] == 'uploaded':
            digest = asset['digest'] or ''
            require(re.fullmatch('sha256:[0-9a-f]{64}', digest), 'Missing release index digest')
            if digest == 'sha256:' + hashlib.sha256(index).hexdigest():
                return
        else:
            require(asset['state'] == 'starter', 'Unexpected release index state')
        command.append('--clobber')
    subprocess.run(command, check=True)


def upload(process, index, assets, directory):
    process.stdin.write(index)
    process.stdin.flush()
    pending = assets.copy()
    while True:
        request = process.stdout.readline(256).decode('ascii').strip()
        if request == 'OK':
            return
        require(request in pending, 'Invalid or interrupted upload request')
        size, expected = pending.pop(request)
        tag, name = request.split('/')
        path = directory / tag / name
        if not path.is_file():
            path.parent.mkdir(exist_ok=True, parents=True)
            # A failed attempt cannot leave a partial archive for the next retry.
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                subprocess.run(['gh', 'release', 'download', tag, '-R', REPO, '-p', name,
                                '-D', tmp], check=True)
                candidate = Path(tmp) / name
                require(candidate.stat().st_size == size and
                        hashlib.sha256(candidate.read_bytes()).hexdigest() == expected,
                        'Invalid GitHub download for ' + request)
                candidate.replace(path)
        require(path.stat().st_size == size, 'Unexpected size for ' + request)
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected, 'Digest mismatch for ' + request)
        print('Uploading', request, flush=True)
        process.stdin.write(f'{size}\n'.encode())
        process.stdin.write(data)
        process.stdin.flush()
        del data


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--probe', metavar='TAG')
    mode.add_argument('--sign', type=Path, metavar='KEY')
    mode.add_argument('--backup', action='store_true')
    mode.add_argument('--credentials', type=Path)
    parser.add_argument('--directory', type=Path)
    args = parser.parse_args()
    if args.probe:
        return probe(args.probe)
    if not args.directory:
        parser.error('--directory required for publication')
    head = 'v' + json.loads(Path('integration/upstreams.json').read_bytes())['version']
    path = args.directory / INDEX
    if args.backup:
        return publish_backup(path, head)
    releases = json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/releases?per_page=100']))
    doc, assets = manifest(releases)
    require(doc['releases'][0]['tag'] == head,
            'GitHub latest stable version differs from the verified integration')
    if args.sign:
        index = sign(doc, args.sign)
        verify(index, head)
        args.directory.mkdir(parents=True, exist_ok=True)
        path.write_bytes(index)
        return
    keys = args.credentials
    index = path.read_bytes()
    require(verify(index, head) == doc, 'Release list changed since signing')
    host = os.environ['MIRROR_HOST']
    require(re.fullmatch(r'[a-zA-Z0-9.\-]+', host), 'Invalid host')
    cmd = ['ssh', '-T', '-F', '/dev/null', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'IdentitiesOnly=yes', '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=15',
           '-o', 'HostKeyAlias=vodka-origin', '-o', f'UserKnownHostsFile={keys}/known_hosts',
           '-i', str(keys / 'upload'), 'vodka-publish@' + host]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        upload(process, index, assets, args.directory)
        process.stdin.close()
        require(process.wait(timeout=20) == 0, 'Origin rejected publication')
    print('Published', head, 'with', len(doc['releases']), 'releases')


if __name__ == '__main__':
    main()
