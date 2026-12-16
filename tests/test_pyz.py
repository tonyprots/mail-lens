"""Запуск одного файла без распаковки, доступа к почте и открытия браузера."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import build_pyz
from mail_lens import __version__, server


class PortableApplication(unittest.TestCase):
    def test_only_code_skill_and_served_resources_are_included(self):
        data = build_pyz.build()
        self.assertEqual(data, build_pyz.build())
        root = Path(build_pyz.__file__).parent
        assets = {'mail_lens/static/' + name for name in server._ASSETS}
        with zipfile.ZipFile(BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn('skills/mail-lens/SKILL.md', archive.namelist())
            self.assertIn(b'2026 Mail Lens contributors',archive.read('LICENSE'))
            self.assertIn('mail_lens/templates.py', archive.namelist())
            self.assertEqual({name for name in archive.namelist() if '/static/' in name}, assets)
            for name in archive.namelist():
                if name == '__main__.py':
                    continue
                if name not in assets and name not in ('LICENSE','skills/mail-lens/SKILL.md','mail_lens/setup.md'):
                    self.assertRegex(name, r'^mail_lens/(?:finance/|life/)?[a-z_]+\.py$')
                self.assertEqual(archive.read(name), (root / name).read_bytes())

    def test_isolated_launch_and_resource_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder) / 'Разбор почты.pyz'
            def run(*args):
                proc = subprocess.run([sys.executable, '-I', '-B', '-S', *args], cwd=folder,
                                      capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors='replace'))
                return proc.stdout
            run(build_pyz.__file__, app)
            self.assertEqual(run(app, '--version').decode().strip(), __version__)
            self.assertIn('--audit-templates', run(app, '--help').decode())
            checks=run(app,'--check-templates','order-ru+generic+columns','taxi-ru+columns+reverse')
            self.assertEqual(checks.decode().splitlines(),['order-ru+generic+columns — совпало',
                                                          'taxi-ru+reverse+columns — совпало'])
            self.assertEqual(list(app.parent.iterdir()),[app])
            run('-c', """
import sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from mail_lens import server
from mail_lens.life.postcards import known

def check(status, data, mime):
    assert status == 200 and data and mime == server._ASSETS[name]

for name in server._ASSETS:
    request = SimpleNamespace(_host=lambda: True, _send=check, path='/' + name)
    server.Handler.do_GET(request)
assert known('Нижний Тагил') == 'Нижний Тагил'
""", app)
