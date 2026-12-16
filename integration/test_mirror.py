import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mirror import publish


def release(tag):
    return dict(tag_name=tag, draft=False, prerelease=False, name=tag, body='新版本',
                assets=[dict(name=name, size=3, digest='sha256:' + hashlib.sha256(b'abc').hexdigest(),
                             state='uploaded',
                             browser_download_url=f'https://github.com/{publish.REPO}/releases/download/{tag}/{name}')
                        for name in publish.ASSETS])


class MirrorTests(unittest.TestCase):
    def test_only_stable_numeric_order(self):
        doc, files = publish.manifest([release('v1.0.9'), release('v1.0.10'), release('v0.7.3'),
                                       release('v1.0.01'), dict(release('v1.0.11'), draft=True),
                                       dict(release('v1.0.12'), prerelease=True)])
        self.assertEqual([r['tag'] for r in doc['releases']], ['v1.0.10', 'v1.0.9'])
        self.assertEqual(len(files), 6)

    def test_bad_or_ambiguous_release_cannot_be_signed(self):
        for field, value in [('size', 0), ('digest', None), ('state', 'new'),
                             ('browser_download_url', 'https://example.org/file')]:
            bad = release('v1.0.1')
            bad['assets'][0][field] = value
            with self.assertRaises(ValueError):
                publish.manifest([bad])
        good = release('v1.0.2')
        with self.assertRaises(ValueError):
            publish.manifest([good, good])
        good['assets'].append(good['assets'][0])
        with self.assertRaises(ValueError):
            publish.manifest([good])

    def test_probe_requires_both_public_copies_to_match(self):
        tag, index = 'v1.0.9', b'signed\n'
        with patch.object(publish, 'verify') as verify, patch.object(publish.subprocess, 'check_output') as get:
            get.side_effect = [index, index, b'200', b'200', b'200']
            publish.probe(tag)
            verify.assert_called_once_with(index, tag)
            self.assertEqual(get.call_args_list[1].args[0][-1],
                             'https://github.com/chendaleiQ/vodka/releases/latest/download/vodka-index.json')
            get.side_effect = [index, b'old\n']
            with self.assertRaisesRegex(ValueError, 'differs'):
                publish.probe(tag)
            get.side_effect = [index, subprocess.CalledProcessError(22, 'curl')]
            with self.assertRaises(subprocess.CalledProcessError):
                publish.probe(tag)

    def test_backup_only_replaces_a_known_stale_or_interrupted_index(self):
        tag, index = 'v1.0.9', b'signed\n'
        latest = release(tag)
        doc, _ = publish.manifest([latest])
        with tempfile.TemporaryDirectory() as tmp, patch.object(publish, 'verify', return_value=doc) as verify, \
                patch.object(publish.subprocess, 'check_output') as get, patch.object(publish.subprocess, 'run') as run:
            path = Path(tmp) / 'vodka-index.json'
            path.write_bytes(index)
            command = ['gh', 'release', 'upload', tag, str(path), '-R', 'chendaleiQ/vodka']
            get.return_value = json.dumps(latest)
            publish.publish_backup(path, tag)
            verify.assert_called_once_with(index, tag)
            run.assert_called_once_with(command, check=True)
            run.reset_mock()
            asset = dict(name=path.name, state='uploaded', digest='sha256:' + hashlib.sha256(index).hexdigest())
            latest['assets'].append(asset)
            get.return_value = json.dumps(latest)
            publish.publish_backup(path, tag)
            run.assert_not_called()
            asset['digest'] = None
            get.return_value = json.dumps(latest)
            with self.assertRaisesRegex(ValueError, 'digest'):
                publish.publish_backup(path, tag)
            run.assert_not_called()
            for state in ['uploaded', 'starter']:
                asset.update(state=state, digest='sha256:' + '0' * 64)
                get.return_value = json.dumps(latest)
                publish.publish_backup(path, tag)
                run.assert_called_once_with([*command, '--clobber'], check=True)
                run.reset_mock()
            get.return_value = json.dumps(release('v1.0.10'))
            with self.assertRaisesRegex(ValueError, 'changed'):
                publish.publish_backup(path, tag)
            verify.side_effect = ValueError('invalid signature')
            with self.assertRaisesRegex(ValueError, 'signature'):
                publish.publish_backup(path, tag)
            run.assert_not_called()

    def test_only_send_requested_verified_files(self):
        _, assets = publish.manifest([release('v1.0.1')])
        file = 'v1.0.1/vodka-win64.zip'
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / file
            path.parent.mkdir()
            path.write_bytes(b'abc')

            def transfer(request):
                process = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(request.encode()))
                publish.upload(process, b'index\n', assets, directory)
                return process.stdin.getvalue()

            self.assertEqual(transfer('OK\n'), b'index\n')
            self.assertEqual(transfer(file + '\nOK\n'), b'index\n3\nabc')
            for request in ['../../sign.pem', file + '\n' + file, '']:
                with self.assertRaises(ValueError):
                    transfer(request + '\nOK\n')
            path.write_bytes(b'xyz')
            with self.assertRaisesRegex(ValueError, 'Digest mismatch'):
                transfer(file + '\nOK\n')

    def test_interrupted_download_does_not_poison_retry(self):
        _, assets = publish.manifest([release('v1.0.1')])
        request = 'v1.0.1/vodka-win64.zip'
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)

            def transfer():
                process = SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO((request + '\nOK\n').encode()))
                publish.upload(process, b'index\n', assets, directory)
                return process.stdin.getvalue()

            def interrupted(args, check):
                (Path(args[-1]) / 'vodka-win64.zip').write_bytes(b'a')
                raise OSError('interrupted')

            def complete(args, check):
                (Path(args[-1]) / 'vodka-win64.zip').write_bytes(b'abc')

            with patch.object(publish.subprocess, 'run', side_effect=interrupted), self.assertRaises(OSError):
                transfer()
            self.assertFalse((directory / request).exists())
            with patch.object(publish.subprocess, 'run', side_effect=complete):
                self.assertEqual(transfer(), b'index\n3\nabc')

    def test_pinned_keys_agree_across_publisher_receiver_and_launcher(self):
        import base64
        root = Path(__file__).resolve().parent
        key = base64.b64decode((root / 'mirror/index.pub').read_text().splitlines()[1])[-32:].hex()
        self.assertIn(key, (root / 'mirror/receive.py').read_text(encoding='utf-8'))
        self.assertIn(key, (root.parent / 'launcher/src-tauri/src/updater/mirror.rs').read_text(encoding='utf-8'))
