"""Exercise real Git merges with offline, deterministic model substitutes."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import ai_conflicts as ai


def git(repo, *args, check=True):
    return subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=repo,
                          check=check, capture_output=True).stdout


def put(repo, name, body):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return path


CSS = 'launcher/src/shell.css'
ZH = 'launcher/src/locales/zh-CN.ts'
BASE = b'.setting-label {\n  font-size: 14px;\n}\n'
OURS = BASE.replace(b'14', b'16')
THEIRS = BASE.replace(b'14', b'15')


class ConflictTests(unittest.TestCase):
    def test_checked_in_patch_can_be_rebased(self):
        patch = (Path(__file__).resolve().parents[1] / ai.PATCH).read_bytes()
        self.assertIn(ai.UI, ai._patch_files(patch))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.no_ai = Mock(side_effect=AssertionError('unexpected model call'))

    def conflict(self, name=CSS, base=BASE, ours=OURS, theirs=THEIRS):
        git(self.root, 'init', '-q')
        git(self.root, 'config', 'user.name', 'Offline Test')
        git(self.root, 'config', 'user.email', 'test@example.invalid')
        for label, data in [('base', base), ('ours', ours), ('theirs', theirs)]:
            if label == 'theirs':
                git(self.root, 'checkout', '-q', '-b', 'upstream', 'HEAD^')
            file = put(self.root, name, data)
            git(self.root, 'add', '--', name)
            git(self.root, 'commit', '-qm', label)
            if label == 'ours':
                git(self.root, 'branch', 'fork')
        git(self.root, 'checkout', '-q', 'fork')
        git(self.root, 'merge', '--no-commit', 'upstream', check=False)
        self.assertTrue(git(self.root, 'ls-files', '-u'))
        return file

    def test_stage_only_selected_lines_and_keep_independent_edits(self):
        suffix = b'.button {\n  width: 18px;\n}\n'
        path = self.conflict(CSS, BASE + suffix, OURS + suffix, THEIRS + suffix.replace(b'18', b'21'))
        choose = Mock(return_value='  font-size: 16px;')
        self.assertEqual(ai.resolve(self.root, [CSS], choose), [CSS])
        choose.assert_called_once_with(CSS, '  font-size: 14px;\n', '  font-size: 16px;\n', '  font-size: 15px;\n')
        self.assertEqual(path.read_bytes(), OURS + suffix.replace(b'18', b'21'))
        self.assertEqual(git(self.root, 'show', ':' + CSS), path.read_bytes())
        self.assertFalse(git(self.root, 'ls-files', '-u'))
        self.assertEqual(ai.resolve(self.root, [], self.no_ai), [])

    def test_all_launcher_languages_merge_independent_new_keys_together(self):
        names = [f'launcher/src/locales/{locale}.ts'
                 for locale in 'ar de es fr it ja ko pl pt-BR ru tr zh-CN zh-TW'.split()]
        git(self.root, 'init', '-q', '-b', 'main')
        git(self.root, 'config', 'user.name', 'Offline Test')
        git(self.root, 'config', 'user.email', 'test@example.invalid')
        for label, row in [('base', ''), ('fork', '  "Delete": "DEL",\n'), ('upstream', '  "Undo": "Undo",\n')]:
            if label == 'upstream':
                git(self.root, 'checkout', '-qb', 'upstream', 'HEAD^')
            for name in names:
                put(self.root, name, ('export default {\n' + row + '  "Key": "Key",\n}\n').encode())
            git(self.root, 'add', '.')
            git(self.root, 'commit', '-qm', label)
        git(self.root, 'checkout', '-q', 'main')
        git(self.root, 'merge', '--no-commit', 'upstream', check=False)
        with self.assertRaisesRegex(ValueError, 'review required'):
            ai.resolve(self.root, names + ['crates/larp-gpu/src/framewarp.rs'], self.no_ai)
        with self.assertRaisesRegex(ValueError, 'Too many'):
            ai.resolve(self.root, names + [f'launcher/src/locales/{n}.ts' for n in ('aa', 'ab', 'ac', 'ad')], self.no_ai)
        self.assertEqual(ai.resolve(self.root, names, self.no_ai), names)
        self.assertFalse(git(self.root, 'ls-files', '-u'))
        for name in names:
            merged = git(self.root, 'show', ':' + name)
            self.assertIn(b'"Delete": "DEL"', merged)
            self.assertIn(b'"Undo": "Undo"', merged)

    def test_reject_model_inventions_and_duplicated_rows(self):
        path = self.conflict()
        original = path.read_bytes()
        for answer in ('', '  font-size: 17px;', '  font-size: 16px;\n  font-size: 15px;',
                       '  font-size: 16px;\n@import "x";', '  font-size: 14px;'):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                ai.resolve(self.root, [CSS], Mock(return_value=answer))
            self.assertEqual(path.read_bytes(), original)
            self.assertTrue(git(self.root, 'ls-files', '-u'))

    def test_catalog_insertions_keep_both_and_validate_placeholders(self):
        left = '  "Label {0}": "标签 {0}",\n'
        right = '  "Save": "保存",\n'
        def catalog(rows):
            return ('export default {\n' + rows + '}\n').encode()
        path = self.conflict(ZH, catalog('  "Open": "打开",\n'), catalog('  "Open": "开启",\n' + left),
                             catalog('  "Open": "打开文件",\n' + right))
        left = '  "Open": "开启",\n' + left
        with self.assertRaises(ValueError):
            ai.resolve(self.root, [ZH], Mock(return_value=left))
        with self.assertRaises(ValueError):
            ai.resolve(self.root, [ZH], Mock(return_value=left.replace('标签 {0}', '标签') + right))
        self.assertEqual(ai.resolve(self.root, [ZH], Mock(return_value=left + right)), [ZH])
        self.assertEqual(path.read_bytes(), catalog(left + right))

    def test_disjoint_additions_and_adjacent_edits_are_deterministic(self):
        path = self.conflict(CSS, BASE, OURS.replace(b'}', b'  color: red;\n}'),
                             BASE.replace(b'}', b'  gap: 8px;\n}'))
        self.assertEqual(ai.resolve(self.root, [CSS], self.no_ai), [CSS])
        self.assertEqual(path.read_bytes(), OURS.replace(b'}', b'  color: red;\n  gap: 8px;\n}'))

    def test_reject_sensitive_paths_binary_and_links(self):
        for name in ('.github/workflows/build.yml', 'launcher/tests/ui.test.ts', 'launcher/src/updater.ts',
                     'launcher/src/locales/../main.ts', 'src/ui.cpp', '/tmp/shell.css', 'integration/sync.py'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ai.resolve(self.root, [name], self.no_ai)
        path = self.conflict(CSS, b'old\0', b'local\0', b'new\0')
        with self.assertRaisesRegex(ValueError, 'binary'):
            ai.resolve(self.root, [CSS], self.no_ai)
        path.unlink()
        path.symlink_to(put(self.root, 'victim', b'unchanged'))
        with self.assertRaisesRegex(ValueError, 'symbolic'):
            ai.resolve(self.root, [CSS], self.no_ai)
        self.assertEqual(path.read_bytes(), b'unchanged')

    def test_reject_code_inside_locale_file(self):
        self.conflict(ZH, b'fn();\n', b'run();\n', b'exec();\n')
        with self.assertRaisesRegex(ValueError, 'presentation'):
            ai.resolve(self.root, [ZH], self.no_ai)

    def plugin(self, base, ours, theirs, name=ai.UI):
        self.old, self.new = self.root / 'old', self.root / 'new'
        put(self.old, name, base)
        put(self.new, name, theirs)
        work = self.root / 'build'
        path = put(work, name, base)
        put(work, 'src/updates.cpp', b'original\n')
        put(self.old, 'src/updates.cpp', b'original\n')
        put(self.new, 'src/updates.cpp', b'upstream edit\n')
        git(work, 'init', '-q')
        git(work, 'add', '.')
        tree = git(work, 'write-tree').decode().strip()
        path.write_bytes(ours)
        put(work, ai.HEADER, b'// launcher palette\n')
        (work / 'standalone').mkdir()
        (work / 'src/updates.cpp').rename(work / 'standalone/updates.cpp')
        git(work, 'add', '--all')
        patch = git(work, 'diff', '--cached', '-M', tree)
        return put(self.root, ai.PATCH, patch)

    def test_rebase_actual_conflict_and_preserve_renames_additions_and_inputs(self):
        base = b'const float kRowH = 12.f;\n// context\n'
        upstream = base.replace(b'12', b'15') + b'\n// new UI\n'
        patch = self.plugin(base, base.replace(b'12', b'16'), upstream)
        choose = Mock(side_effect=lambda name, original, left, right: left)
        before = {p: p.read_bytes() for d in (self.old, self.new) for p in d.rglob('*') if p.is_file()}
        self.assertEqual(ai.rebase_patch(self.root, self.old, self.new, choose), [ai.PATCH])
        choose.assert_called_once()
        first = patch.read_bytes()
        self.assertEqual(ai.rebase_patch(self.root, self.old, self.new, self.no_ai), [])
        self.assertEqual(first, patch.read_bytes())
        self.assertEqual(before, {p: p.read_bytes() for d in (self.old, self.new) for p in d.rglob('*') if p.is_file()})
        git(self.new, 'apply', '--ignore-space-change', str(patch))
        self.assertEqual((self.new / ai.UI).read_bytes(), b'const float kRowH = 16.f;\n// context\n\n// new UI\n')
        self.assertEqual((self.new / ai.HEADER).read_bytes(), b'// launcher palette\n')
        self.assertEqual((self.new / 'standalone/updates.cpp').read_bytes(), b'upstream edit\n')

    def test_keep_launcher_theme_when_upstream_panel_color_changes(self):
        base = b'        rect(bx, by, bw, bh, 0x0B0814FA);\n'
        local = base.replace(b'0x', b'launcher ? th::Panel : 0x')
        patch = self.plugin(base, local, base.replace(b'0x0B0814FA', b'0x110000FF'))
        self.assertEqual(ai.rebase_patch(self.root, self.old, self.new, self.no_ai), [ai.PATCH])
        git(self.new, 'apply', str(patch))
        self.assertEqual((self.new / ai.UI).read_bytes(), local.replace(b'0x0B0814FA', b'0x110000FF'))

    def test_panel_color_next_to_local_prompt_wrap(self):
        base = b'    rect(bx, by, bw, bh, 0x0B0814FA);\n    text(prompt);\n'
        local = base.replace(b'0x', b'launcher ? th::Panel : 0x').replace(b'text(prompt)', b'text(fit(prompt))')
        upstream = base.replace(b'0x0B0814FA', b'0x110000FF')
        patched = ai._merge(ai.UI, base, local, upstream, self.no_ai)
        self.assertEqual(patched, local.replace(b'0x0B0814FA', b'0x110000FF'))
        with self.assertRaisesRegex(ValueError, 'presentation'):
            ai._merge(ai.UI, base, local, upstream.replace(b'text(prompt)', b'new_code()'), self.no_ai)

    def test_rebase_context_only_requires_no_decision(self):
        base = b'// label\n// heading\nint value = 1;\n'
        patch = self.plugin(base, base.replace(b'1', b'2'), base.replace(b'label', b'caption'))
        self.assertEqual(ai.rebase_patch(self.root, self.old, self.new, self.no_ai), [ai.PATCH])
        git(self.new, 'apply', str(patch))
        self.assertEqual((self.new / ai.UI).read_bytes(), b'// caption\n// heading\nint value = 2;\n')

    def test_non_ui_conflict_and_unsafe_patch_leave_original_untouched(self):
        patch = self.plugin(b'set(1);\n', b'set(2);\n', b'set(3);\n', 'src/settings.cpp')
        original = patch.read_bytes()
        with self.assertRaisesRegex(ValueError, 'non-UI'):
            ai.rebase_patch(self.root, self.old, self.new, self.no_ai)
        self.assertEqual(patch.read_bytes(), original)
        patch.write_bytes(original.replace(b'src/settings.cpp', b'../unsafe'))
        with self.assertRaisesRegex(ValueError, 'target'):
            ai.rebase_patch(self.root, self.old, self.new, self.no_ai)


if __name__ == '__main__':
    unittest.main()
