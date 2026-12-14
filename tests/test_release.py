"""Проверки комплекта для публикации не требуют сети или настроек почты."""
from pathlib import Path
import re
import tomllib
import unittest

import build_pyz
from mail_lens import __version__, server


ROOT = Path(__file__).resolve().parents[1]


class ReleaseTest(unittest.TestCase):
    def test_release_links_and_version(self):
        parts = __version__.split('.')
        suffix = ''.join(parts[:2] if parts[-1] == '0' else parts).removeprefix('0')
        manifest = 'sha256-v' + suffix + '.txt'
        docs = [ROOT / 'README.md', ROOT / 'llms.txt', ROOT / 'SECURITY.md', ROOT / 'skills/mail-lens/SKILL.md',
                ROOT / 'mail_lens/setup.md', *(ROOT / 'docs').rglob('*.md')]
        for path in docs:
            text = path.read_text(encoding='utf-8')
            for name in re.findall(r'sha256-v\d+\.txt', text):
                self.assertEqual(name, manifest, path.name)
            for version in re.findall(r'(?<![\d.])\b0\.\d+\.\d+\b', text):
                self.assertEqual(version, __version__, path.name)
            if path.name in ('install.md', 'README.md'):
                self.assertIn(manifest, text)
            if path.name in ('README.md', 'SKILL.md', 'setup.md'):
                self.assertIn('https://yandex.ru/dev/yandex-360/mcp/ru/mail', text)
                self.assertIn('платная подписка Яндекс 360', text)
        changes = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertEqual(re.search(r'^## (\S+)', changes, re.M)[1], __version__)

    def test_public_guide_links_to_current_release_and_demo(self):
        project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
        url = project['urls']['Homepage']
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        guide = (ROOT / 'llms.txt').read_text(encoding='utf-8')
        for text in (readme, guide):
            self.assertIn(f']({url}/releases/tag/v{__version__})', text)
        downloads = re.findall(re.escape(url) + r'/releases/download/([^)]*)\)', readme)
        self.assertEqual(len(downloads), 3)
        for download in downloads:
            self.assertTrue(download.startswith(f'v{__version__}/'))
        for path in re.findall(re.escape(url) + r'/blob/main/([^)]*)\)', guide):
            self.assertTrue((ROOT / path).is_file(), path)
        for image in ('icon.svg', 'year.gif', 'newsletters.png', 'subscriptions.png', 'orders.png'):
            self.assertIn('docs/' + image, readme)
            self.assertTrue((ROOT / 'docs' / image).is_file(), image)

    def test_repository_url_and_assets_are_consistent(self):
        data = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        url = data['project']['urls']['Homepage']
        self.assertRegex(url, r'^https://github\.com/[\w-]+/mail-lens$')
        self.assertNotIn('username', url)
        self.assertEqual(data['project']['urls']['Issues'], url + '/issues')
        self.assertIn('](' + url + ')', (ROOT / 'README.md').read_text(encoding='utf-8'))
        self.assertIn("projectURL='" + url + "'", (ROOT / 'mail_lens/static/stamp.mjs').read_text(encoding='utf-8'))
        resources = data['tool']['setuptools']['package-data']['mail_lens']
        self.assertEqual(set(resources), {'setup.md'} | {'static/' + name for name in server._ASSETS})
        self.assertEqual(set(build_pyz._ASSETS.split()), set(server._ASSETS))
        self.assertFalse(any('*' in name for name in resources))
