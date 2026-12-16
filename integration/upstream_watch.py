"""GitHub-only fallback when scheduled workflows don't start on the fork."""
import argparse
import base64
from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys
import time

REPO = 'chendaleiQ/vodka'
BASE = f'repos/{REPO}'
WATCH = 'upstream-watch.yml'
SYNC = 'upstreams.yml'
MIRROR = 'mirror.yml'
UPSTREAMS = {'vodka': 'skuza-oss/vodka', 'kerosene': 'ACDevkit/Kerosene'}


def get(path):
    # At most 15s per read including backoff. The longest check does 15
    # reads, 4 dispatches and 14s of reconciliation waits (271s total).
    for attempt in range(3):
        try:
            return json.loads(subprocess.check_output(['gh', 'api', path], timeout=4))
        except (subprocess.SubprocessError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def dispatch(workflow):
    # The repository, branch and workflows are constants. Never forward upstream data.
    try:
        subprocess.run(['gh', 'api', '--method', 'POST', f'{BASE}/actions/workflows/{workflow}/dispatches',
                        '-f', 'ref=main'], check=True, timeout=8, stderr=subprocess.PIPE, text=True)
    except subprocess.CalledProcessError as exc:
        print(exc.stderr, file=sys.stderr, flush=True)
        raise


def ensure_successor(run):
    """A failed POST may still have created the next run. Look before every retry."""
    path = f'{BASE}/actions/workflows/{WATCH}/runs?branch=main&per_page=20'

    def queued():
        return any(row['run_number'] > run['run_number'] and row['status'] != 'completed'
                   for row in get(path)['workflow_runs'])

    if queued():
        return 'A newer backup check is already queued.'
    delays = (2, 4, 8)
    for attempt, delay in enumerate(delays, 1):
        try:
            dispatch(WATCH)
            return 'Queued a delayed backup check.'
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            # Do not hammer permission/configuration errors or rate limits.
            if isinstance(exc, subprocess.CalledProcessError) and re.search(r'HTTP 4\d\d', exc.stderr or ''):
                raise
            print(f'Backup dispatch attempt {attempt} failed. Checking for a new run in {delay}s.', flush=True)
            time.sleep(delay)
            if queued():
                return 'Confirmed a successor after an ambiguous dispatch failure.'
            if attempt == len(delays):
                raise


def needs_mirror(published_at, now, get):
    """Retry a failed or missed transfer without rebuilding or signing here."""
    published = datetime.fromisoformat(published_at)
    if (now - published).total_seconds() < 600:
        return  # Let workflow_run start the normal mirror job.
    path = f'{BASE}/actions/workflows/{MIRROR}'
    runs = get(path + '/runs?branch=main&per_page=20')['workflow_runs']
    recent = [r for r in runs if r['conclusion'] != 'skipped' and
              datetime.fromisoformat(r['created_at']) >= published]
    if any(r['status'] != 'completed' or r['conclusion'] == 'success' for r in recent):
        return
    # Respect operator cancellations. At most one automatic retry per hour
    # after the first retry, even if the receiver keeps failing immediately.
    if recent and recent[0]['conclusion'] not in ('failure', 'timed_out'):
        return
    if any(r['event'] == 'workflow_dispatch' and
           (now - datetime.fromisoformat(r['created_at'])).total_seconds() < 3600 for r in recent):
        return
    return get(path)['state'] == 'active'


def check(run_id, now, *, recover=False):
    def age(timestamp):
        return (now - datetime.fromisoformat(timestamp)).total_seconds()

    run = get(f'{BASE}/actions/runs/{run_id}')
    # Fail closed if the environment timer was bypassed or removed. Re-runs
    # have the original creation date and must not be allowed to re-arm it.
    if (run['run_attempt'] != 1 or run['head_branch'] != 'main' or
            age(run['created_at']) < 590 or run['path'] != '.github/workflows/' + WATCH):
        raise ValueError('Expected a fresh main run after the ten-minute environment wait')
    if get(f'{BASE}/actions/workflows/{SYNC}')['state'] != 'active':
        return 'Upstream sync disabled. Stopping backup checks.'
    head = get(f'{BASE}/branches/main')['commit']
    if age(head['commit']['committer']['date']) >= 60 * 86400:
        return 'No main commits in 60 days. Stopping backup checks.'

    # A fresh runner can repair a missing successor even if checkout failed.
    # Never repeat a build or a mirror request from the recovery job.
    if recover:
        return ensure_successor(run)
    try:
        print(ensure_successor(run))
    except (subprocess.SubprocessError, json.JSONDecodeError):
        print('Could not confirm a successor. Completing this release check before failing.', flush=True)
        print(check_releases(head, now))
        raise
    return check_releases(head, now)


def check_releases(head, now):
    workflow, reason = release_action(head, now, get)
    if workflow:
        dispatch(workflow)
    return reason


def release_action(head, now, get, *, stop_after_two_failures=False):
    """Plan at most one action. Both schedulers use the same release and mirror checks."""
    def age(timestamp):
        return (now - datetime.fromisoformat(timestamp)).total_seconds()

    sync_runs = []
    for workflow in (SYNC, 'integrated.yml'):
        runs = get(f'{BASE}/actions/workflows/{workflow}/runs?branch=main&per_page=20')['workflow_runs']
        if any(row['status'] != 'completed' for row in runs):
            return None, 'Release check or build already active.'
        if workflow == SYNC:
            sync_runs = runs

    pin = get(f"{BASE}/contents/integration/upstreams.json?ref={head['sha']}")
    lock = json.loads(base64.b64decode(pin['content']))
    releases = {key: get(f'repos/{repo}/releases/latest') for key, repo in UPSTREAMS.items()}
    latest = {key: release['tag_name'] for key, release in releases.items()}
    release = get(f'{BASE}/releases/latest')
    published = release['tag_name']
    print(json.dumps({'upstreams': latest, 'published': published}))
    if published == 'v' + lock['version'] and all(lock[key]['tag'] == tag for key, tag in latest.items()):
        if needs_mirror(release['published_at'], now, get):
            return MIRROR, 'Signed mirror recovery needed without rebuilding.'
        return None, 'Both upstream releases are current.'

    # A release published while an older build was running is a new candidate.
    newest = max(datetime.fromisoformat(r['published_at']) for r in releases.values())
    for index, run in enumerate(sync_runs[:2]):
        if run['head_sha'] != head['sha'] or datetime.fromisoformat(run['created_at']) < newest:
            break
        if run['conclusion'] == 'success':
            if index == 0 and age(run['created_at']) < 540:
                return None, 'Upstream check already completed in this interval.'
            break
        if index == 0 and age(run['updated_at']) < 3600:
            return None, 'Unsuccessful release on this commit. Backing off for one hour.'
        if index == 1 and stop_after_two_failures:
            return None, 'Two unsuccessful runs. Waiting for a new upstream release or main commit.'
    return SYNC, 'Normal verified release workflow needed.'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recover', action='store_true', help='Only repair a missing delayed successor')
    args = parser.parse_args()
    print(check(int(os.environ['GITHUB_RUN_ID']), datetime.now(timezone.utc), recover=args.recover))
