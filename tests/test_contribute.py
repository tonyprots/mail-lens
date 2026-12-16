"""Все примеры строятся без обращений к почте, окружению и сети."""
import ast
import io
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from mail_lens import contribute as examples


class LocalProposals(unittest.TestCase):
    def test_taxi_cases_require_both_duration_and_distance(self):
        for layout in ('','+stack','+table','+reverse','+columns','+reverse+columns'):
            code='taxi-ru'+layout
            with self.subTest(layout=layout):
                self.assertEqual(examples.replay(code),{'payments':[],'taxi':[(23,9500)]})
                self.assertEqual(examples.check_cases([code]),code+' — совпало')
        self.assertIn('Длительность поездки | Расстояние\n23 мин | 9,5 км',
                      examples.render('taxi-ru+columns'))

    def test_batch_validates_every_code_before_replay(self):
        with patch.object(examples,'replay') as run:
            for cases in ([],None,'order-ru',['list'],['order-ru','PRIVATE_MARKER'],
                          ['receipt-ru','receipt-en+failed+refund'],['ride-ru',{}]):
                with self.subTest(cases=cases):
                    with self.assertRaises(ValueError) as err:
                        examples.check_cases(cases)
                    self.assertEqual(str(err.exception),examples._BAD)
            run.assert_not_called()

    def test_batch_returns_one_status_per_distinct_synthetic_case(self):
        cases=['order-ru+copy+generic','receipt-en+failed','order-ru+generic+copy']
        with (patch('mail_lens.mailbox.scan',side_effect=AssertionError),
              patch('socket.socket.connect',side_effect=AssertionError),
              patch('subprocess.Popen',side_effect=AssertionError),
              patch.object(examples,'replay',wraps=examples.replay) as run):
            self.assertEqual(examples.check_cases(cases),
                             'order-ru+generic+copy — совпало\nreceipt-en+failed — совпало')
            self.assertEqual(run.call_count,2)

    def test_batch_hides_parser_output_and_continues_after_failure(self):
        results=[RuntimeError('PRIVATE_MARKER'),{'events':['PRIVATE_MARKER']},{'issues':[2],'payments':[]}]
        with patch.object(examples,'replay',side_effect=results):
            result=examples.check_cases(['receipt-ru','hotel-en','newsletter-ru'])
        self.assertEqual(result.splitlines(),['receipt-ru — не удалось проверить',
                                             'hotel-en — расхождение','newsletter-ru — совпало'])

    def test_generic_senders_work_without_new_catalogue_entries(self):
        for name, form in examples._CASES.items():
            if 'generic' not in examples._options(form):
                continue
            for layout in ('', '+table', '+stack', '+reverse'):
                code = name + '+generic' + layout
                with self.subTest(code=code):
                    self.assertEqual(examples.replay(code), examples._expected(code))

    def test_examples_are_reproducible_and_contain_a_python_test(self):
        for code in examples._CASES:
            with self.subTest(code=code):
                content=examples.render(code)
                self.assertIn(code,examples.render())
                self.assertTrue(examples.verify(code,content))
                self.assertNotIn('@',content)
                self.assertNotIn('://',content)
                test=content.partition('```python\n')[2].partition('\n```')[0]
                self.assertTrue(ast.parse(test).body)
                self.assertEqual(examples.replay(code),examples._expected(code))

    def test_unknown_or_contradictory_data_never_echoed(self):
        for code in (None, {},b'order-ru','', 'A'*120,'user@host.example','../report.html',
                     'admission-en+separate','admission-en+paid+promo','admission-en+paid+paid',
                     'admission-en+table+stack','receipt-en+failed+refund','newsletter-ru+paid',
                     'receipt-ru+unknown','receipt-ru+','receipt-en\n','renewal-en+copy',
                     'taxi-ru+stack+columns','taxi-ru+columns+table','hotel-en+columns',
                     'order-ru\u200b','admission-en+(.+)+','admission-en+paid+copy\x00'):
            with self.subTest(code=code):
                with self.assertRaises(ValueError) as error:
                    examples.render(code)
                self.assertEqual(str(error.exception),examples._BAD)
                self.assertFalse(examples.verify(code,''))
                with self.assertRaises(ValueError):
                    examples.replay(code)

    def test_columns_replay_against_real_parsers_for_orders_rides_and_receipts(self):
        cases=['order-ru+generic+columns+copy','order-ru+columns+cancel','receipt-ru+columns+refund',
               'receipt-en+columns+reverse','receipt-en+columns+failed','ride-ru+generic+columns']
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(examples.replay(case),examples._expected(case))

    def test_verify_rejects_all_extra_data_including_ordinary_words(self):
        code='admission-en+paid+copy'
        canonical=examples.render(code)
        self.assertEqual(canonical,examples.render('admission-en+copy+paid'))
        for changed in [canonical+'\nЗаметка', canonical.replace('Tides','Other'),
                        canonical.replace('2500','5000'),canonical+'\u200b',
                        examples.render('receipt-en'),None,{}]:
            self.assertFalse(examples.verify(code,changed))
        self.assertFalse(examples.verify('list',examples.render()))

    def test_separate_check_linkage_and_repetition(self):
        for code in ('admission-en+paid+copy','admission-en+separate+paid+stack',
                     'admission-ru+paid+separate+reverse','admission-en+table+copy+paid'):
            with self.subTest(code=code):
                facts=examples.replay(code)
                self.assertEqual(len(facts['events']),1)
                self.assertEqual(len(facts['payments']),1)
                self.assertTrue(facts['linked'])
        self.assertEqual(examples.replay('admission-en+paid+cancel'),
                         {'events':[],'payments':[(2500,'EUR')]})
        self.assertEqual(examples.replay('admission-ru+promo'),{'events':[],'payments':[]})
        self.assertEqual(examples.replay('receipt-en+refund')['payments'],[(-2500,'EUR'),(2500,'EUR')])

    def test_booking_from_an_unknown_hotel_survives_header_selection(self):
        for layout in ('','+stack','+table','+reverse'):
            with self.subTest(layout=layout):
                result=examples.replay('hotel-en+generic'+layout)
                self.assertEqual(result,{'events':[('hotel','2030-05-18','')],'payments':[]})

    def test_unrecognized_layout_is_reported_without_parser_output(self):
        code='hotel-en+generic+stack'
        with patch.object(examples,'replay',return_value={'events':['PRIVATE_MARKER']}):
            result=examples.render(code)
        self.assertNotIn('PRIVATE_MARKER',result)
        self.assertIn('отличается',result)
        with patch.object(examples,'replay',side_effect=RuntimeError('PRIVATE_MARKER')):
            with self.assertRaises(ValueError) as err:
                examples.render(code)
            self.assertNotIn('PRIVATE_MARKER',str(err.exception))
            self.assertFalse(examples.verify(code,result))

    def test_cli_has_no_side_effects_and_never_opens_the_mailbox(self):
        from mail_lens import __main__ as cli
        with (patch.object(cli,'start',side_effect=AssertionError),
              patch('mail_lens.mailbox.scan',side_effect=AssertionError),
              patch('socket.socket.connect',side_effect=AssertionError),
              patch('subprocess.Popen',side_effect=AssertionError),
              patch('builtins.open',side_effect=AssertionError)):
            with patch('sys.argv',['mail-lens','--contribute']),redirect_stdout(io.StringIO()) as out:
                cli.main()
                self.assertIn('admission-en',out.getvalue())
            with patch('sys.argv',['mail-lens','--contribute','admission-en+paid+copy']),redirect_stdout(io.StringIO()) as out:
                cli.main()
                self.assertNotIn('PRIVATE_MARKER',out.getvalue())
                self.assertTrue(examples.verify('admission-en+paid+copy',out.getvalue().removesuffix('\n')))
            for args in [['PRIVATE_MARKER'],['--output','PRIVATE_MARKER'],['--agent'],['--claude'],
                         ['--audit-templates'],['--texts','2'],['--no-open']]:
                with (patch('sys.argv',['mail-lens','--contribute',*args]),redirect_stderr(io.StringIO()) as errors,
                      redirect_stdout(io.StringIO()) as out,self.assertRaises(SystemExit) as exc):
                    cli.main()
                self.assertEqual(exc.exception.code,2)
                self.assertNotIn('PRIVATE_MARKER',errors.getvalue())
                self.assertFalse(out.getvalue())
