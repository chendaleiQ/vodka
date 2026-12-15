"""GitHub-only fallback when scheduled workflows don't start on the fork."""
import base64
from datetime import datetime, timezone
import json
import os
import subprocess
import time

REPO = 'chendaleiQ/vodka'
BASE = f'repos/{REPO}'
WATCH = 'upstream-watch.yml'
SYNC = 'upstreams.yml'
MIRROR = 'mirror.yml'
UPSTREAMS = {'vodka': 'skuza-oss/vodka', 'kerosene': 'ACDevkit/Kerosene'}


def get(path):
    for attempt in range(3):
        try:
            return json.loads(subprocess.check_output(['gh', 'api', path], timeout=15))
        except (subprocess.SubprocessError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def dispatch(workflow):
    # The repository, branch and workflows are constants. Never forward upstream data.
    subprocess.run(['gh', 'workflow', 'run', workflow, '--repo', REPO, '--ref', 'main'],
                   check=True, timeout=25)


def recover_mirror(published_at, now):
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
    if get(path)['state'] == 'active':
        dispatch(MIRROR)
        print('Requested signed mirror recovery without rebuilding.')


def check(run_id, now):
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

    # Queue before contacting either upstream. A transient release API failure
    # should not stop future checks. GitHub waits without reserving a runner.
    dispatch(WATCH)
    failed_at = None
    for workflow in (SYNC, 'integrated.yml'):
        runs = get(f'{BASE}/actions/workflows/{workflow}/runs?branch=main&per_page=20')['workflow_runs']
        if any(row['status'] != 'completed' for row in runs):
            return 'Release check or build already active.'
        if workflow == SYNC and runs:
            last = runs[0]
            if last['conclusion'] == 'success' and age(last['created_at']) < 540:
                return 'Upstream check already completed in this interval.'
            if (last['head_sha'] == head['sha'] and last['conclusion'] != 'success'
                    and age(last['updated_at']) < 3600):
                failed_at = last['updated_at']

    pin = get(f"{BASE}/contents/integration/upstreams.json?ref={head['sha']}")
    lock = json.loads(base64.b64decode(pin['content']))
    releases = {key: get(f'repos/{repo}/releases/latest') for key, repo in UPSTREAMS.items()}
    latest = {key: release['tag_name'] for key, release in releases.items()}
    release = get(f'{BASE}/releases/latest')
    published = release['tag_name']
    print(json.dumps({'upstreams': latest, 'published': published}))
    if published == 'v' + lock['version'] and all(lock[key]['tag'] == tag for key, tag in latest.items()):
        recover_mirror(release['published_at'], now)
        return 'Both upstream releases are current.'
    if failed_at and all(age(r['published_at']) >= age(failed_at) for r in releases.values()):
        return 'Unsuccessful release on this commit. Backing off for one hour.'
    dispatch(SYNC)
    return 'Queued the normal verified release workflow.'


if __name__ == '__main__':
    print(check(int(os.environ['GITHUB_RUN_ID']), datetime.now(timezone.utc)))
