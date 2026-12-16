"""Sign stable GitHub Releases and push missing assets over a pinned SSH connection."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys
from threading import Timer

ROOT = 'https://codex-reset.opentunnel.asia/vodka-updates'
REPO = 'chendaleiQ/vodka'
KEEP = 10  # Matches the origin's retention. Every advertised version must be downloadable.
LANES = 8
PART_TIMEOUT = 360
REPLY_TIMEOUT = 90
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
    rows = [records[key] for key in sorted(records, reverse=True)[:KEEP]]
    kept = {row['tag'] for row in rows}
    return dict(schema=1, releases=rows), {
        path: value for path, value in assets.items() if path.split('/')[0] in kept
    }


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


def probe(tag):
    """Check the public signature and newest files before skipping a scheduled sync."""
    require(TAG.fullmatch(tag), 'Invalid tag')
    curl = ['curl', '-fsS', '--max-time', '12', '--max-filesize', '2097152']
    envelope = json.loads(subprocess.check_output([*curl, ROOT + '/index.json']))
    with tempfile.TemporaryDirectory() as work:
        sig, data = Path(work) / 'signature', Path(work) / 'payload'
        sig.write_bytes(bytes.fromhex(envelope['signature']))
        data.write_bytes(envelope['payload'].encode())
        subprocess.run(['openssl', 'pkeyutl', '-verify', '-rawin', '-pubin',
                        '-inkey', Path(__file__).with_name('index.pub'), '-sigfile', sig,
                        '-in', data], check=True)
    doc = json.loads(envelope['payload'])
    require(doc['schema'] == 1 and doc['releases'][0]['tag'] == tag, 'Mirror is behind')
    for name in ASSETS:
        status = subprocess.check_output(['curl', '-fsSI', '--max-time', '12', '-o', os.devnull,
                                          '-w', '%{http_code}', f'{ROOT}/{tag}/{name}'])
        require(status == b'200', 'Mirror asset unavailable')


async def send_parts(cmd, token, data):
    async def send(lane):
        start, end = len(data) * lane // LANES, len(data) * (lane + 1) // LANES
        frame = f'PART {token} {lane}\n'.encode() + data[start:end]
        for _ in range(2):
            child = await asyncio.create_subprocess_exec(*cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                reply, _ = await asyncio.wait_for(child.communicate(frame), PART_TIMEOUT)
                if child.returncode == 0 and reply == b'OK\n':
                    return
            except asyncio.TimeoutError:
                pass
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
        raise ValueError(f'Origin did not accept upload lane {lane}')

    # asyncio.run cancels the remaining lanes on the first unrecoverable failure.
    await asyncio.gather(*(send(lane) for lane in range(LANES)))


def upload(process, index, assets, directory, cmd=None):
    if cmd:
        process.stdin.write(b'PARALLEL\n')
    process.stdin.write(index)
    process.stdin.flush()
    pending = assets.copy()
    while True:
        # The main channel is intentionally quiet while the lanes are sending.
        timer = Timer(REPLY_TIMEOUT, process.kill) if isinstance(process, subprocess.Popen) else None
        if timer:
            timer.start()
        try:
            line = process.stdout.readline(256).decode('ascii')
        finally:
            if timer:
                timer.cancel()
        require(line.endswith('\n'), 'Interrupted upload request')
        request = line[:-1]
        if request == 'OK':
            return
        parallel = re.fullmatch(r'PARALLEL ([0-9a-f]{32}) (\S+)', request)
        if parallel:
            request = parallel[2]
        require(request in pending, 'Invalid or interrupted upload request')
        size, expected = pending.pop(request)
        if parallel:
            require(cmd and size >= 1 << 20, 'Invalid parallel upload request')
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
        if parallel:
            asyncio.run(send_parts(cmd, parallel[1], data))
            process.stdin.write(b'DONE\n')
        else:
            process.stdin.write(f'{size}\n'.encode())
            process.stdin.write(data)
        process.stdin.flush()
        del data


def transfer(cmd, index, assets, directory):
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            upload(process, index, assets, directory, cmd)
            process.stdin.close()
            require(process.wait(timeout=20) == 0, 'Origin rejected publication')
        except BaseException:
            # The receiver may still be waiting for DONE. Kill it before Popen.__exit__ waits.
            process.kill()
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--credentials', type=Path, required=True)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    keys = args.credentials
    releases = json.loads(subprocess.check_output(['gh', 'api', f'repos/{REPO}/releases?per_page=100']))
    doc, assets = manifest(releases)
    head = doc['releases'][0]['tag']
    require(head == 'v' + json.loads(Path('integration/upstreams.json').read_bytes())['version'],
            'GitHub latest stable version differs from the verified integration')
    index = sign(doc, keys / 'sign.pem')
    args.directory.mkdir(parents=True, exist_ok=True)
    (args.directory / 'index.json').write_bytes(index)
    host = os.environ['MIRROR_HOST']
    require(re.fullmatch(r'[a-zA-Z0-9.\-]+', host), 'Invalid host')
    cmd = ['ssh', '-T', '-F', '/dev/null', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'IdentitiesOnly=yes', '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=15',
           '-o', 'HostKeyAlias=vodka-origin', '-o', f'UserKnownHostsFile={keys}/known_hosts',
           '-i', str(keys / 'upload'), 'vodka-publish@' + host]
    transfer(cmd, index, assets, args.directory)
    print('Published', head, 'with', len(doc['releases']), 'releases')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--probe':
        probe(sys.argv[2])
    else:
        main()
