"""Выбор подключённого ящика. Тесты не запускают CLI и не читают окружение."""
import io
import json
import subprocess
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mail_lens import agent, connection
from mail_lens.intake import InputError


_TOKEN = 'synthetic-only-' * 2
_AUTH = 'OAuth ' + _TOKEN
_URL = 'https://mcp.360.yandex.net/v1/mail/mcp'


def config(**transport):
    settings = {'type': 'streamable_http', 'url': _URL, 'bearer_token_env_var': None,
                'http_headers': {'Authorization': _AUTH}, 'env_http_headers': None,
                'http_headers_helper': None, 'http_headers_helper_env_vars': []}
    settings.update(transport)
    return {'name': 'yandex_mail', 'enabled': True, 'disabled_reason': None,
            'transport': settings, 'enabled_tools': None, 'disabled_tools': None}


class AgentConnectionTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.environment = Mock()
        self.environment.get.return_value = _AUTH
        stack.enter_context(patch.object(connection, 'os', SimpleNamespace(environ=self.environment)))
        stack.enter_context(patch.object(connection.Path, 'home', return_value=Path('test-home')))
        self.which = stack.enter_context(patch.object(connection.shutil, 'which', return_value='test-cli'))
        self.run = stack.enter_context(patch.object(connection.subprocess, 'run'))
        self.claude = stack.enter_context(patch.object(connection, 'claude_connection'))
        self.mail = stack.enter_context(patch.object(connection, 'YandexMail'))
        self.https = stack.enter_context(patch('http.client.HTTPSConnection', side_effect=AssertionError))

    def response(self, value, code=0, error=b''):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.run.return_value = subprocess.CompletedProcess([], code, stdout=raw, stderr=error)

    def reject(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), self.assertRaises(InputError) as err:
            connection.agent_connection()
        self.assertNotIn(_TOKEN, str(err.exception)+output.getvalue())
        self.mail.assert_not_called()
        self.claude.assert_not_called()

    def test_explicit_header_uses_only_codex(self):
        self.response(config(http_headers={'authorization': _AUTH}))
        self.assertIs(connection.agent_connection(), self.mail.return_value)
        self.mail.assert_called_once_with(_TOKEN)
        self.environment.get.assert_not_called()
        self.claude.assert_not_called()
        self.which.assert_called_once_with('codex')
        self.assertEqual(self.run.call_args.args[0], ['test-cli','mcp','get','yandex_mail','--json'])
        args = self.run.call_args.kwargs
        self.assertEqual(args['cwd'], Path('test-home'))
        self.assertEqual(args['stdin'], subprocess.DEVNULL)
        self.assertEqual(args['stdout'], subprocess.PIPE)
        self.assertEqual(args['stderr'], subprocess.PIPE)
        self.assertGreater(args['timeout'], 0)
        self.assertFalse(args.get('shell'))

    def test_named_connection_is_reused_on_every_start_without_prompt(self):
        with patch.object(agent, 'prompt_connection') as prompt:
            self.response(config())
            for _ in range(2):
                self.assertIs(agent._connection(None, True, False), self.mail.return_value)
            self.response(b'', 1, connection._ABSENT)
            self.assertIs(agent._connection(None, True, False), self.claude.return_value)
        prompt.assert_not_called()

    def test_only_the_named_mail_header_is_read(self):
        for name in ('YANDEX_MAIL_AUTHORIZATION','YANDEX_360_MAIL_OAUTH_TOKEN'):
            self.environment.get.reset_mock()
            self.response(config(http_headers=None, env_http_headers={'Authorization':name}))
            self.assertIs(connection.agent_connection(), self.mail.return_value)
            self.environment.get.assert_called_once_with(name)
            self.mail.assert_called_with(_TOKEN)
        self.claude.assert_not_called()

    def test_no_other_mailbox_when_configuration_is_ambiguous_or_disabled(self):
        env = {'Authorization': 'YANDEX_MAIL_AUTHORIZATION'}
        for item in (dict(config(), name='other'), dict(config(),enabled=False),
                     dict(config(),disabled_reason='policy'), dict(config(),enabled_tools=[]),
                     dict(config(),disabled_tools=['mail.read_message']),
                     config(type='stdio'),config(url=_URL+'?x=1'),config(url=_URL+'/'),
                     config(url='https://example.invalid'),config(http_headers=None),
                     config(http_headers_helper={'command':'other'}),config(env_http_headers=env),
                     config(bearer_token_env_var='YANDEX_MAIL_OAUTH_TOKEN'),
                     config(http_headers={'X-Account':'other','Authorization':_AUTH}),
                     config(http_headers={'Authorization':_AUTH,'authorization':_AUTH}),
                     config(http_headers={'Authorization':'Bearer '+_TOKEN}),
                     config(http_headers={'Authorization':_AUTH+'\n'}),
                     config(http_headers={'Authorization':'OAuth short'}),
                     config(http_headers={'Authorization':None}),
                     config(http_headers=None,env_http_headers={'Authorization':'YANDEX_MAIL_PROXY_SECRET'}),
                     config(http_headers=None,env_http_headers={'Authorization':'OTHER_TOKEN'}),
                     config(http_headers=None,env_http_headers={'Authorization':'YANDEX_MAIL_AUTHORIZATION '}),
                     config(http_headers=None,env_http_headers={'Authorization':[]}),
                     None, [], {}, dict(config(),transport=[]), b'{"transport":',
                     json.dumps(config()).replace('"enabled": true','"enabled": false,"enabled": true').encode()):
            self.response(item)
            self.reject()
        self.environment.get.assert_not_called()

    def test_missing_or_unusable_header_is_not_a_signal_to_switch_accounts(self):
        self.response(config(http_headers=None,env_http_headers={'Authorization':'YANDEX_MAIL_AUTHORIZATION'}))
        for value in (None, '', _TOKEN, 'Bearer '+_TOKEN, 'OAuth ***'):
            self.environment.get.return_value = value
            self.reject()

    def test_only_unconfigured_codex_falls_back_to_claude(self):
        self.which.return_value = None
        self.assertIs(connection.agent_connection(), self.claude.return_value)
        self.run.assert_not_called()
        self.which.return_value = 'test-cli'
        self.response(b'',1,b"WARNING: test\nError: No MCP server named 'yandex_mail' found.\n")
        self.assertIs(connection.agent_connection(), self.claude.return_value)
        self.assertEqual(self.claude.call_count,2)
        self.mail.assert_not_called()

    def test_cli_errors_do_not_leak_or_switch_accounts(self):
        self.response(b'',1,_AUTH.encode())
        self.reject()
        self.response(config(),1,b"Error: No MCP server named 'yandex_mail' found.")
        self.reject()
        for failure in (OSError(_TOKEN), subprocess.TimeoutExpired('test-cli',1,output=_TOKEN)):
            self.run.side_effect = failure
            self.reject()


class AmbiguousClaudeHeaderTests(unittest.TestCase):
    def test_second_header_with_another_scheme_blocks_automatic_credential_selection(self):
        raw = f'URL: {_URL}\nAuthorization: {_AUTH}\nAuthorization: Bearer {_TOKEN}\n'
        result = subprocess.CompletedProcess([], 0, stdout=raw.encode())
        with patch.object(connection, 'os', SimpleNamespace(environ={})), \
                patch.object(connection.Path, 'home', return_value=Path('test-home')), \
                patch.object(connection.shutil, 'which', side_effect=[None, 'test-cli']), \
                patch.object(connection.subprocess, 'run', return_value=result), \
                self.assertRaises(InputError):
            connection.agent_connection()
