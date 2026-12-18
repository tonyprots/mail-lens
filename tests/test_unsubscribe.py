import unittest

from mail_lens.intake import key
from mail_lens.unsubscribe import checked,extract,enrich,reviewed,classify_pairs


class LinkTest(unittest.TestCase):
    def test_rejected_items_do_not_supply_links_or_lead_to_another_read(self):
        class Api:
            fields=set()
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):
                called.append(args['message'])
                if len(called)==1:
                    return {'items':[{'html':'https://site.example/unsubscribe'},{}]}
                return {'text':'Новости'}
        ids=['12001','12002','12003']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        rows[0]['_body_rejected']=True
        called=[]
        summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                     lists=[dict(id=ref,sources=[ref]) for ref in refs],coverage={})
        enrich(Api(),rows,summary,None)
        self.assertEqual(called,ids[1:])
        self.assertFalse(summary.get('optOut'))
        self.assertEqual(summary['coverage']['schema_skipped'],1)
        self.assertFalse(summary['coverage'].get('reading_stopped'))

    def test_isolated_unreadable_issue_does_not_prevent_later_checks(self):
        from mail_lens.yandex import _MessageFormat
        class Api:
            fields=set()
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):
                called.append(args['message'])
                if len(called)<=bad:raise _MessageFormat('body_parse')
                return {'text':'Новости'}
        ids=['12001','12002','12003','12004']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        for bad,expected in [(1,4),(3,3)]:
            called=[]
            summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                         lists=[dict(id=ref,sources=[ref]) for ref in refs],coverage={})
            enrich(Api(),rows,summary,None)
            usage=summary['coverage']
            self.assertEqual(len(called),expected)
            self.assertEqual(usage['schema_skipped'],bad)
            self.assertTrue(usage['schema_at_body_parse'] and usage['partial'])
            self.assertEqual(bool(usage.get('reading_stopped')),bad==3)

    def test_fatal_error_stops_requests_without_counting_pending_lists_or_recounting_texts(self):
        from mail_lens.yandex import RateLimitError
        class Api:
            fields=set()
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):
                called.append(args['message'])
                raise RateLimitError()
        ids=['12001','12002','12003','12004']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        called=[]
        known={(ids[-1],'site.example'):('https://site.example/unsubscribe','')}
        summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                     lists=[dict(id=ref,sources=[ref]) for ref in refs],coverage={'body_processed':9,'body_requests':7})
        enrich(Api(),rows,summary,None,known=known)
        self.assertEqual(called,[ids[0]])
        self.assertIn(refs[-1],summary['optOut'])
        usage=summary['coverage']
        self.assertTrue(usage['rate_limited'] and usage['reading_stopped'] and usage['partial'])
        self.assertEqual((usage['newsletters_processed'],usage['newsletters_planned']),(1,4))
        self.assertEqual((usage['body_processed'],usage['body_requests']),(9,8))

    def test_link_outage_keeps_the_finished_report_and_uses_remaining_known_links(self):
        from unittest.mock import Mock
        from mail_lens.completion import pause_reason
        from mail_lens.yandex import TemporaryError
        ids=['12001','12002','12003','12004']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        api=Mock()
        api._schema.return_value.fields=set()
        api._call.side_effect=TemporaryError('PRIVATE_MARKER')
        url='https://site.example/unsubscribe'
        known={(ids[-1],'site.example'):(url,'')}
        summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                     lists=[dict(id=ref,sources=[ref]) for ref in refs],
                     coverage=dict(body_processed=9,body_planned=9,bodies=9))
        enrich(api,rows,summary,None,known=known)
        usage=summary['coverage']
        self.assertIsNone(pause_reason(usage))
        api._call.assert_called_once()
        self.assertEqual(summary['optOut'],{refs[-1]:url})
        self.assertEqual((usage['newsletters_processed'],usage['newsletters_checked']),(4,1))
        self.assertEqual(usage['newsletter_connection_skipped'],3)
        self.assertEqual(usage.get('read_errors',0),0)
        self.assertNotIn('PRIVATE_MARKER',str(usage))

    def test_external_redirects_and_private_mail_domains_are_rejected(self):
        for x in ('http://site.example/stop','https://not-site.example/stop',
                  'https://site.example.evil.test/stop','https://site.example@evil.test/stop',
                  'https://site.example:88/stop','https://site.example/stop?url=https%3A%2F%2Fother.test',
                  'https://site.example/stop%0d%0a','javascript:alert(1)'):
            self.assertFalse(checked(x,'site.example'))
        self.assertFalse(checked('https://mail.ru/unsub','mail.ru'))

    def test_only_named_action(self):
        url='https://news.site.example/out?id=abc'
        html=f'<a href="https://site.example/subscribe">Подписаться</a><a href="{url}"><b>Отписаться</b></a>'
        raw={'items':[{'message_id':'12345','html':html}]}
        self.assertEqual(extract(raw,'12345','site.example'),url)
        self.assertFalse(extract(html,'12345','other.example'))
        self.assertFalse(extract('<a href="https://site.example/out">Подробнее</a>','12345','site.example'))
        for label in ('Не отписаться','Не хотите отписаться?', 'Do not unsubscribe'):
            self.assertFalse(extract(f'<a href="{url}">{label}</a>','12345','site.example'))
        self.assertFalse(extract(f'<a hidden href="{url}">Отписаться</a>','12345','site.example'))
        self.assertTrue(extract(f'Отписаться от рассылки: {url}','12345','site.example'))

    def test_explicit_multilingual_actions(self):
        url='https://news.site.example/out?id=abc'
        for label in ('Отписаться от получения рассылки', 'Отписаться от рассылок',
                      'Отказаться от получения рекламных писем', 'Отпи<b>са</b>ться',
                      'Отписаться&nbsp;от&shy; этой рассылки →', 'Unsubscribe from this list',
                      'Manage your preferences or unsubscribe', 'Unsubscribe from all emails',
                      'Opt out of marketing emails', 'Unsubscribe from this mailing list'):
            with self.subTest(label=label):
                self.assertEqual(extract(f'<a href="{url}">{label}</a>','12345','site.example'),url)
        self.assertEqual(extract(f'Отписаться от рассылки можно <a href="{url}">здесь</a>','12345','site.example'),url)
        self.assertFalse(extract(f'<a href="{url}">здесь</a>','12345','site.example'))
        self.assertEqual(extract(f'[Unsubscribe from this list]({url})','12345','site.example'),url)
        self.assertEqual(extract(f'Отписаться: <{url}>','12345','site.example'),url)
        self.assertEqual(extract(f'<a href="{url}&amp;t=7"><img alt="Отписаться"></a>','12345','site.example'),url+'&t=7')

    def test_unsubscribe_header_requires_an_explicit_trusted_url(self):
        url='https://news.site.example/unsubscribe?id=example'
        value=f'<mailto:stop@site.example>, <{url}>'
        for row in ({'List-Unsubscribe':value},{'headers':{'list-unsubscribe':[value]}},
                    {'message_headers':[{'name':'List-Unsubscribe','value':value}]}):
            self.assertEqual(extract({'items':[dict(row,message_id='12345')]},'12345','site.example'),url)
        for bad in ('mailto:stop@site.example','https://site.example/profile',
                    'https://other.example/unsubscribe','http://site.example/unsubscribe',
                    'https://site.example/unsubscribe?next=https%3A%2F%2Fother.example'):
            self.assertFalse(extract({'List-Unsubscribe':f'<{bad}>'},'12345','site.example'))
        self.assertFalse(extract({'text':f'List-Unsubscribe: <{url}>'},'12345','site.example'))

    def test_older_cached_link_avoids_reread_and_ignores_reply(self):
        ids=['12001','12002','12003']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        rows[0]['subject']='Re: Новости'
        summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                     lists=[dict(id='newsletter',sources=refs)],coverage={})
        url='https://site.example/unsubscribe'
        known={(ids[0],'site.example'):(url+'-reply',''),(ids[2],'site.example'):(url,'')}
        enrich(None,rows,summary,1,known=known)
        self.assertEqual(summary['optOut'],{'newsletter':url})
        self.assertNotIn('body_requests',summary['coverage'])

    def test_hidden_and_unrelated_anchors(self):
        a='<a href="https://site.example/out">Отписаться</a>'
        for html in (f'<span hidden>{a}</span>',f'<div aria-hidden="true">{a}</div>',
                     f'<div style="display: none;">{a}</div>',f'<template>{a}</template>',
                     '<a href="https://site.example/out" href="https://other.example">Отписаться</a>',
                     '<a href="https://site.example/out"><span hidden>Отписаться</span>Открыть</a>',
                     'Do not [unsubscribe](https://site.example/out)',
                     '<a href="https://site.example/settings">Manage preferences</a>',
                     f'Не {a}',
                     '<div hidden>[Отписаться](https://site.example/out)</div>',
                     '<a href="https://site.example/out">Отказаться от заказа</a>'):
            with self.subTest(html=html):
                self.assertFalse(extract(html,'12345','site.example'))

    def test_cached_links_before_and_after_the_last_request_do_not_cost_budget(self):
        calls=[]
        class Api:
            fields=set()
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):
                calls.append(args['message'])
                return '[Unsubscribe](https://site.example/unsubscribe)'
        ids=['10001','10002','10003','10004']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=True,subject='Новости',sender='news@site.example') for v in ids]
        for budget in (0,1):
            known={(mid,'site.example'):('https://site.example/unsubscribe','') for mid in ids[::2]}
            summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                         lists=[dict(id=ref,sources=[ref]) for ref in refs],coverage={})
            progress=[]
            enrich(Api(),rows,summary,budget,progress.append,known=known)
            self.assertEqual(calls,ids[1:1+budget])
            self.assertEqual(summary['coverage'].get('body_requests',0),budget)
            self.assertCountEqual(summary['optOut'],refs[::2]+refs[1:1+budget])
            self.assertEqual(summary['coverage']['newsletters_processed'],4)
            if budget:
                self.assertEqual(progress[0]['newsletters_planned'],4)
                self.assertEqual(progress[0]['newsletters_processed'],1)

    def test_review_only_for_explicit_paths_and_named_actions(self):
        for host,path in (('user.list-manage.com','unsubscribe'),('a.sendsay.ru','unsub'),
                          ('kmail-lists.com','subscriptions/opt-out'),('kit-mail3.com','%75nsubscribe')):
            url=f'https://{host}/{path}?id=abc'
            self.assertEqual(classify_pairs([(url,'Отписаться от писем')],'site.example'),('',url))
            self.assertEqual(classify_pairs([(url,'здесь')],'site.example'),('',''))
            self.assertEqual(classify_pairs([(url,'Не отписаться')],'site.example'),('',''))
            self.assertFalse(extract(f'<a href="{url}">Отписаться</a>','12345','site.example'))
        for root in ('ozon.ru','turkishairlines.com'):
            url=f'https://news.{root}/unsubscription/'
            self.assertTrue(reviewed(url,'info.'+root))
            self.assertFalse(reviewed(url,'other.example'))
            self.assertFalse(reviewed(url,'not'+root))
        own='https://site.example/out'
        self.assertEqual(classify_pairs([(url,'unsubscribe'),(own,'Отписаться')],'info.turkishairlines.com'),('',url))
        self.assertEqual(classify_pairs([('https://sendsay.ru/unsub','unsubscribe'),(own,'Отписаться')],'site.example'),(own,''))

    def test_no_opaque_or_disguised_destinations(self):
        for url in ('https://sendsay.ru/u/opaque','https://sendsay.ru/click?action=unsubscribe',
                    'https://sendsay.ru/click#unsubscribe','https://sendsay.ru/unsubscribe/../click',
                    'https://sendsay.ru/unsubscribe/%252e%252e/click',
                    'https://sendsay.ru/unsubscribe?redirect=x','https://sendsay.ru/unsubscribe?u=https%253A%252F%252Fevil.test',
                    'https://sendsay.ru@evil.test/unsub','https://sendsay.ru:443/unsub',
                    'https://sendsay.ru.invalid/unsub','https://notsendsay.ru/unsub',
                    'https://xn--1.sendsay.ru/unsub','https://sendsay.ru/unsubscribed',
                    'http://sendsay.ru/unsub','https://192.0.2.1/unsub'):
            with self.subTest(url=url):
                self.assertFalse(reviewed(url,'site.example'))
        self.assertFalse(reviewed('https://sendsay.ru/unsubscribe','mail.ru'))

    def test_explicit_list_unsubscribe_header(self):
        url='https://site.example/unsubscribe'
        raw={'items':[{'message_id':'12345','List-Unsubscribe':f'<mailto:unsubscribe@site.example>, <{url}>'}]}
        self.assertEqual(extract(raw,'12345','site.example'),url)

    def test_external_links_are_never_sent_as_direct(self):
        url='https://service.sendsay.ru/unsub/abc'
        class Api:
            fields={'mark','peek'}
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):return f'[Unsubscribe]({url})'
        rows=[dict(id=str(10001+i),is_read=True,subject=subject,sender='news@site.example',text='')
              for i,subject in enumerate(('Код для входа','Новости'))]
        links={key('mail',v['id']):v['id'] for v in rows}
        summary=dict(mode='general',mailLinks=links,sources={ref:dict(domain='site.example') for ref in links},
                     lists=[dict(id='newsletter',sources=list(links))],coverage={})
        enrich(Api(),rows,summary,2)
        self.assertEqual(summary['optOutReview'],{'newsletter':url})
        self.assertNotIn('optOut',summary)

    def test_read_budget_and_no_mail_changes(self):
        calls=[]
        class Api:
            fields={'mark','peek'}
            def _schema(self,tool):return self
            def arguments(self,**params):return params
            def _call(self,tool,args):
                calls.append((tool,args))
                return '[Unsubscribe](https://site.example/unsubscribe)'
        ids=['10001','10002','10003','10004']
        refs=[key('mail',mid) for mid in ids]
        rows=[dict(id=v,is_read=i>0,medical=i==1,subject='Новости',sender='news@site.example',text='') for i,v in enumerate(ids)]
        summary=dict(mode='general',mailLinks=dict(zip(refs,ids)),sources={ref:dict(domain='site.example') for ref in refs},
                     lists=[dict(id=ref,sources=[ref]) for ref in refs],coverage={})
        enrich(Api(),rows,summary,0)
        self.assertFalse(calls)
        enrich(Api(),rows,summary,1)
        self.assertEqual(calls,[('mail.read_message',dict(message='10003',mark=False,peek=True))])
        self.assertEqual(list(summary['optOut']),[refs[2]])
