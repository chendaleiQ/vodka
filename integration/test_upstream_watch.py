import base64
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

import upstream_watch as watch


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.run = dict(run_attempt=1, head_branch='main', created_at=self.ago(600),
                        path='.github/workflows/upstream-watch.yml')
        self.head = dict(sha='abc', commit={'committer': {'date': self.ago(7200)}})
        self.runs = []
        lock = {'version': '1.0.8', 'vodka': {'tag': 'v0.7.5'}, 'kerosene': {'tag': 'v0.12.1-alpha'}}
        self.urls = {
            'actions/runs/1': self.run,
            'actions/workflows/upstreams.yml': {'state': 'active'},
            'branches/main': {'commit': self.head},
            'actions/workflows/upstreams.yml/runs?branch=main&per_page=20': {'workflow_runs': self.runs},
            'actions/workflows/integrated.yml/runs?branch=main&per_page=20': {'workflow_runs': []},
            'contents/integration/upstreams.json?ref=abc': {'content': base64.b64encode(json.dumps(lock).encode())},
            'releases/latest': {'tag_name': 'v1.0.8'},
            'repos/skuza-oss/vodka/releases/latest': {'tag_name': 'v0.7.5', 'published_at': self.ago(6000)},
            'repos/ACDevkit/Kerosene/releases/latest': {'tag_name': 'v0.12.1-alpha', 'published_at': self.ago(5000)},
        }
        self.calls = []
        self.enterContext(patch.object(watch, 'get', lambda path: self.urls[path.removeprefix(watch.BASE + '/')]))
        self.enterContext(patch.object(watch, 'dispatch', self.calls.append))

    def ago(self, seconds):
        return (self.now - timedelta(seconds=seconds)).isoformat()

    def verify(self, *calls):
        self.calls.clear()
        watch.check(1, self.now)
        self.assertEqual(self.calls, list(calls))

    def test_only_new_or_unpublished_releases_start_a_build(self):
        self.verify(watch.WATCH)
        for key in ('releases/latest', 'repos/skuza-oss/vodka/releases/latest', 'repos/ACDevkit/Kerosene/releases/latest'):
            with patch.dict(self.urls[key], tag_name='v1.0.9'):
                self.verify(watch.WATCH, watch.SYNC)

    def test_timer_bypass_and_reruns_cannot_start_another_check(self):
        for fields in (dict(created_at=self.ago(30)), dict(run_attempt=2), dict(head_branch='test'), dict(path='other')):
            with patch.dict(self.run, fields), self.assertRaises(ValueError):
                watch.check(1, self.now)
            self.assertFalse(self.calls)
        with patch.dict(self.urls['actions/workflows/upstreams.yml'], state='disabled_manually'):
            self.verify()
        self.head['commit']['committer']['date'] = self.ago(61 * 86400)
        self.verify()

    def test_skip_busy_and_recent_checks_and_back_off_failed_builds(self):
        core = self.urls['repos/skuza-oss/vodka/releases/latest']
        core['tag_name'] = 'v0.7.6'
        self.runs.append(dict(status='in_progress'))
        self.verify(watch.WATCH)
        self.runs[0].update(status='completed', conclusion='success', created_at=self.ago(120))
        self.verify(watch.WATCH)
        self.runs[0].update(conclusion='failure', head_sha='abc', updated_at=self.ago(60))
        self.verify(watch.WATCH)
        core['published_at'] = self.ago(30)
        self.verify(watch.WATCH, watch.SYNC)

    def test_queued_successor_survives_upstream_outage(self):
        del self.urls['repos/skuza-oss/vodka/releases/latest']
        with self.assertRaises(KeyError):
            watch.check(1, self.now)
        self.assertEqual(self.calls, [watch.WATCH])
