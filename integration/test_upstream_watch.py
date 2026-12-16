import base64
from datetime import datetime, timedelta, timezone
import json
import subprocess
import unittest
from unittest.mock import patch

import upstream_watch as watch


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.run = dict(run_number=14, run_attempt=1, head_branch='main', created_at=self.ago(600),
                        path='.github/workflows/upstream-watch.yml')
        self.head = dict(sha='abc', commit={'committer': {'date': self.ago(7200)}})
        self.runs = []
        self.checks = [dict(run_number=14, status='in_progress')]
        lock = {'version': '1.0.8', 'vodka': {'tag': 'v0.7.5'}, 'kerosene': {'tag': 'v0.12.1-alpha'}}
        self.urls = {
            'actions/runs/1': self.run,
            'actions/workflows/upstream-watch.yml/runs?branch=main&per_page=20': {'workflow_runs': self.checks},
            'actions/workflows/upstreams.yml': {'state': 'active'},
            'branches/main': {'commit': self.head},
            'actions/workflows/upstreams.yml/runs?branch=main&per_page=20': {'workflow_runs': self.runs},
            'actions/workflows/integrated.yml/runs?branch=main&per_page=20': {'workflow_runs': []},
            'contents/integration/upstreams.json?ref=abc': {'content': base64.b64encode(json.dumps(lock).encode())},
            'releases/latest': {'tag_name': 'v1.0.8', 'published_at': self.ago(100)},
            'repos/skuza-oss/vodka/releases/latest': {'tag_name': 'v0.7.5', 'published_at': self.ago(6000)},
            'repos/ACDevkit/Kerosene/releases/latest': {'tag_name': 'v0.12.1-alpha', 'published_at': self.ago(5000)},
        }
        self.calls = []
        self.enterContext(patch.object(watch, 'get', lambda path: self.urls[path.removeprefix(watch.BASE + '/')]))
        self.enterContext(patch.object(watch, 'dispatch', self.calls.append))
        self.sleep = self.enterContext(patch.object(watch.time, 'sleep'))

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
        for recover in (False, True):
            for fields in (dict(created_at=self.ago(30)), dict(run_attempt=2), dict(head_branch='test'), dict(path='other')):
                with patch.dict(self.run, fields), self.assertRaises(ValueError):
                    watch.check(1, self.now, recover=recover)
            with patch.dict(self.urls['actions/workflows/upstreams.yml'], state='disabled_manually'):
                watch.check(1, self.now, recover=recover)
            with patch.dict(self.head['commit']['committer'], date=self.ago(61 * 86400)):
                watch.check(1, self.now, recover=recover)
            self.assertFalse(self.calls)

    def test_recovery_only_replaces_a_missing_successor(self):
        del self.urls['repos/skuza-oss/vodka/releases/latest']
        self.checks.append(dict(run_number=13, status='in_progress'))
        watch.check(1, self.now, recover=True)
        self.assertEqual(self.calls, [watch.WATCH])
        for status in ('pending', 'waiting', 'queued', 'in_progress'):
            self.checks.append(dict(run_number=15, status=status))
            watch.check(1, self.now, recover=True)
            self.checks.pop()
        self.assertEqual(self.calls, [watch.WATCH])

    def test_retry_500_only_when_no_successor_appeared(self):
        failure = subprocess.CalledProcessError(1, 'gh', stderr='gh: Server Error (HTTP 500)')
        with patch.object(watch, 'dispatch', side_effect=[failure, None]) as dispatch:
            watch.check(1, self.now)
        self.assertEqual([call.args[0] for call in dispatch.call_args_list], [watch.WATCH, watch.WATCH])
        self.sleep.assert_called_once_with(2)

    def test_accepted_dispatch_with_lost_reply_does_not_duplicate(self):
        def timeout(_):
            self.checks.append(dict(run_number=15, status='pending'))
            raise subprocess.TimeoutExpired('gh', 8)

        with patch.object(watch, 'dispatch', side_effect=timeout) as dispatch:
            watch.check(1, self.now)
            watch.check(1, self.now, recover=True)
            dispatch.assert_called_once_with(watch.WATCH)

    def test_exhausted_dispatch_still_checks_releases_and_reports_failure(self):
        self.urls['repos/skuza-oss/vodka/releases/latest']['tag_name'] = 'v0.7.6'
        failure = subprocess.TimeoutExpired('gh', 8)
        with patch.object(watch, 'dispatch', side_effect=[failure] * 3 + [None]) as dispatch:
            with self.assertRaises(subprocess.TimeoutExpired):
                watch.check(1, self.now)
        self.assertEqual([call.args[0] for call in dispatch.call_args_list], [watch.WATCH] * 3 + [watch.SYNC])
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [2, 4, 8])

    def test_no_blind_retries_on_permissions_error_or_unavailable_run_list(self):
        failure = subprocess.CalledProcessError(1, 'gh', stderr='gh: Forbidden (HTTP 403)')
        with patch.object(watch, 'dispatch', side_effect=failure) as dispatch:
            with self.assertRaises(subprocess.CalledProcessError):
                watch.check(1, self.now)
            dispatch.assert_called_once_with(watch.WATCH)
        with patch.object(watch, 'get', side_effect=subprocess.TimeoutExpired('gh', 4)):
            with self.assertRaises(subprocess.TimeoutExpired):
                watch.ensure_successor(self.run)
        self.assertFalse(self.calls)

    def test_skip_busy_and_recent_checks_and_back_off_failed_builds(self):
        core = self.urls['repos/skuza-oss/vodka/releases/latest']
        core['tag_name'] = 'v0.7.6'
        self.runs.append(dict(status='in_progress'))
        self.verify(watch.WATCH)
        self.runs[0].update(status='completed', conclusion='success', head_sha='abc', created_at=self.ago(120))
        self.verify(watch.WATCH)
        self.runs[0].update(conclusion='failure', head_sha='abc', updated_at=self.ago(60))
        self.verify(watch.WATCH)
        core['published_at'] = self.ago(30)
        self.verify(watch.WATCH, watch.SYNC)

    def test_repair_only_missing_or_failed_mirror_and_respect_cooldown(self):
        self.urls['releases/latest']['published_at'] = self.ago(7200)
        self.urls['actions/workflows/mirror.yml'] = {'state': 'active'}
        runs = []
        self.urls['actions/workflows/mirror.yml/runs?branch=main&per_page=20'] = {'workflow_runs': runs}
        self.verify(watch.WATCH, watch.MIRROR)
        runs.append(dict(status='completed', conclusion='success', event='workflow_run', created_at=self.ago(7400)))
        self.verify(watch.WATCH, watch.MIRROR)  # Success was for an older release.
        runs.insert(0, dict(status='in_progress', conclusion=None, event='workflow_run', created_at=self.ago(4800)))
        self.verify(watch.WATCH)
        runs[0].update(status='completed', conclusion='timed_out')
        self.verify(watch.WATCH, watch.MIRROR)
        runs.insert(0, dict(status='completed', conclusion='failure', event='workflow_dispatch', created_at=self.ago(1200)))
        self.verify(watch.WATCH)
        runs[0].update(created_at=self.ago(3900))
        self.verify(watch.WATCH, watch.MIRROR)
        for result in ('cancelled', 'success'):
            runs[0].update(conclusion=result)
            self.verify(watch.WATCH)
        runs.clear()
        self.urls['actions/workflows/mirror.yml']['state'] = 'disabled_manually'
        self.verify(watch.WATCH)

    def test_queued_successor_survives_upstream_outage(self):
        del self.urls['repos/skuza-oss/vodka/releases/latest']
        with self.assertRaises(KeyError):
            watch.check(1, self.now)
        self.assertEqual(self.calls, [watch.WATCH])
