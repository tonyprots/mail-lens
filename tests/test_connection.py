"""Автозапуск из Claude Code без доступа к окружению, почте или браузеру."""
import io
import ssl
import subprocess
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mail_lens import __main__ as cli
from mail_lens import connection, server, yandex
from mail_lens.intake import InputError


_URL = 'https://mcp.360.yandex.net/v1/mail/mcp'
_SECRET = 'fake-' * 6
_HEADER = 'Authorization: OAuth ' + _SECRET


class ClaudeConnectionTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(connection, 'os', SimpleNamespace(environ={})))
        stack.enter_context(patch.object(connection.Path, 'home', return_value=Path('test-home')))
        self.which = stack.enter_context(patch.object(connection.shutil, 'which', return_value='test-cli'))
        self.run = stack.enter_context(patch.object(connection.subprocess, 'run'))
        self.mail = stack.enter_context(patch.object(connection, 'YandexMail'))

    def response(self, url=_URL, header=_HEADER, code=0):
        raw = f'  Server URL: {url}\r\n  Headers:\r\n    {header}\r\n'
        self.run.return_value = subprocess.CompletedProcess([], code, stdout=raw.encode())

    def reject(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), self.assertRaises(InputError) as error:
            connection.claude_connection()
        self.assertFalse(_SECRET in str(error.exception) + output.getvalue())
        self.assertFalse(self.mail.called)

    def test_only_configured_server_passes_secret_to_mail_client(self):
        self.response()
        self.assertIs(connection.claude_connection(), self.mail.return_value)
        self.which.assert_called_once_with('claude')
        self.assertEqual(self.run.call_count, 1)
        args, kwargs = self.run.call_args
        self.assertEqual(args, (['test-cli', 'mcp', 'get', 'yandex_mail'],))
        self.assertEqual(kwargs['cwd'], Path('test-home'))
        self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
        self.assertEqual(kwargs['stderr'], subprocess.PIPE)
        self.assertEqual(kwargs['stdout'], subprocess.PIPE)
        self.assertFalse(kwargs.get('shell'))
        self.assertGreater(kwargs['timeout'], 0)
        self.assertEqual(self.mail.call_count, 1)
        self.assertTrue(self.mail.call_args.args == (_SECRET,))

    def test_other_or_ambiguous_endpoint_is_rejected(self):
        for url in ('https://example.invalid/v1/mail/mcp', _URL.replace('https:', 'http:'),
                    _URL + '/other', _URL + '?redirect=1', _URL + '\nURL: ' + _URL):
            with self.subTest(url=url):
                self.response(url=url)
                self.reject()

    def test_invalid_or_duplicate_credentials_and_failed_command_are_private(self):
        for header in ('', 'Authorization: OAuth short', 'Authorization: Bearer ' + _SECRET,
                       _HEADER + '\n' + _HEADER):
            self.response(header=header)
            self.reject()
        self.response(code=1)
        self.reject()
        for failure in (OSError(_SECRET), subprocess.TimeoutExpired('test-cli', 1, output=_SECRET)):
            self.run.side_effect = failure
            self.reject()

    def test_no_cli_means_no_subprocess(self):
        self.which.return_value = None
        self.reject()
        self.run.assert_not_called()

    def test_only_confirmed_missing_server_allows_manual_login(self):
        absent = b'No MCP server found with name: yandex_mail\n'
        for out, err in [(absent, b''), (b'', absent)]:
            self.run.return_value = subprocess.CompletedProcess([], 1, out, err)
            with self.assertRaises(connection.MissingConnection):
                connection.claude_connection()
        self.run.return_value = subprocess.CompletedProcess([], 1, _HEADER.encode(), absent)
        with self.assertRaises(connection.ConnectionProblem) as failure:
            connection.claude_connection()
        self.assertNotIn(_SECRET, str(failure.exception))
        self.assertEqual(failure.exception.code, 'connection_check_failed')
        self.response(header='Authorization: OAuth ***')
        with self.assertRaises(connection.ConnectionProblem) as failure:
            connection.claude_connection()
        self.assertEqual(failure.exception.code, 'connection_invalid')
        self.mail.assert_not_called()


class MailTrustTests(unittest.TestCase):
    def test_empty_python_ca_store_can_use_os_roots_without_relaxing_verification(self):
        context = Mock(verify_flags=0)
        context.cert_store_stats.return_value = {'x509_ca': 0}
        yandex._mail_tls_context.cache_clear()
        self.addCleanup(yandex._mail_tls_context.cache_clear)
        with patch.object(ssl, 'SSLContext', return_value=context) as create, \
                patch('os.environ', {}), patch.object(Path, 'is_file', return_value=True), \
                patch('sys.platform', 'darwin'):
            yandex._mail_tls_context()
        create.assert_called_once_with(ssl.PROTOCOL_TLS_CLIENT)
        context.load_default_certs.assert_called_once_with(ssl.Purpose.SERVER_AUTH)
        context.load_verify_locations.assert_called_once_with(cafile='/etc/ssl/cert.pem')

    def test_existing_or_explicit_trust_settings_are_left_alone(self):
        for count, env in [(1, {}), (0, {'SSL_CERT_DIR': 'custom'}), (0, {'SSL_CERT_FILE': 'custom'})]:
            with self.subTest(count=count, env=env), patch('os.environ', env), \
                    patch.object(Path, 'is_file', return_value=True), patch('sys.platform', 'darwin'):
                context = Mock()
                context.cert_store_stats.return_value = {'x509_ca': count}
                yandex.load_mail_roots(context)
                context.load_verify_locations.assert_not_called()


class OpenTests(unittest.TestCase):
    def app(self, **kwargs):
        # Для проверки action достаточно номера порта, открывать сокет не требуется.
        with patch.object(server.ThreadingHTTPServer, '__init__', return_value=None), \
                patch.object(server.App, 'server_port', 0, create=True):
            return server.App(**kwargs)

    def test_initial_report_consumed_once(self):
        report = {'profile': {'sent': 2}}
        app = self.app(initial=report)
        self.assertIs(app.action('/api/open', {})['report'], report)
        self.assertIsNone(app.initial)
        self.assertEqual(app.action('/api/open', {}), {})

    def test_only_explicit_local_option_can_start_one_scan(self):
        with patch.object(server.threading, 'Thread') as thread:
            app = self.app()
            self.assertEqual(app.action('/api/open', {'claude_texts': 5}), {})
            thread.assert_not_called()
            app = self.app(claude_texts=0)
            job = app.action('/api/open', {'bodies': 500})
            self.assertEqual(job, {'job': app.job.id})
            self.assertEqual(thread.call_args.kwargs['args'][0],
                             {'mode': 'general', 'history': True, 'bodies': 0})
            self.assertEqual(thread.call_args.kwargs['kwargs'], {'from_claude': True})
            app.action('/api/cancel', {})
            self.assertEqual(app.action('/api/open', {}), {})
            thread.return_value.start.assert_called_once_with()


class CommandLineTests(unittest.TestCase):
    def test_manual_interface_and_explicit_claude_limits(self):
        for args, limit in ((['--manual'], None), (['--claude'], 0), (['--claude', '--texts', '0'], 0),
                            (['--claude', '--texts', '100'], 100), (['--claude', '--texts', '50001'], 50001)):
            with self.subTest(args=args), patch.object(cli, 'start') as start, \
                    patch('sys.argv', ['mail-lens', *args]):
                cli.main()
                start.assert_called_once_with(claude_texts=limit)

    def test_invalid_or_unapproved_read_never_opens_browser(self):
        for args in (['--texts', '1'], ['--claude', '--texts', '-1'],
                     ['--claude', '--texts', '0.5'], ['--claude', '--texts']):
            with self.subTest(args=args), patch.object(cli, 'start') as start, \
                    patch('sys.argv', ['mail-lens', *args]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as failure:
                    cli.main()
                self.assertEqual(failure.exception.code, 2)
                start.assert_not_called()
