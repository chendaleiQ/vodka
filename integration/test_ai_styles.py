from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ai_styles as styles


class StyleTests(unittest.TestCase):
    def test_follow_the_same_scale_as_the_menus(self):
        for value in ('14px', '16px', '24px'):
            self.assertEqual(styles._options('font-size', value), [])
        self.assertEqual(styles._options('font-size', '15px'), ['14px', '16px'])
        self.assertEqual(styles._options('font-size', '27px'), ['16px', '24px'])

    def test_only_new_literal_controls(self):
        before = '.old-label { color: white; }\n'
        now = before.replace('white', 'black') + '''
.new-card { color: #cecece; background-color: white; font-size: 17px; padding: 4px; }
.icon-button { color: #000; }
.new-panel { color: var(--fg); border-radius: 8px; font-family: monospace; }
.logo { color: #abc; }
'''
        plan = list(styles._plan(before, now))
        self.assertEqual([now[a:b] for (a, b), _ in plan], ['#cecece', 'white', '17px', '8px'])
        self.assertEqual(list(styles._plan(now, now)), [])

    def test_preserve_unrelated_styles_and_reject_arbitrary_css(self):
        with TemporaryDirectory() as tmp, patch.object(styles.subprocess, 'check_output', return_value=b''):
            root = Path(tmp)
            for name in styles.FILES:
                (root / name).parent.mkdir(exist_ok=True, parents=True)
                (root / name).touch()
            css = root / styles.FILES[0]
            sample = b'.cache-dialog {\r\n  border-radius: 6px; color: #eee; top: 10px;\r\n}'
            css.write_bytes(sample)
            with self.assertRaises(ValueError):
                styles.adapt(root, lambda _: ['var(--r)', 'url(file://bad)'])
            self.assertEqual(css.read_bytes(), sample)
            self.assertEqual(styles.adapt(root, lambda _: ['var(--r)', 'var(--fg)']), [styles.FILES[0]])
            self.assertEqual(css.read_bytes(), sample.replace(b'6px', b'var(--r)').replace(b'#eee', b'var(--fg)'))
