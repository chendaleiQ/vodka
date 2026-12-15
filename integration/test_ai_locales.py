"""No network, candidate code execution or AI credentials needed."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ai_locales as ai


class LocaleTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.kerosene = self.root / 'Kerosene'
        self.write(ai.INI, '[missing]\n')
        self.write(ai.CATALOG, 'export default {\n  "Play": "开始"\n} satisfies Record<string, string>\n')
        self.write(ai.NATIVE, """const messages: Record<string, string> = {
  'Already installed': '已安装',
}
const formatted: readonly [RegExp, string][] = [
]
""")
        self.write('Kerosene/data/locales/en-US.ini', '')
        self.write('Kerosene/data/locales/zh-CN.ini', '')
        self.write('Kerosene/data/objects.txt', '')

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode())

    def check(self, translations, expected):
        calls = []

        def translate(context, texts):
            calls.extend(texts)
            return [translations[s] for s in texts]

        self.assertEqual(ai.adapt(self.root, self.kerosene, translate), expected)
        self.assertCountEqual(calls, translations.keys())
        self.assertEqual(ai.adapt(self.root, self.kerosene, lambda *_: self.fail('duplicate request')), [])

    def test_japanese_fork_labels_fill_only_missing_keys_without_ai(self):
        self.write('launcher/src/locales/fr.ts', 'export default {"Play":"Jouer"}')
        self.write(ai.JAPANESE, 'export default {"Play":"プレイ","Bind Delete key":"設定済み"}')
        self.check({}, [ai.JAPANESE])
        result = ai._catalog(ai._read(self.root / ai.JAPANESE))
        self.assertEqual(result, ai.JA_EXTRAS | {'Play': 'プレイ', 'Bind Delete key': '設定済み'})

    def test_nested_settings_pages_are_checked_after_the_launcher_split(self):
        self.write('launcher/src/pages/settings/rows.ts', "tx('Reset this setting')")
        self.write('launcher/src/pages/saves.ts', "t('Restore a backup')")
        self.check({'Reset this setting': '重置此设置', 'Restore a backup': '还原备份'}, [ai.CATALOG])

    def test_kerosene_preserves_overrides_retires_old_keys_and_merges(self):
        key = ai.text_key('Save %zu snapshots')
        en = (f'{key}=Save %zu snapshots\ntext.keep=Keep\ntext.manual=Manual\ntext.moved=Moved\n'
              'name.category.J148=J148\nname.vehicle.123=Test Car\nname.category.Tools=Tools\n')
        zh = 'text.keep=上游\ntext.manual=原版\n'
        self.write('Kerosene/data/locales/en-US.ini', en)
        self.write('Kerosene/data/locales/zh-CN.ini', zh)
        self.write('Kerosene/data/objects.txt', 'Lights|id\nLights|another\n')
        self.write('Kerosene/src/menu.cpp', '''
// i18n::tr("Old comment");
m.toggle("Show grid", &flag, ""); i18n::tr("Save %zu snapshots");
i18n::tr("Runtime only %s");
''')
        self.write(ai.INI, '''# Keep this comment
[missing]
text.old=已废弃
text.keep=本地
[replace]
text.manual=指定
text.moved=保留
[category]
Old=旧分类
''')
        self.check({'Save %zu snapshots': '保存 %zu 个快照', 'Tools': '工具',
                    'Lights': '灯光', 'Show grid': '显示网格'}, [ai.INI])
        dictionary = self.root / ai.INI
        self.assertIn('# Keep this comment', ai._read(dictionary))
        self.assertNotIn('text.old=', ai._read(dictionary))
        self.assertNotIn('Old=', ai._read(dictionary))
        merge = ai._zh['merge']
        with patch.dict(merge.__globals__, DICTIONARY=dictionary):
            merged = merge(en.encode(), zh.encode())
            self.assertEqual(merged, merge(en.encode(), merged))
        result = ai.entries(merged)
        self.assertEqual(result, {'text.keep': '上游', 'text.manual': '指定', 'text.moved': '保留',
                                  'name.category.Lights': '灯光', 'name.category.Tools': '工具',
                                  key: '保存 %zu 个快照', ai.text_key('Show grid'): '显示网格'})

    def test_launcher_fills_catalog_and_fixed_native_errors(self):
        self.write('launcher/src/locales/fr.ts', 'export default {"Play":"Jouer", "New option":"Nouvelle"}')
        self.write('launcher/src/main.ts', '''
// t("Comment")
tx('Ready {0}', name)
const row = { label: "Color", title: 'DLSS' }
''')
        self.write('launcher/src-tauri/src/config.rs', '''
ensure!(ok, "Already installed");
bail!("Invalid cache limit");
#[cfg(test)] mod tests { bail!("Never ship this"); }
''')
        self.check({'New option': '新增选项', 'Ready {0}': '就绪 {0}', 'Color': '颜色 "甲"',
                    'Invalid cache limit': '缓存限制无效'}, [ai.CATALOG, ai.NATIVE])
        catalog = ai._catalog(ai._read(self.root / ai.CATALOG))
        self.assertEqual(catalog['Play'], '开始')
        self.assertEqual(catalog['Color'], '颜色 "甲"')
        self.assertIn('"Invalid cache limit": "缓存限制无效"', ai._read(self.root / ai.NATIVE))

    def test_no_ai_for_counters_or_stale_foreign_keys(self):
        self.write('Kerosene/data/locales/en-US.ini', 'text.counter=%d / %d\n')
        self.write('launcher/src/locales/fr.ts', 'export default {"Play":"Jouer", "Retired":"Retiré"}')
        self.write('launcher/src/locales/es.ts', 'export default {"Play":"Jugar"}')
        self.check({}, [ai.INI])
        self.assertIn('text.counter=%d / %d', ai._read(self.root / ai.INI))

    def test_backend_template_keeps_handwritten_routing(self):
        self.write('launcher/src/backend-text.ts', "  [/^Cache mode: (.+)$/, 'Cache mode: {0}'],")
        path = self.root / 'launcher/src-tauri/src/cache.rs'
        self.write(path, 'bail!("Cache mode: {mode}");')
        with patch.object(ai, '_previous', return_value={path: ''}):
            self.check({'Cache mode: {0}': '缓存模式：{0}'}, [ai.CATALOG])

    def test_new_simple_native_format_escapes_regex_and_preserves_argument(self):
        path = self.root / 'launcher/src-tauri/src/cache.rs'
        old = 'bail!("Previously formatted {old}");'
        self.write(path, old + 'bail!("Invalid [size]: {size}.");')
        with patch.object(ai, '_previous', return_value={path: old}):
            self.check({'Invalid [size]: {0}.': '大小无效：{0} 元'}, [ai.NATIVE])
        native = ai._read(self.root / ai.NATIVE)
        self.assertIn(json.dumps(r'^Invalid\ \[size\]:\ (.+)\.$'), native)
        self.assertIn('"大小无效：$1 元"', native)

    def test_invalid_answer_never_writes_even_an_earlier_dictionary(self):
        self.write('Kerosene/data/locales/en-US.ini', 'text.new=Count %d\n')
        self.write('launcher/src/main.ts', "t('Size {0}')")
        for bad in ('wrong {0}', '大小', '大小 {0}\n[replace]', '大小 {0}<img>', '大小 {0}\u2028'):
            def translate(context, texts):
                return ['数量 %d' if s == 'Count %d' else bad for s in texts]

            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ai.adapt(self.root, self.kerosene, translate)
        for value in ('数量 %s', '数量 %d %n', '数量 %d\ntext.key=错误'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ai.adapt(self.root, self.kerosene, lambda *_: [value])
        self.assertEqual(ai._read(self.root / ai.INI), '[missing]\n')


if __name__ == '__main__':
    unittest.main()
