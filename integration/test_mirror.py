import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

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

    def test_index_only_offers_archives_kept_on_tencent_cloud(self):
        doc, assets = publish.manifest([release(f'v1.0.{i}') for i in range(12)])
        self.assertEqual([row['tag'] for row in doc['releases']],
                         [f'v1.0.{i}' for i in range(11, 1, -1)])
        self.assertEqual(len(assets), 30)
        self.assertNotIn('v1.0.1/vodka-win64.zip', assets)
        self.assertIn('v1.0.11/vodka-win64.zip', assets)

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
        from unittest.mock import patch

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
