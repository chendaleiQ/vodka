"""Exercise the real overlay dictionaries offline, including on shallow CI checkouts."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ai_overlay as overlay


class OverlayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        original = Path(__file__).resolve().parents[1]
        files = [overlay.SETTINGS, overlay.BINDINGS, overlay.MENU, overlay.ZH, overlay.PERF,
                 'integration/upstreams.json']
        self.old = {path: (original / path).read_text(encoding='utf-8') for path in files}
        for path, text in self.old.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding='utf-8')

    def edit(self, path, before, after):
        target = self.root / path
        text = target.read_text(encoding='utf-8')
        self.assertIn(before, text)
        target.write_text(text.replace(before, after, 1), encoding='utf-8')

    def adapt(self, translate):
        def git_show(args):
            self.assertEqual(args[:4], ['git', '-C', self.root, 'show'])
            return self.old[args[4].split(':')[1]].encode()
        with patch.object(overlay.subprocess, 'check_output', git_show):
            return overlay.adapt(self.root, self.root, translate)

    def test_current_menu_and_comments_are_idle(self):
        self.edit(overlay.SETTINGS, 'pub const SETTINGS', '// c("ignored", 0.0)\npub const SETTINGS')
        self.assertEqual(self.adapt(lambda *args: self.fail(args)), [])

    def test_new_options_and_retry_only_overflow(self):
        insert = r'''
    Setting {
        key: "demo", label: "Demo", about: "Show \"demo\", even on a slow PC.",
        choices: &[c("trial", 0.0)], when: When::Start("restart needed"),
    },
    untested("rain", "Rain", "Show rain.", 0x600, Kind::Bool, SWITCH, When::Now),
'''
        anchor = 'pub const SETTINGS: &[Setting] = &['
        self.edit(overlay.SETTINGS, anchor, anchor + insert)
        translations = {'Demo': '测试', 'Show "demo", even on a slow PC.': '始终显示"测试"。',
                        'trial': '试用', 'restart needed': '需重启', 'Rain': '雨', 'Show rain.': '显示雨。'}
        calls = []

        def translate(context, texts):
            calls.append(texts)
            return ['长' * 16 if s == 'Demo' and len(calls) == 1 else translations[s] for s in texts]

        self.assertEqual(self.adapt(translate), [overlay.ZH])
        self.assertEqual(calls[:2], [['Demo', 'Rain'], ['Demo']])
        out = (self.root / overlay.ZH).read_text(encoding='utf-8')
        self.assertIn(r'"demo" => ("测试", "始终显示\"测试\"。"),', out)
        self.assertIn('"rain" => ("雨", "显示雨。"),', out)
        self.assertIn('"trial" => "试用"', out)
        self.assertIn('"restart needed" => "需重启"', out)
        self.assertEqual(self.adapt(lambda *args: self.fail(args)), [])

    def test_refresh_only_changed_fields(self):
        self.edit(overlay.SETTINGS, '"Variable-rate shading."', '"Render faster."')
        self.edit(overlay.BINDINGS, '"Move / Gas (LS Up)"', '"Go forward"')
        self.edit(overlay.MENU, '"Aim sensitivity"', '"Cursor speed"')
        changes = {'Render faster.': '加快渲染。', 'Go forward': '向前走', 'Cursor speed': '指针速度'}
        self.assertEqual(self.adapt(lambda c, ts: [changes[t] for t in ts]), [overlay.ZH])
        out = (self.root / overlay.ZH).read_text(encoding='utf-8')
        for value in changes.values():
            self.assertIn(value, out)
        self.assertEqual(out.count('"vrs_enabled" =>'), 1)

    def test_f9_and_failed_retry_leave_both_files_intact(self):
        self.edit(overlay.PERF, 'line("Render",', 'line("Frame delay",')
        self.edit(overlay.SETTINGS, '"Variable-rate shading."', '"Render faster."')
        with self.assertRaisesRegex(ValueError, 'overflows'):
            self.adapt(lambda c, ts: ['延迟' * 10 if t == 'Frame delay' else '加快渲染。' for t in ts])
        self.assertEqual((self.root / overlay.ZH).read_text(encoding='utf-8'), self.old[overlay.ZH])
        self.assertEqual(self.adapt(lambda c, ts: ['延迟' for t in ts]), [overlay.ZH, overlay.PERF])
        self.assertIn('"Frame delay" => "延迟",', (self.root / overlay.PERF).read_text(encoding='utf-8'))

    def test_existing_overflow_is_shortened_without_changing_other_fields(self):
        self.edit(overlay.ZH, '"resolution" => ("分辨率",', '"resolution" => ("' + '宽' * 16 + '",')

        def translate(context, texts):
            self.assertIn('31 列', context)
            self.assertEqual(texts, ['Resolution'])
            return ['分辨率']

        self.assertEqual(self.adapt(translate), [overlay.ZH])
        self.assertEqual((self.root / overlay.ZH).read_text(encoding='utf-8'), self.old[overlay.ZH])

    def test_reject_invalid_output_without_writing(self):
        self.edit(overlay.SETTINGS, '"Variable-rate shading."', '"Render faster."')
        for invalid in ([''], ['中\n文'], ['Still English'], []):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.adapt(lambda c, ts: invalid)
        self.assertEqual((self.root / overlay.ZH).read_text(encoding='utf-8'), self.old[overlay.ZH])

    def test_wrap_and_strict_columns(self):
        self.assertTrue(overlay._fits('汉' * 15 + 'A', 31))
        self.assertFalse(overlay._fits('汉' * 16, 31))
        self.assertTrue(overlay._fits('一二三四', 4, 2))
        self.assertFalse(overlay._fits('一二，三', 4, 2))
        self.assertFalse(overlay._fits('汉ABC DEF', 4, 2))


if __name__ == '__main__':
    unittest.main()
