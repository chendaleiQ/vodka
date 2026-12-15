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

    def index(self, patch_number, content=b'abc'):
        sha = hashlib.sha256(content).hexdigest()
        item = dict(tag=f'v1.0.{patch_number}', sha256=sha, setup_sha256=sha, sums_sha256=sha,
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

    def test_interrupted_range_resumes_at_first_missing_byte_and_checks_digest(self):
        from urllib.parse import urlsplit
        ranges = []

        class Partial:
            status = 206

            def request(self, method, url, headers):
                ranges.append(headers['Range'])
                self.start = int(ranges[-1][6:-2])
                self.data = b'a' if not self.start else b'bc'

            def getresponse(self):
                return self

            def getheader(self, name):
                return f'bytes {self.start}-2/3'

            def read1(self, size):
                chunk, self.data = self.data, b''
                return chunk

            def close(self):
                pass

        url = urlsplit('https://release-assets.githubusercontent.com/fixture')
        with patch.object(receive, 'release_target', return_value=url), \
                patch.object(receive.http.client, 'HTTPSConnection', side_effect=lambda *a, **k: Partial()):
            args = ('v1.0.1/vodka-win64.zip', 3)
            self.assertEqual(receive.fetch_asset(*args, hashlib.sha256(b'abc').hexdigest()), b'abc')
            self.assertEqual(ranges, ['bytes=0-2', 'bytes=1-2'])
            with self.assertRaises(ValueError):
                receive.fetch_asset(*args, '0' * 64)
