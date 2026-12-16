import base64
from datetime import datetime, timedelta, timezone
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import cloud_watch as cloud


class CloudWatchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.enterContext(patch.dict(os.environ, CREDENTIALS_DIRECTORY='/run/credentials/test'))
        self.secret = self.enterContext(patch.object(cloud.Path, 'read_bytes', autospec=True,
                                                     return_value=b'test_token\n'))
        opener = self.enterContext(patch.object(cloud, 'build_opener')).return_value
        opener.open.side_effect = self.request
        self.requests = []
        self.out = self.enterContext(patch('sys.stdout', new_callable=io.StringIO))
        self.sync_runs = []
        self.mirror_runs = []
        lock = dict(version='1.0.8', vodka={'tag': 'v0.7.5'}, kerosene={'tag': 'v0.12.1-alpha'})
        self.core = dict(tag_name='v0.7.6', published_at=self.ago(14400))
        self.urls = {
            f'{cloud.BASE}/branches/main': {'commit': {'sha': 'abc'}},
            f'{cloud.BASE}/contents/integration/upstreams.json?ref=abc': {
                'content': base64.b64encode(json.dumps(lock).encode()).decode()},
            f'{cloud.BASE}/releases/latest': dict(tag_name='v1.0.8', published_at=self.ago(7200)),
            'repos/skuza-oss/vodka/releases/latest': self.core,
            'repos/ACDevkit/Kerosene/releases/latest': dict(tag_name='v0.12.1-alpha', published_at=self.ago(18000)),
        }
        for name, runs in [(cloud.SYNC, self.sync_runs), ('integrated.yml', []), (cloud.MIRROR, self.mirror_runs)]:
            self.urls[f'{cloud.ACTIONS}/{name}'] = {'state': 'active'}
            self.urls[f'{cloud.ACTIONS}/{name}/runs?branch=main&per_page=20'] = {'workflow_runs': runs}

    def ago(self, seconds):
        return (self.now - timedelta(seconds=seconds)).isoformat()

    def request(self, req, timeout):
        self.assertTrue(req.full_url.startswith('https://api.github.com/'))
        self.assertLessEqual(timeout, 12)
        path = req.full_url.removeprefix('https://api.github.com/')
        self.requests.append((req.get_method(), path, req.get_header('Authorization')))
        if req.get_method() == 'POST':
            self.assertEqual(json.loads(req.data), {'ref': 'main'})
            data = {'workflow_run_id': 123}
        else:
            data = self.urls[path]
        response = io.BytesIO(json.dumps(data).encode())
        response.status = 200
        return response

    def check(self, expected=None, **options):
        self.requests.clear()
        cloud.run(**options)
        posts = [path for method, path, _ in self.requests if method == 'POST']
        self.assertEqual(posts, [f'{cloud.ACTIONS}/{expected}/dispatches'] if expected else [])
        for _, path, auth in self.requests:
            protected = path.startswith(f'{cloud.BASE}/actions/') and not options.get('dry_run')
            self.assertEqual(auth, 'Bearer test_token' if protected else None)
        if not options.get('dry_run'):
            self.assertLessEqual(sum(not auth for _, _, auth in self.requests), 5)

    def test_no_writes_in_both_read_only_modes(self):
        self.check(dry_run=True)
        self.secret.assert_not_called()
        self.assertIn('Would dispatch upstreams.yml', self.out.getvalue())
        self.check(verify=True)
        self.secret.assert_called_once_with(cloud.Path('/run/credentials/test/dispatch_token'))
        self.assertEqual(len(self.requests), 3)
        self.assertNotIn('test_token', self.out.getvalue())

    def test_only_approved_actions_can_be_dispatched_and_no_redirects(self):
        api = cloud.GitHub('test_token')
        for name in ('integrated.yml', 'upstream-watch.yml', '../other', 'upstreams.yml?x'):
            with self.assertRaises(ValueError):
                api.request(f'{cloud.ACTIONS}/{name}/dispatches', post=True)
        with self.assertRaises(ValueError):
            cloud.GitHub(None).request(f'{cloud.ACTIONS}/{cloud.SYNC}/dispatches', post=True)
        self.assertFalse(self.requests)
        self.assertIsNone(cloud.NoRedirect().redirect_request(None, None, 307, '', {}, 'https://example.org/'))

    def test_new_release_and_repeated_failures(self):
        self.check(cloud.SYNC)
        self.sync_runs.append(dict(status='completed', conclusion='failure', head_sha='abc',
                                   created_at=self.ago(2000), updated_at=self.ago(100)))
        self.check()
        self.sync_runs[0].update(created_at=self.ago(4800), updated_at=self.ago(4000))
        self.check(cloud.SYNC)
        self.sync_runs.append(dict(status='completed', conclusion='failure', head_sha='abc',
                                   created_at=self.ago(9600), updated_at=self.ago(9000)))
        self.check()
        with patch.dict(self.core, published_at=self.ago(4500)):
            self.check(cloud.SYNC)  # Released during the most recent failed build.
        self.sync_runs[0]['head_sha'] = 'older-commit'
        self.check(cloud.SYNC)

    def test_no_build_for_busy_disabled_or_current_release(self):
        with patch.dict(self.urls[f'{cloud.ACTIONS}/{cloud.SYNC}'], state='disabled_manually'):
            self.check()
        self.sync_runs.append({'status': 'queued'})
        self.check()
        self.sync_runs.clear()
        self.core['tag_name'] = 'v0.7.5'
        self.check(cloud.MIRROR)
        self.mirror_runs.append(dict(status='completed', conclusion='success', created_at=self.ago(1200)))
        self.check()

    def test_invalid_credential_and_http_errors_do_not_dispatch(self):
        self.secret.return_value = b'bad\nsecret'
        with self.assertRaises(ValueError):
            cloud.run()
        self.assertFalse(self.requests)
        self.secret.return_value = b'test_token'
        with patch.object(cloud.GitHub, 'request', side_effect=HTTPError('', 401, '', {}, None)) as request:
            with self.assertRaises(HTTPError):
                cloud.run(verify=True)
            request.assert_called_once_with(f'{cloud.ACTIONS}/{cloud.SYNC}')
