"""Платёж за услугу, пополнение и разовый просмотр на искусственных письмах."""
import unittest

from mail_lens import billing, engine, insights
from mail_lens.finance.extract import extract


def mail(host,subject,text='',*,n=1,month=11):
    return dict(id=str(n),sender='billing@'+host,subject=subject,text=text,date=f'2026-{month:02}-09')


def report(*rows,sparse=False):
    data=engine.report([] if sparse else rows,today='2026-12-14')
    return billing.enhance(data,rows) if sparse else insights.decorate(data,rows)


class ServicePayments(unittest.TestCase):
    def test_cash_register_service_names(self):
        examples=[
            ('Услуги «Яндекс.Директ» 850 ₽. Предоплата 100%', 'Яндекс Директ','Реклама'),
            ('ООО Яндекс Плюс. Опция Больше близких 850 ₽', 'Яндекс Плюс · Больше близких','Подписки')]
        for line,title,category in examples:
            row=mail('check.yandex.ru','Чек прихода',line+'\nИтого 850 ₽\nБезналичными 850 ₽')
            op,=report(row)['operations']
            self.assertEqual((op['title'],op['category'],op['amount']),(title,category,85000))

    def test_cash_register_amount_without_currency(self):
        from mail_lens.finance.renewals import receipt_total
        text='ООО Киноклуб\nКассовый чек\nПриход\nБилет на сеанс\nИТОГ\n470.00\nНаличными\n0.00\nБезналичными\n470.00\nФН 4444000011118888\nФД 9900'
        row=mail('chek.pofd.ru','Электронный чек',text)
        op,=report(row)['operations']
        self.assertEqual((op['title'],op['category'],op['amount']),('Киноклуб · Билеты','Кино',47000))
        self.assertEqual(receipt_total(text.replace('Наличными','Наличные').replace('Безналичными','Безналичные')),47000)
        self.assertEqual(receipt_total(text.replace('Наличными\n0.00\n','')),47000)
        for bad in (text.replace('ФН','Код'),text.replace('0.00\nБезналичными','10.00\nБезналичными'),text+'\nUSD'):
            self.assertIsNone(receipt_total(bad))

    def test_medical_store_is_excluded_from_general_report(self):
        row=mail('notify.genotek.ru','Ваш заказ № 449821','Кассовый чек. Итого 5400 ₽')
        data=report(row)
        self.assertFalse(data['operations'] or data.get('marketOrders'))
        self.assertNotIn('genotek',str(data))

    def test_receipt_and_provider_match_tier_despite_price_changes(self):
        examples=[
            ('Claude Max 5x','Anthropic','Max Plan (5x)','anthropic.com'),
            ('Claude Max 20x','Anthropic','Claude Max Plan — 20×','anthropic.com'),
            ('ElevenLabs Starter','Eleven Labs, Inc.','Starter (per subscription)','elevenlabs.io'),
        ]
        rows=[]
        for i,(_,brand,tier,domain) in enumerate(examples):
            for month in (9,10,11):
                row=mail(domain if month==9 else 'stripe.com','Your receipt from '+brand,
                         'Summary '+'Description '*96+tier+f' Amount paid US$ {month+i}.00',
                         n=10*i+month,month=month)
                rows.append(row)
        for sparse in (True,False):
            with self.subTest(sparse=sparse):
                data=report(*rows,sparse=sparse)
                self.assertEqual(len(data['operations']),9)
                self.assertCountEqual([p['title'] for p in data['subscriptions']],[e[0] for e in examples])
                for plan in data['subscriptions']:
                    self.assertEqual(len(plan['renewals']),3)
                    self.assertEqual(plan['amount'],plan['renewals'][-1]['amount'])
                    self.assertEqual(len({t['amount'] for t in plan['renewals']}),3)

    def test_different_contracts_not_combined(self):
        rows=[mail('stripe.com','Receipt from Anthropic',
                   f'Max Plan 5x. Номер договора: A-{n}. Amount paid $100',n=n,month=9+n) for n in (1,2)]
        plans=report(*rows)['subscriptions']
        self.assertEqual(len(plans),2)
        self.assertNotIn('a-1',str(plans))

    def test_tier_cancellation_attached_to_the_correct_charge(self):
        charges=[mail('stripe.com','Receipt from Anthropic',
                      f'Max Plan {tier}x Amount paid ${tier}0. Next payment: 20 Dec 2026',n=tier)
                 for tier in (5,20)]
        stop=mail('anthropic.com','Your Claude Max 5x subscription has been cancelled',month=12)
        plans=report(*charges,stop)['subscriptions']
        self.assertCountEqual([(p['title'],p['status']) for p in plans],
                              [('Claude Max 5x','cancelled'),('Claude Max 20x','active')])
        generic=mail('anthropic.com','Your Claude Max subscription has been cancelled',month=12)
        only,=report(charges[0],generic)['subscriptions']
        self.assertEqual((only['title'],only['status']),('Claude Max 5x','cancelled'))

    def test_duplicated_invoice_keeps_one_detailed_renewal(self):
        paid=mail('stripe.com','Receipt from Eleven Labs, Inc.',
                  'Invoice number ABC-789. Starter (per subscription). Amount paid $5.')
        copy=mail('elevenlabs.io','Invoice #ABC-789 paid','Monthly plan. Amount paid $5.',n=2)
        for rows in [(paid,copy),(copy,paid)]:
            data=report(*rows)
            operation,=data['operations']
            self.assertEqual(len(operation['sources']),2)
            self.assertEqual(operation['title'],'ElevenLabs Starter')
            plan,=data['subscriptions']
            self.assertEqual(plan['title'],'ElevenLabs Starter')
            self.assertEqual(len(plan['renewals']),1)

    def test_billable_services_and_periodic_evidence(self):
        cases=[
            ('platformaofd.ru','Кассовый чек','Лицензия на Битрикс24 на 12 месяцев','Битрикс24','year'),
            ('yookassa.ru','Успешный платёж','МТС Линк, тариф на год','МТС Линк','year'),
            ('ofd.kontur.ru','Электронный чек','Телеметр. Оплата подписки на месяц','Telemetr','month'),
            ('yoomoney.ru','Платёж выполнен','Подписка на Telemetr.me на месяц','Telemetr','month'),
            ('bitrix24.ru','Подписка продлена','Тариф на месяц','Битрикс24','month'),
            ('mts-link.ru','Подписка продлена','Тариф на 1 год','МТС Линк','year'),
            ('telemetr.me','Подписка продлена','Тариф на месяц','Telemetr','month'),
        ]
        for host,subject,text,title,cycle in cases:
            for sparse in (True,False):
                with self.subTest(host=host,sparse=sparse):
                    data=report(mail(host,subject,text+'. Оплачено 890 ₽'),sparse=sparse)
                    payment,=data['operations']
                    plan,=data['subscriptions']
                    self.assertEqual((payment['title'],payment['category']),(title,'Подписки'))
                    self.assertEqual((plan['title'],plan['cycle'],plan['amount']),(title,cycle,89000))
        for name in ('МТС Линк','Битрикс24','Telemetr'):
            data=report(mail('yoomoney.ru','Платёж выполнен',f'Оплата услуг {name}. Итого 390 ₽'))
            self.assertFalse(data['subscriptions'])
            self.assertEqual(data['operations'][0]['category'],'Онлайн-сервисы')

    def test_positive_topups_only(self):
        cases=[
            ('openrouter.ai','Receipt from OpenRouter, Inc. #1',
             'Amount paid US$ 11.70 Date paid Nov 2 Payment Summary credits US$ 11.00 Amount paid US$ 11.70','OpenRouter',1170),
            ('openrouter.ai','Receipt from OpenRouter, Inc. #2',
             'Amount paid US $ 5.50 Summary credits US $ 5.00 Manage your subscription','OpenRouter',550),
            ('stripe.com','Your receipt from OpenRouter','Credit purchase. Total $12.30','OpenRouter',1230),
            ('openrouter.ai','Payment successful','Credits have been added to your balance. Manage your subscription. Amount paid $16','OpenRouter',1600),
            ('direct.yandex.ru','Ваш счёт пополнен на 1 200 ₽','Деньги зачислены на баланс','Яндекс Директ',120000),
            ('direct.yandex.ru','Средства зачислены на счёт','Перевод в размере 490 ₽','Яндекс Директ',49000),
            ('yoomoney.ru','Вы заплатили 1 200 ₽','Яндекс.Директ. Пополнение счета','Яндекс Директ',120000),
        ]
        for host,subject,text,title,amount in cases:
            for sparse in (True,False):
                with self.subTest(subject=subject,sparse=sparse):
                    data=report(mail(host,subject,text),sparse=sparse)
                    op,=data['operations']
                    purpose='Онлайн-сервисы' if title=='OpenRouter' else 'Реклама'
                    self.assertEqual((op['title'],op['amount'],op['category'],op['status']),(title,amount,purpose,'confirmed'))
                    self.assertEqual(extract(mail(host,subject,text)).category,purpose)
                    self.assertFalse(data['subscriptions'])
        for row in [
                mail('direct.yandex.ru','Пополните счёт','Остаток средств 50 ₽. Рекомендуемая сумма платежа 3000 ₽'),
                mail('direct.yandex.ru','Остаток средств 500 ₽'),
                mail('direct.yandex.ru','Ваш баланс пополнен бонусами на 199 ₽'),
                mail('direct.yandex.ru','Бонусные средства зачислены на баланс','Бонус 299 ₽'),
                mail('direct.yandex.ru','Не удалось пополнить счёт на 499 ₽'),
                mail('vk.com','Подготовлен счёт','Номер платежа 123456. Пополнение рекламного бюджета VK Ads 900 ₽'),
                mail('openrouter.ai','Your payment failed','Top-up $10.00. Credits will not be added.'),
                mail('openrouter.ai','Free credits added','Your bonus is $5.')]:
            with self.subTest(subject=row['subject']):
                self.assertFalse(extract(row).status)
                self.assertFalse(report(row)['operations'])

    def test_openrouter_copies_on_different_dates(self):
        first=mail('openrouter.ai','Receipt from OpenRouter, Inc. #1234-5678',
                   'Summary credits US$ 5.00 Amount paid US$ 5.50')
        copy=dict(first,id='2',date='2026-11-10')
        op,=report(first,copy)['operations']
        self.assertEqual(len(op['sources']),2)
        self.assertEqual((op['amount'],op['status']),(550,'confirmed'))

    def test_streaming_is_not_a_cinema_visit_or_a_renewal(self):
        for host,brand,action,label in [
                ('kinopoisk.ru','Кинопоиск','Вы купили фильм','Покупка фильма'),
                ('ivi.ru','Иви','Аренда фильма','Аренда фильма'),
                ('okko.tv','Okko','Фильм арендован','Аренда фильма'),
                ('yoomoney.ru','Кинопоиск','Покупка фильма','Покупка фильма'),
                ('platformaofd.ru','Wink','Право на просмотр фильма','Просмотр фильма'),
                ('ofd.kontur.ru','KION','Покупка сериала','Покупка сериала')]:
            with self.subTest(host=host):
                data=report(mail(host,'Кассовый чек',f'{brand}. {action} «Пример». Итого 99 ₽. Выгода с подпиской Яндекс Плюс'))
                operation,=data['operations']
                self.assertEqual((operation['title'],operation['category']),(brand+' · '+label,'Кино'))
                self.assertFalse(data['subscriptions'])
                self.assertFalse(data['events'])
        plus=report(mail('kinopoisk.ru','Подписка Яндекс Плюс продлена','Кинопоиск. Оплачено 450 ₽'))
        self.assertEqual(plus['subscriptions'][0]['title'],'Яндекс Плюс')

    def test_vk_only_names_explicit_goods(self):
        for host,body,expected in [
                ('vk.com','Оплата 70 голосов','Голоса'),
                ('yoomoney.ru','ВКонтакте. Набор стикеров с именем «Пример»','Стикеры'),
                ('yookassa.ru','Цифровой товар VK','Цифровой товар')]:
            op,=report(mail(host,'Платёж выполнен',body+'. Сумма 199 ₽'))['operations']
            self.assertEqual((op['title'],op['category']),('ВКонтакте · '+expected,'Онлайн-сервисы'))
        data=report(mail('vk.com','Платёж выполнен','Услуги на 290 ₽'))
        self.assertNotIn(' · ',data['operations'][0]['title'])
        self.assertFalse(data['subscriptions'])
        self.assertEqual(report(mail('vk.com','Подписка VK Музыка продлена','Оплачено 299 ₽'))['subscriptions'][0]['title'],'VK Музыка')

    def test_vk_ad_credit_uses_added_amount_and_preserves_known_duplicates(self):
        ad=mail('vk.com','В рекламном кабинете пополнение','Рекламный бюджет пополнен на 400 рублей. Баланс 500 рублей. Как отменить уведомления об операциях?')
        paid,=report(ad)['operations']
        self.assertEqual((paid['category'],paid['amount'],paid['status']),('Реклама',40000,'confirmed'))
        first=mail('vk.com','Бюджет пополнен','Баланс рекламного кабинета пополнен на 400 ₽. Текущий баланс 390 ₽')
        copy=dict(first,id='2')
        data=report(first,copy)
        paid,=[o for o in data['operations'] if o['status']=='confirmed']
        self.assertEqual((paid['title'],paid['amount'],paid['category']),('ВКонтакте · Реклама',40000,'Реклама'))
        self.assertFalse(data['subscriptions'])
        rows=[dict(first,id=str(i),text=first['text']+f' Номер платежа: {number}') for i,number in enumerate((1234,1234,1235))]
        ledger=report(*rows)['operations']
        self.assertCountEqual([o['status'] for o in ledger],['confirmed','confirmed'])
        self.assertCountEqual([len(o['sources']) for o in ledger],[1,2])
        self.assertNotIn('1234',str(ledger))
        low=mail('vk.com','Пополните баланс рекламного кабинета','Баланс 350 ₽')
        self.assertFalse(report(low)['operations'])
