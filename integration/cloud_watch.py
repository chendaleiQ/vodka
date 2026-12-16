"""One independent release check for a systemd timer. Requires no checkout or GitHub CLI."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

# Python -I omits the script directory. Load only the adjacent, deployed policy.
if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from upstream_watch import BASE, MIRROR, SYNC, release_action


WORKFLOWS = (SYNC, 'integrated.yml', MIRROR)
ACTIONS = f'{BASE}/actions/workflows'
READ_ACTIONS = {f'{ACTIONS}/{name}{suffix}' for name in WORKFLOWS
                for suffix in ('', '/runs?branch=main&per_page=20')}
DISPATCHES = {f'{ACTIONS}/{name}/dispatches' for name in (SYNC, MIRROR)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def credential():
    token = (Path(os.environ['CREDENTIALS_DIRECTORY']) / 'dispatch_token').read_bytes().strip()
    if not re.fullmatch(rb'[a-zA-Z0-9_-]+', token):
        raise ValueError('Invalid dispatch_token credential')
    return token.decode('ascii')


class GitHub:
    def __init__(self, token):
        self.token = token
        self.opener = build_opener(NoRedirect())

    def request(self, path, *, post=False):
        if post and (not self.token or path not in DISPATCHES):
            raise ValueError('Refusing unauthorized dispatch')
        req = Request('https://api.github.com/' + path, data=b'{"ref":"main"}' if post else None,
                      headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'vodka-cloud-watch',
                               'X-GitHub-Api-Version': '2026-03-10'})
        if post:
            req.add_header('Content-Type', 'application/json')
        if self.token and (post or path in READ_ACTIONS):
            req.add_unredirected_header('Authorization', 'Bearer ' + self.token)
        with self.opener.open(req, timeout=12) as response:
            return {} if response.status == 204 else json.load(response)


def run(*, dry_run=False, verify=False):
    if dry_run and verify:
        raise ValueError('Select only one check mode')
    api = GitHub(None if dry_run else credential())
    if verify:
        for name in WORKFLOWS:
            state = api.request(f'{ACTIONS}/{name}')['state']
            print(f'{name}: {state}')
        print('Actions reads accepted. Dispatch permission was not tested.')
        return

    if api.request(f'{ACTIONS}/{SYNC}')['state'] != 'active':
        print('Upstream sync disabled. Skipping this check.')
        return
    # Five unauthenticated reads per tick: main, lock file and three releases.
    # The next timer tick reconciles ambiguous POST failures without a blind retry.
    head = api.request(f'{BASE}/branches/main')['commit']
    workflow, reason = release_action(head, datetime.now(timezone.utc), api.request,
                                      stop_after_two_failures=True)
    print(reason)
    if not workflow:
        return
    if dry_run:
        print(f'Would dispatch {workflow} on main.')
        return
    result = api.request(f'{ACTIONS}/{workflow}/dispatches', post=True)
    print(f"Dispatched {workflow} on main. Run ID: {result.get('workflow_run_id', 'unavailable')}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='Plan using anonymous reads only')
    mode.add_argument('--verify', action='store_true', help='Test authenticated Actions reads only')
    args = parser.parse_args()
    run(dry_run=args.dry_run, verify=args.verify)
