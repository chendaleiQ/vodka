import itertools
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from ai_palette import LAUNCHER, OVERLAY, PATCH, adapt


class PaletteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        actual = Path(__file__).resolve().parents[1]
        for name in (LAUNCHER, OVERLAY, PATCH):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes((actual / name).read_bytes())

    def read(self, name):
        return (self.root / name).read_bytes().decode()

    def write(self, name, source):
        (self.root / name).write_bytes(source.encode())

    def recolor(self):
        colors = [f'aB{i:04X}' for i in range(84)]
        before, data = self.read(LAUNCHER).split('export const PALETTE_PRESETS')
        table, after = data.split('\n]', 1)
        values = iter(colors)
        table, count = re.subn(r'#[0-9A-Fa-f]{6}', lambda _: '#' + next(values), table)
        self.assertEqual(count, 84)
        self.write(LAUNCHER, before + 'export const PALETTE_PRESETS' + table + '\n]' + after)
        return [color.lower() for color in colors]

    def test_checked_in_palettes_are_idle(self):
        self.assertEqual(adapt(self.root), [])

    def test_all_rgb_values_keep_their_positions_and_no_other_changes(self):
        colors = self.recolor()
        launcher = self.read(LAUNCHER)
        rust, patch = self.read(OVERLAY), self.read(PATCH)
        self.assertEqual(adapt(self.root), [OVERLAY, PATCH])
        self.assertEqual(self.read(LAUNCHER), launcher)
        before, rest = rust.split('impl OverlayPalette {')
        body, after = rest.split('fn from_preset(')
        channels = iter(itertools.chain.from_iterable(re.findall('..', rgb) for rgb in colors))
        expected = re.sub(r'0x[\da-f]{2}', lambda _: '0x' + next(channels), body)
        self.assertEqual(self.read(OVERLAY), before + 'impl OverlayPalette {' + expected + 'fn from_preset(' + after)
        before, rest = patch.split('presets[] = {')
        body, after = rest.split('+    };', 1)
        values = iter(colors)
        expected = re.sub(r'0x[\da-f]{6}ff', lambda _: '0x' + next(values) + 'ff', body)
        self.assertEqual(self.read(PATCH), before + 'presets[] = {' + expected + '+    };' + after)
        self.assertEqual(adapt(self.root), [])
        # Exercise just the edited new-file hunk with Git, without building or running the header.
        section = self.read(PATCH).split('diff --git a/src/vodka.h ', 1)[1].split('diff --git ', 1)[0]
        subprocess.run(['git', 'apply', '--check', '-'], cwd=self.root, check=True,
                       input=('diff --git a/src/vodka.h ' + section).encode())

    def test_reject_schema_drift_before_either_file_is_written(self):
        self.recolor()
        for name, original, invalid in [
            (LAUNCHER, "id: 'paper'", "id: 'new'"),
            (LAUNCHER, "id: 'paper'", "id: 'ink'"),
            (LAUNCHER, "key: 'fg'", "key: 'extra'"),
            (LAUNCHER, "'#aB0000'", 'dynamicColor()'),
            (LAUNCHER, "'#aB0000'", "'#aB0000ff'"),
            (OVERLAY, 'const EMBER:', 'const NEW:'),
            (OVERLAY, 'pub bg: [u8; 3]', 'pub bg: [f32; 4]'),
            (PATCH, '+++ b/src/vodka.h', '+++ b/src/other.h'),
            (PATCH, 'Bg, Elevated', 'Elevated, Bg'),
            (PATCH, '"bg", "bg-elevated"', '"bg", "unknown"'),
        ]:
            with self.subTest(name=name, original=original):
                contents = self.read(name)
                self.assertIn(original, contents)
                self.write(name, contents.replace(original, invalid, 1))
                before = [self.read(path) for path in (OVERLAY, PATCH)]
                with self.assertRaises(ValueError):
                    adapt(self.root)
                self.assertEqual([self.read(path) for path in (OVERLAY, PATCH)], before)
                self.write(name, contents)


if __name__ == '__main__':
    unittest.main()
