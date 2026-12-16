"""Exercise the restricted Linux receiver in a temporary origin with throwaway keys."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from mirror import receive
except ImportError:
    receive = None


@unittest.skipIf(receive is None, 'Requires the Linux receiver dependencies')
class OriginTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        key = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.enterContext(patch.object(receive, 'KEY', key))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def index(self, patch_number, content=b'abc', sums=b'abc'):
        sha = hashlib.sha256(content).hexdigest()
        item = dict(tag=f'v1.0.{patch_number}', sha256=sha, setup_sha256=sha,
                    sums_sha256=hashlib.sha256(sums).hexdigest(),
                    size=len(content), setup_size=len(content), name='test', notes='')
        payload = json.dumps(dict(schema=1, releases=[item]))
        signature = self.key.sign(payload.encode()).hex()
        return json.dumps(dict(payload=payload, signature=signature)).encode() + b'\n'

    def push(self, data):
        output = io.StringIO()
        receive.sync(self.root, io.BytesIO(data), output)
        return output.getvalue()

    def test_index_changes_only_when_all_verified_files_exist(self):
        v1, v2 = self.index(1), self.index(2)
        with self.assertRaises(InvalidSignature):
            self.push(v1.replace(b'test', b'fake'))
        self.push(v1 + b'3\nabc' * 3)
        with self.assertRaises(ValueError):
            self.push(v2 + b'3\nabc3\nxyz')
        self.assertEqual((self.root / 'index.json').read_bytes(), v1)
        self.assertEqual(self.push(v2 + b'3\nabc' * 2).count('v1.0.2/'), 2)
        (self.root / 'index.json').write_text('broken')
        with self.assertRaises(ValueError):
            self.push(v1)
        self.assertEqual(self.push(v2), 'OK\n')
        self.assertEqual((self.root / 'index.json').read_bytes(), v2)
        with self.assertRaises(ValueError):
            self.push(self.index(2, b'xyz'))

    def test_large_assets_arrive_over_the_same_stream_and_retry_only_missing_files(self):
        content = bytes(range(256)) * 4096 + b'end'
        index = self.index(1, content)
        length = f'{len(content)}\n'.encode()
        directory = self.root / 'v1.0.1'
        # A disconnect partway through a large file must leave no partial download.
        with self.assertRaises(ValueError):
            self.push(index + length + content[:-1])
        self.assertEqual(list(directory.iterdir()), [])
        self.assertFalse((self.root / 'index.json').exists())

        # Deliver both binaries and the small checksum file on one bounded stream.
        with tempfile.TemporaryFile() as stream:
            stream.write(index)
            for _ in range(2):
                stream.write(length)
                stream.write(content)
            stream.write(b'3\nabc')
            stream.seek(0)
            output = io.StringIO()
            receive.sync(self.root, stream, output)
            self.assertEqual(stream.read(), b'')
        self.assertEqual(output.getvalue().splitlines(), [
            'v1.0.1/vodka-win64.zip', 'v1.0.1/VODKA-Setup.exe', 'v1.0.1/SHA256SUMS.txt', 'OK'])
        self.assertEqual((directory / 'vodka-win64.zip').read_bytes(), content)
        setup = directory / 'VODKA-Setup.exe'
        self.assertEqual(setup.read_bytes(), content)
        self.assertEqual(self.push(index), 'OK\n')

        setup.unlink()
        with self.assertRaises(ValueError):
            self.push(index + length + content[:-1] + b'?')
        self.assertFalse(setup.exists())
        self.assertEqual(self.push(index + length + content), 'v1.0.1/VODKA-Setup.exe\nOK\n')
        self.assertEqual(setup.read_bytes(), content)
