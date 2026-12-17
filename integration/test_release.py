import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import package
import sync


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.pin = json.loads((package.ROOT / sync.LOCK).read_text())

    def test_moved_tags_and_downgrades_are_rejected(self):
        pin = self.pin['kerosene']
        self.assertFalse(sync.changed(pin, dict(pin)))
        for field, bad in [('tag', 'v0.0.1'), ('sha256', '0' * 64), ('commit', '1' * 40)]:
            with self.assertRaises(ValueError):
                sync.changed(pin, dict(pin, **{field: bad}))

    def test_kerosene_alone_triggers_a_new_release(self):
        old = self.pin
        plugin = dict(old['kerosene'], tag='v99.0.0-alpha', commit='7' * 40)
        with patch.object(sync, 'latest', side_effect=[old['vodka'], plugin]), \
                patch.object(sync, 'maintain') as maintain, patch.object(sync, 'stamp') as stamp, \
                patch.object(sync, 'git', return_value='') as git:
            new = sync.prepare()
            self.assertNotEqual(old['version'], new['version'])
            self.assertEqual(new['kerosene'], plugin)
            maintain.assert_called_once()
            self.assertEqual(maintain.call_args.args[1:3], (old, new))
            self.assertEqual(maintain.call_args.args[4], [])
            stamp.assert_called_once_with(new, old)
            self.assertFalse(any(call.args[0] == 'merge' for call in git.call_args_list))

    def test_steady_state_is_idle(self):
        with patch.object(sync, 'latest', side_effect=[self.pin['vodka'], self.pin['kerosene']]), \
                patch.object(sync, 'maintain') as maintain, patch.object(sync, 'stamp') as stamp, \
                patch.object(sync, 'git', return_value=''):
            self.assertEqual(sync.prepare(), self.pin)
            maintain.assert_not_called()
            stamp.assert_not_called()

    def test_adaptation_failure_keeps_the_previous_release(self):
        plugin = dict(self.pin['kerosene'], tag='v99.0.0-alpha')
        def git(*args):
            self.assertNotIn('OPENCODE_GO_API_KEY', os.environ)
            self.assertNotIn(args[0], ('commit', 'push'))
            return ''
        with (patch.dict(os.environ, OPENCODE_GO_API_KEY='fixture'),
              patch.object(sync, 'latest', side_effect=[self.pin['vodka'], plugin]),
              patch.object(sync, 'git', side_effect=git), patch.object(sync, 'stamp') as stamp,
              patch.object(sync, 'maintain', side_effect=ValueError('review'))):
            with self.assertRaisesRegex(ValueError, 'review'):
                sync.prepare()
            stamp.assert_not_called()

    def test_versions_match(self):
        root = package.ROOT
        for name in sync.VERSIONS:
            data = (root / name).read_text()
            self.assertRegex(data, sync.VERSIONS[name] + self.pin['version'].replace('.', r'\.') + '"')
        self.assertIn('## ' + self.pin['version'] + ' - ', (root / 'CHANGELOG.md').read_text(encoding='utf-8'))

    def test_launcher_fingerprint_tracks_the_upstream_shader_manifest(self):
        manifest = (package.ROOT / 'crates/larp-gpu/tests/v072_cache_compat.rs').read_text(encoding='utf-8')
        rows = re.findall(r'^([a-f0-9]{64})  ([^"\s]+)', manifest, re.M)
        self.assertTrue(rows)
        self.assertEqual(len({name for _, name in rows}), len(rows))
        pack = hashlib.sha256()
        for digest, name in sorted(rows, key=lambda row: row[1]):
            pack.update(name.encode() + b'\0' + bytes.fromhex(digest))
        launcher = (package.ROOT / 'launcher/src-tauri/src/pcsetup.rs').read_text(encoding='utf-8')
        self.assertIn(f'const SHADER_PACK_SHA256: &str = "{pack.hexdigest()}";', launcher)
        self.assertRegex((package.ROOT / 'integration/shader-pack.sha256').read_text().strip(), r'^[0-9a-f]{64}$')

    def test_only_managed_data(self):
        for name in ['settings.ini', 'addons/x.dll', 'update.bat', '../user.txt', 'themes/user.ini',
                     'updater/install.bat', 'locales/../en-US.ini', 'locales/custom.ini', 'my-cars.txt', 'items.txt']:
            self.assertFalse(package.valid_data(name), name)
        for name in ['locales/zh-CN.ini', 'pricedown/g_034.png', 'xmas/flake_2.png', 'objects.txt']:
            self.assertTrue(package.valid_data(name), name)

    def test_verified_host_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'plugin.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('mods/ViceHook.dll', b'MZ-host')
                archive.writestr('bin/xinput1_4.dll', b'omit')
                archive.writestr('mods/Kerosene.asi', b'omit')
            self.assertEqual(package.vicehook(path, package.digest(path)), b'MZ-host')
            with self.assertRaises(ValueError):
                package.vicehook(path, '0' * 64)

    def test_combined_zip_matches_setup_and_uninstall_is_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / 'base.zip'
            with zipfile.ZipFile(base, 'w') as archive:
                archive.writestr('vodka.exe', b'core')
            extra = {'mods/ViceHook.dll': b'host', 'mods/Kerosene.asi': b'menu',
                     'mods/Kerosene/locales/zh-CN.ini': b'zh'}
            out, payload = root / 'bundle.zip', root / 'payload'
            names = package.assemble(base, extra, out, payload)
            with zipfile.ZipFile(out) as archive:
                for name in names:
                    self.assertEqual(archive.read(name), (payload / name).read_bytes())
            delete = package.uninstaller(names)
            self.assertIn('Kerosene.asi.off', delete)
            self.assertNotIn('settings.ini', delete)
            self.assertNotIn('/r ', delete.lower())
            for name in ['../user', 'VODKA.exe', 'mods/x:stream', 'mods/a$var']:
                with self.assertRaises(ValueError):
                    package.assemble(base, {name: b'bad'}, out, root / 'bad')
