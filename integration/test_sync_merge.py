"""A real local release merge, with a local Git remote and no model or network."""
from contextlib import chdir
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ai_conflicts
import sync


class ReleaseMergeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(Path(tmp.name).resolve()))
        sync.git('init', '-q', '-b', 'main')
        sync.git('config', 'user.email', 'test@example.invalid')
        sync.git('config', 'user.name', 'Test')
        sync.git('config', 'core.autocrlf', 'false')
        self.css = Path('launcher/src/shell.css')
        self.workflow = Path('.github/workflows/sample.yml')
        self.script = Path('integration/private.py')
        self.logic = Path('settings.rs')
        for path in [self.css, self.script, self.workflow]:
            path.parent.mkdir(parents=True, exist_ok=True)
        self.css.write_text('.setting-label {\n  font-size: 14px;\n}\n')
        self.logic.write_text('base\n')
        self.workflow.write_text('upstream\n')
        self.versions('0.1.0')
        self.commit_all('上游基线')
        self.baseline = sync.git('rev-parse', 'HEAD')
        self.old = {'version': '1.0.7', 'vodka': {'tag': 'v0.1.0', 'commit': self.baseline},
                    'kerosene': {'tag': 'v1.0.0-alpha', 'commit': '1' * 40}}
        sync.stamp(self.old)
        self.workflow.write_text('keep workflow\n')
        self.script.write_text('keep script\n')
        self.css.write_text(self.css.read_text().replace('14px', '16px'))
        self.logic.write_text('fork\n')
        self.commit_all('整合基线')
        self.fork = sync.git('rev-parse', 'HEAD')

    def versions(self, version):
        for name in sync.VERSIONS:
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.json':
                path.write_text('{"version": "' + version + '"}\n')
            else:
                dependencies = ('[dependencies]\nanyhow = "1"\nreqwest = "0.12"\nsame-file = "1"\n'
                                "\n[target.'cfg(windows)'.dependencies]\n"
                                'windows = { version = "0.61", features = ["Win32_Globalization", "Win32_UI_Shell"] }\n'
                                if path.suffix == '.toml' else
                                'dependencies = [\n "anyhow",\n "reqwest 0.12.28",\n "rustix",\n]\n')
                path.write_text('name = "larp-launcher"\nversion = "' + version + '"\n' + dependencies)
        Path('CHANGELOG.md').write_text('# Changelog\n\n' + version + '\n')

    def commit_all(self, message):
        sync.git('add', '.')
        sync.git('commit', '-qm', message)

    def release(self, unsafe=False):
        sync.git('checkout', '-qb', 'new-release', self.baseline)
        self.versions('0.1.1')
        self.workflow.write_text('upstream replaced workflow\n')
        self.script.parent.mkdir(exist_ok=True)
        self.script.write_text('upstream replaced script\n')
        self.css.write_text(self.css.read_text().replace('14px', '15px'))
        if unsafe:
            self.logic.write_text('upstream\n')
        self.commit_all('模拟新发布')
        self.new = {'tag': 'v0.1.1', 'commit': sync.git('rev-parse', 'HEAD')}
        sync.git('tag', self.new['tag'])
        sync.git('checkout', '-q', 'main')
        # Keep the production fetch, ancestry checks, version guard and merge.
        sync.git('config', 'url.' + Path.cwd().as_uri() + '.insteadOf', 'https://github.com/skuza-oss/vodka.git')
        plugin = {'tag': 'v1.0.1-alpha', 'commit': '2' * 40}
        self.enterContext(patch.object(sync, 'latest', side_effect=[self.new, plugin] * 2))

        def maintain(root, old, new, client, conflicts):
            self.assertEqual(json.loads(sync.LOCK.read_bytes()), old)
            self.assertEqual(self.workflow.read_text(), 'keep workflow\n')
            self.assertEqual(self.script.read_text(), 'keep script\n')
            self.assertEqual(new['kerosene'], plugin)
            ai_conflicts.resolve(root, conflicts, lambda name, base, left, right: left)

        self.enterContext(patch.object(sync, 'maintain', side_effect=maintain))

    def test_two_simultaneous_releases_and_idle_repeat(self):
        self.release()
        pin = sync.prepare()
        self.assertEqual(pin['version'], '1.0.8')
        self.assertEqual(sync.git('rev-parse', 'HEAD^1'), self.fork)
        self.assertEqual(sync.git('rev-parse', 'HEAD^2'), self.new['commit'])
        self.assertIn('16px', self.css.read_text())
        self.assertIn('1.0.8', Path('launcher/package.json').read_text())
        self.assertIn('0.1.1', Path('CHANGELOG.md').read_text())
        self.assertEqual(sync.prepare(), pin)
        self.assertFalse(sync.git('status', '--porcelain'))

    def test_forced_bump_preserves_updater_dependencies(self):
        with patch.object(sync, 'latest', side_effect=[self.old['vodka'], self.old['kerosene']]):
            sync.prepare(force=True)
        manifest = Path('launcher/src-tauri/Cargo.toml').read_text()
        lock = Path('launcher/src-tauri/Cargo.lock').read_text()
        self.assertIn('version = "1.0.8"', manifest)
        self.assertIn('version = "1.0.8"', lock)
        self.assertIn('"Win32_Globalization", "Win32_UI_Shell", "Win32_Networking_WinHttp"', manifest)
        self.assertEqual(sync.updater_dependencies('Cargo.toml', manifest), manifest)
        self.assertIn('anyhow = "1"\nhex = "0.4"\nreqwest = "0.12"\nring = "0.17"\nsame-file = "1"', manifest)
        self.assertIn(' "anyhow",\n "hex",\n "reqwest 0.12.28",\n "ring",\n "rustix",', lock)

    def test_manual_dependency_edit_is_still_protected(self):
        path = Path('launcher/src-tauri/Cargo.toml')
        path.write_text(path.read_text().replace('ring = "0.17"', 'ring = "0.18"'))
        self.commit_all('手动修改依赖')
        with self.assertRaisesRegex(ValueError, 'Manual version conflict in launcher/src-tauri/Cargo.toml'):
            sync.stamp(self.old, self.old)
        self.assertIn('ring = "0.18"', path.read_text())

    def test_logic_conflict_leaves_release_and_lock_intact(self):
        self.release(unsafe=True)
        with self.assertRaisesRegex(ValueError, 'outside'):
            sync.prepare()
        self.assertEqual(sync.git('rev-parse', 'HEAD'), self.fork)
        self.assertEqual(json.loads(sync.LOCK.read_bytes()), self.old)
