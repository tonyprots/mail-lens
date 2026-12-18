"""Автономный HTML, границы данных и сохранность прежних отчётов."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from mail_lens.engine import report
from mail_lens import standalone
from mail_lens.sample import demo
from mail_lens.standalone import render_html, save_report, snapshot


def overview():
    return report(demo(2026), today='2026-12-13')


class SingleFileTests(unittest.TestCase):
    def test_year_file_is_a_reopenable_story_without_letter_or_unsubscribe_links(self):
        data = overview()
        key = next(iter(data['sources']))
        data['sources'][key].update(subject='subject-only-for-full-report', domain='bulletin.example')
        data.update(lists=[dict(id='bulletin', sources=[key])], mailLinks={key:'123456789'},
                    optOut={'bulletin':'https://bulletin.example/unsubscribe'})
        data['coverage']['year_preview'] = True
        with tempfile.TemporaryDirectory() as folder:
            final = Path(folder)/'Обзор.html'
            path = standalone.save_year_report(data, final)
            self.assertEqual(path, final.with_name('Итоги 2026.html'))
            self.assertFalse(final.exists())
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            html = path.read_text(encoding='utf-8')
            self.assertIn("connect-src 'none'", html)
            self.assertNotIn('subject-only-for-full-report', html)
            saved = json.loads(re.search('id="snapshot">(.+?)</script>', html, re.S)[1])
            self.assertEqual(saved, standalone.year_snapshot(data))
            self.assertFalse({'mailLinks','optOut','optOutReview'} & saved.keys())
            self.assertTrue(saved['coverage']['year_preview'])
            self.assertTrue(all(not s['subject'] for s in saved['sources'].values()))
            self.assertIn('optOut', snapshot(data))

    def test_charset_changes_never_produce_an_unprotected_page(self):
        asset = standalone._asset
        def altered(name):
            text = asset(name)
            return text.replace('<meta charset="utf-8">', replacement) if name == 'index.html' else text
        with patch.object(standalone, '_asset', altered):
            replacement = '<meta charset="UTF-8">'
            self.assertIn('http-equiv="Content-Security-Policy"', render_html(overview()))
            replacement = ''
            with self.assertRaises(ValueError):
                render_html(overview())

    def test_missing_source_does_not_transfer_an_unsubscribe_link(self):
        data = overview()
        key = next(iter(data['sources']))
        data['sources'][key]['domain'] = 'sender.example'
        data.update(lists=[dict(id='list', title='…', sources=['stale',key])],
                    optOut={'list':'https://sender.example/unsubscribe'}, mailLinks={key:'123456789'},
                    cityRides=[dict(source=key)])
        saved = snapshot(data)
        self.assertEqual(saved['coverage']['missing_sources'], 1)
        self.assertEqual(saved['lists'][0]['title'], 'sender.example')
        self.assertEqual(saved['lists'][0]['sources'], [key])
        self.assertEqual(saved['cityRides'][0]['mode'], 'rental')
        self.assertNotIn('optOut', saved)

    def test_list_without_remaining_sources_does_not_break_snapshot(self):
        data = overview()
        refs = next(iter(data['sources']))
        keep = dict(id='keep', title='Сервис', sources=[refs])
        data.update(lists=[dict(id='lost', sources=['stale']), dict(id='empty'), keep],
                    optOut={'lost':'https://sender.example/unsubscribe'})
        saved = snapshot(data)
        self.assertEqual(saved['lists'], [keep])
        self.assertEqual(saved['coverage']['missing_sources'], 2)
        self.assertNotIn('optOut', saved)
        self.assertEqual(len(data['lists']), 3)

    def test_failed_flush_leaves_no_partial_report_or_template_summary(self):
        with tempfile.TemporaryDirectory() as folder, patch('mail_lens.standalone.os.fsync', side_effect=OSError):
            for name in ('report.html','report.templates.json'):
                with self.assertRaises(OSError):
                    standalone.write_new_file(Path(folder)/name, b'incomplete')
                self.assertEqual(list(Path(folder).iterdir()), [])

    def test_only_local_resources_and_exact_script_hash(self):
        source = render_html(overview())
        self.assertIn('rel="icon" type="image/svg+xml" href="data:image/svg+xml,', source)
        self.assertNotRegex(source, r'<link rel="stylesheet"|<script[^>]+src=')
        self.assertIn("connect-src 'none'", source)
        self.assertIn("form-action 'none'", source)
        code = re.findall('<script type="module">(.+?)</script>', source, re.S)
        self.assertEqual(len(code), 1)
        digest = base64.b64encode(hashlib.sha256(code[0].encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", source)
        self.assertNotRegex(code[0], r'(?m)^\s*(?:export|import)\b')

    def test_no_raw_mail_tokens_unverified_links_or_script_injection(self):
        data = overview()
        a, b = list(data['sources'])[:2]
        hidden = 'omitted-sensitive-field'
        attack = '</script><img src=x onerror=alert(1)>'
        data.update(token=hidden, optOut={a: hidden}, optOutReview=[hidden],
                    library=hidden, mailLinks={a:'123456789', b:hidden, 'unrelated':'123456789'})
        data['profile']['unrecognized'] = hidden
        data['sources'][a].update(subject=attack, text=hidden, body=hidden)
        data['events'][0]['attachment'] = hidden
        data['coverage']['extra'] = hidden
        html = render_html(data)
        self.assertNotIn(hidden, html)
        self.assertNotIn(attack, html)
        self.assertEqual(html.count('</script>'), 2)
        saved = json.loads(re.search('id="snapshot">(.+?)</script>', html, re.S)[1])
        self.assertEqual(saved['sources'][a]['subject'], attack)
        self.assertIs(saved['sources'][a]['body'], True)
        self.assertEqual(saved['mailLinks'], {a:'123456789'})
        self.assertEqual(data['optOut'][a], hidden)

    def test_opt_out_only_for_existing_issues_on_allowed_domains(self):
        data=overview()
        a,b=list(data['sources'])[:2]
        for ref in (a,b):data['sources'][ref]['domain']='bulletin.example'
        data.update(lists=[dict(id=k,sources=[k]) for k in (a,b)],
                    mailLinks={a:'123456789',b:'123456780'})
        direct='https://bulletin.example/unsubscribe?item=demo'
        platform='https://service.sendsay.ru/unsubscribe?list=demo'
        data.update(optOut={a:direct,b:'https://evil.example/unsubscribe','orphan':direct},
                    optOutReview={a:platform,b:platform})
        saved=snapshot(data)
        self.assertEqual(saved['optOut'],{a:direct})
        self.assertEqual(saved['optOutReview'],{b:platform})
        del data['mailLinks'][b]
        for url in ['https://bulletin.example/unsubscribe?redirect=x','http://bulletin.example/unsubscribe',
                    'https://name@bulletin.example/remove','javascript:alert("!")']:
            data.update(optOut={a:url},optOutReview={b:platform})
            saved=snapshot(data)
            self.assertNotIn('optOut',saved)
            self.assertNotIn('optOutReview',saved)

    def test_no_health_export(self):
        data = overview()
        for update in (dict(mode='health'), dict(documents=[{'title':'Личный документ'}]), dict(schema=9)):
            with self.subTest(field=next(iter(update))), self.assertRaises(ValueError):
                snapshot(dict(data, **update))

    def test_no_overwrites_private_paths_and_filename_with_spaces(self):
        with tempfile.TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
            data = overview()
            first = save_report(data)
            self.assertEqual(first, Path(home)/'.mail-lens'/'reports'/'Разбор почты.html')
            second = save_report(data)
            self.assertEqual(second.name, 'Разбор почты (2).html')
            self.assertEqual(first.read_bytes(), second.read_bytes())
            if os.name == 'posix':
                self.assertEqual(first.stat().st_mode & 0o777, 0o600)
                self.assertEqual(first.parent.stat().st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                save_report(data, first)
            with self.assertRaises(ValueError):
                save_report(data, Path(home)/'overview.txt')
            target = Path(home)/'выбор владельца.html'
            self.assertEqual(save_report(data, target), target)
            self.assertEqual(target.read_bytes(), first.read_bytes())

    @unittest.skipUnless(os.name == 'posix', 'Проверка прав Unix')
    def test_no_following_symbolic_links_or_shared_directories(self):
        with tempfile.TemporaryDirectory() as home, patch.object(Path, 'home', return_value=Path(home)):
            shared = Path(home)/'.mail-lens'
            shared.mkdir()
            shared.chmod(0o755)
            with self.assertRaises(PermissionError):
                save_report(overview())
            link = Path(home)/'link.html'
            other = Path(home)/'absent.html'
            link.symlink_to(other)
            with self.assertRaises(FileExistsError):
                save_report(overview(), link)
            self.assertFalse(other.exists())
