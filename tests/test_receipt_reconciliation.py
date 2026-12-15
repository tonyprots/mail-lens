"""Контрольные покупки, авансы и брони. Данные и номера вымышлены."""
import unittest

from mail_lens import billing, engine, finance, insights, orders, retail, standalone


def letter(n, subject, text='', host='ofd.ru'):
    return dict(id=str(70000+n), date=f'2026-03-{n:02}', sender='billing@'+host,
                subject=subject, text=text, is_read=True)


def overview(*rows):
    return standalone.snapshot(insights.decorate(engine.report(rows, today='2026-06-02'), rows))


def paid(*rows):
    return sum(op['amount'] for op in overview(*rows)['operations'] if op['status']=='confirmed')


class Reconciliation(unittest.TestCase):
    def test_settlement_does_not_repeat_the_advance(self):
        pre = letter(1, 'Кассовый чек на предоплату', 'Итого 150 ₽', 'vkusvill.ru')
        for field in ('Зачёт предоплаты 150.00', 'Аванс 150,00', 'Зачёт аванса 150 ₽',
                      'Зачёт предоплаты (аванса) 150,00 руб. Наличными 0.00 Безналичными 0.00'):
            with self.subTest(field=field):
                final = letter(2, 'Кассовый чек. Полный расчёт', 'Итого 150 ₽. '+field, 'vkusvill.ru')
                self.assertEqual(paid(pre, final), 15000)
                self.assertEqual(overview(pre, final)['shopRecords'][0]['status'], 'settled')

    def test_split_and_conflicting_settlement(self):
        pre = letter(1, 'Кассовый чек на предоплату', 'Итого 1 200 ₽')
        final = letter(2, 'Кассовый чек. Полный расчёт',
                       'Итого 1 250 ₽. Наличными 0.00 Безналичными 50.00 Зачёт предоплаты 1 200.00')
        self.assertEqual(paid(pre, final), 125000)
        for text in ('Зачёт предоплаты 1 200', 'Наличными 0 Безналичными 50 Зачёт аванса 1250',
                     'Зачёт предоплаты 1 200.00. Наличными 0 Картой 100.00'):
            self.assertEqual(paid(pre, dict(final, text='Итого 1 250 ₽. '+text)), 120000)
        self.assertEqual(paid(letter(3, 'Кассовый чек', 'Итого 270 ₽. Зачёт предоплаты 0.00')), 27000)

    def test_reversal_is_not_another_purchase_or_an_invented_refund(self):
        for mark in ('Сторно', 'Сторнирование прихода', 'Коррекция прихода', 'Чек коррекции'):
            op, = overview(letter(1, 'Кассовый чек. '+mark, 'Итого 150 ₽'))['operations']
            self.assertEqual(op['status'], 'review')
        self.assertEqual(paid(letter(1, 'Кассовый чек. Возврат прихода', 'Итого 150 ₽')), -15000)

    def test_late_ticket_match_passes_to_refund(self):
        ticket = letter(1, 'Ваши билеты на спектакль «Медная комета»',
                        'Билеты на спектакль\nМедная комета\n04.05.2026 19:30', 'ticketscloud.com')
        charge = letter(2, 'Кассовый чек',
                        'ООО Тикетсклауд\nЗаказ № 33445566\n9381. Билет: Медная комета, балкон\n1 x 530.00\nИтого 530 ₽')
        refund = letter(3, 'Кассовый чек', 'Возврат прихода\nЗаказ № 33445566\nИтого 530 ₽')
        data = overview(ticket, charge, refund)
        negative, positive = data['operations']
        self.assertEqual(negative['refund_of'], positive['id'])
        self.assertEqual(negative['category'], 'Театр')
        self.assertEqual(negative['event'], data['events'][0]['id'])
        self.assertEqual(negative['event_date'], '2026-05-04')
        # Исправление старой сводки не требует повторного чтения писем.
        negative.update(category='Без категории',title='Кассовый чек',event='',event_date='')
        billing.reclassify(data)
        self.assertEqual((negative['category'],negative['event']),('Театр',positive['event']))

    def test_receipt_without_ticket_is_an_expense_only(self):
        body='ООО Тикетсклауд\n1) Билет: Медная комета, балкон\n1 x 530.00\nИтого 530 ₽'
        data=overview(letter(1,'Кассовый чек',body))
        op,=data['operations']
        self.assertEqual((op['title'],op['category']),('Ticketscloud · Билеты','Культура'))
        self.assertFalse(op['event'] or data['events'])

    def test_refund_references_must_agree(self):
        charge=letter(1,'Кассовый чек. Заказ № 2112543','Итого 450 ₽')
        refund=letter(2,'Чек возврата. Заказ № 2112543','Заказ № 9991155. Итого 450 ₽')
        self.assertFalse(overview(charge,refund)['operations'][0]['refund_of'])

    def test_shared_cashbox_does_not_merge_different_stores(self):
        first=letter(1,'Кассовый чек. Заказ № 2112543','Продавец: ВкусВилл\nИтого 450 ₽')
        second=letter(2,'Кассовый чек. Заказ № 2112543','Продавец: Лента\nИтого 450 ₽')
        refund=letter(3,'Чек возврата. Заказ № 2112543','Продавец: Лента\nИтого 450 ₽')
        data=overview(first,refund)
        self.assertFalse(data['operations'][0]['refund_of'])
        self.assertEqual(data['operations'][0]['title'],'Лента')
        data=overview(first,second,refund)
        negative,lenta,vkusvill=data['operations']
        self.assertEqual(negative['refund_of'],lenta['id'])
        self.assertEqual((lenta['title'],vkusvill['title']),('Лента','ВкусВилл'))

    def test_reservations_cannot_be_subscriptions(self):
        for host, subject in (('mailer.booking.com', 'Your subscription renewed'),
                              ('ostrovok.ru', 'Бронирование отеля подтверждено'),
                              ('travel.example', 'Hotel reservation confirmed')):
            with self.subTest(host=host):
                row = letter(1, subject, 'Payment received. Paid 200 USD. Manage your subscription', host)
                for data in (finance.analyze([row],today='2026-06-02'), overview(row)):
                    self.assertFalse(data['subscriptions'])
                    self.assertEqual(data['operations'][0]['category'], 'Проживание')
        row = letter(1, 'Подписка продлена. Оплачено 350 ₽', host='booking.com.example')
        self.assertTrue(finance.analyze([row],today='2026-06-02')['subscriptions'])

    def test_hint_uses_trusted_seller_and_known_types_only(self):
        for head, text, expected in (
                ('Чек от ООО «Умный Ритейл»', '', ('Самокат','Продукты')),
                ('Ваш чек за аренду велосипеда', '', ('Аренда велосипеда','Транспорт')),
                ('Электронный чек', '1) Услуги проживания 1 шт. 300 ₽', ('Проживание в отеле','Проживание')),
                ('Чек от 21.03.2026', 'Наименование товара: Наушники 1 шт. 300 ₽', ('Электроника','Техника')),
                ('Кассовый чек', 'Продавец: ООО «Новый магазин»\nИНН покупателя 7734443270', ('','')),
                ('Кассовый чек', 'Продавец: ВкусВилл\nПродавец: Лента', ('','')),
                ('Кассовый чек', 'Адрес: улица Примерная 1. Проезд Условный. Итого 150 ₽', ('','')),
                ('Чек от 21.03.2026 12:03 на 900 ₽', 'Подарок от ООО «ВкусВилл»', ('','')),
                ('Чек от ИП Тестовый', 'Адрес расчётов: проезд Условный', ('',''))):
            with self.subTest(head=head, text=text):
                self.assertEqual(billing.receipt_hint('ofd.ru', head, text), expected)

    def test_known_entities_only_from_seller_fields(self):
        examples=(
            ('Чек + (1) подарок. АО "Мэлон Фэшн Груп" 123 р','Мэлон Фэшн Груп','Одежда'),
            ('Чек и подарок. АО «Сэла МФГ», 150 ₽','SELA','Одежда'),
            ('Чек от ООО «Айдол МФГ» на сумму 150 ₽','IDOL','Одежда'),
            ('Чек от ООО «Кех Екоммерц» на 150 ₽','Авито','Платежи на Авито'),
            ('Чек на 100 ₽ от «АО "Мэлон Фэшн Груп"»','Мэлон Фэшн Груп','Одежда'),
            ('Чек от ООО «Табер Трейд» на сумму 150 ₽','Подружка','Косметика'),
            ('Чек от общества с ограниченной ответственностью «Алькор и Ко» на 125 ₽','ЛЭТУАЛЬ','Косметика'),
            ('Чек на 125 ₽ от «Общество с ограниченной ответственностью "Алькор и Ко"»','ЛЭТУАЛЬ','Косметика'),
            ('Чек от акционерного общества «ФПК» на 125 ₽','ФПК','Дорога'),
            ('Чек от ООО «Алькор и Ко» на сумму 150 ₽','ЛЭТУАЛЬ','Косметика'),
            ('Чек от АО ФПК на сумму 150 ₽','ФПК','Дорога'),
            ('Чек + (1) подарок. ОАО «РЖД» 123 р','РЖД','Дорога'),
            ('Ваш чек от АО «Центральная ППК» на 150 ₽','Центральная ППК','Дорога'),
            ('Чек от ООО «Авиакомпания Победа» на 150 ₽','Победа','Дорога'),
            ('Чек от ГУП «Московский метрополитен» на 80 ₽','Московский метрополитен','Транспорт'))
        for head,name,category in examples:
            with self.subTest(head=head):
                self.assertEqual(billing.receipt_hint('chek.pofd.ru',head),(name,category))
                op,=overview(letter(1,head))['operations']
                self.assertEqual(op['category'],category)
        for head in ('Чек на 100 ₽. Подарок от АО ФПК', 'Чек от АО ФПК и АО «Мэлон Фэшн Груп»',
                     'Чек за 12.12.2018 12:34 на 123 ₽', 'Чек от 21.03.2026 12:03 на сумму 150 ₽',
                     'Чек на 123 ₽. Покупатель АО «ФПК»','Чек на 100 ₽ от ИП Примеров'):
            with self.subTest(head=head):
                self.assertEqual(billing.receipt_hint('ofd.ru',head),('',''))
        self.assertEqual(billing.receipt_hint('ofd.ru.example','Чек от АО ФПК на сумму 150 ₽'),('',''))

    def test_platform_is_not_necessarily_an_order(self):
        data=overview(letter(1,'Чек и подарок. ООО «Кех Екоммерц», 150 ₽'))
        self.assertFalse(data.get('marketOrders'))
        self.assertFalse(retail.recover_receipts(data).get('shopRecords'))
        self.assertEqual(billing.receipt_hint('ofd.ru','Чек на 150 ₽. Подарок от ООО «Айдол МФГ»'),('',''))

    def test_service_order_and_promo_number_do_not_count_as_purchases(self):
        for purpose in ('Продвижение объявления','Размещение объявления','Комиссия за продажу',
                        'Пополнение кошелька','Услуга по организации доставки'):
            body=f'Назначение платежа: {purpose}\nВы оплатили заказ № 491812\nИтого 150 ₽'
            row=letter(1,'Чек на 150 ₽',body,'avito.ru')
            with self.subTest(purpose=purpose):
                result=overview(row)
                self.assertEqual(paid(row),15000)
                self.assertFalse(result.get('marketOrders'))
                self.assertFalse(result.get('shopRecords'))
        direct=letter(1,'Чек на 150 ₽','Вы оплатили заказ № 491812\nИтого 150 ₽','avito.ru')
        self.assertTrue(orders.order_fact(direct))
        receipt=letter(1,'Чек от vkusvill.ru','Итого 150 ₽\nРеклама. Заказ № 491812')
        self.assertIsNone(orders.order_fact(receipt))
        self.assertEqual(overview(receipt)['shopRecords'][0]['kind'],'receipt')
        self.assertTrue(orders.order_fact(dict(receipt,text='Заказ № 884411\n'+receipt['text'])))
        self.assertEqual(billing.receipt_hint('cloudpayments.ru','Чек от www.avito.ru',
                         'Назначение платежа: Продвижение объявления\nИтого 150 ₽'),
                         ('Авито · Продвижение объявления','Реклама'))

    def test_platform_purpose_requires_a_receipt_line(self):
        head='Чек + (1) подарок. ООО «Кех Екоммерц» на 150 ₽'
        for body,title,category in (
                ('1. Услуги по организации доставки 1 шт. 150 ₽','Авито · Доставка','Доставка'),
                ('Назначение платежа: Продвижение объявления','Авито · Продвижение объявления','Реклама'),
                ('Наименование услуги\nРазмещение объявления\n1 × 150.00','Авито · Размещение объявления','Услуги'),
                ('Наименование предмета расчёта: Комиссия за продажу 1 шт.','Авито · Комиссия за продажу','Услуги'),
                ('1. Оплата товара по заказу № 491812 1 шт.','Авито · Оплата товара','Покупки'),
                ('Назначение платежа: Пополнение кошелька Авито','Авито · Пополнение кошелька','Пополнения')):
            with self.subTest(category=category,title=title):
                result=overview(letter(1,head,body+'\nИтого 150 ₽','checks.pofd.ru'))
                op,=result['operations']
                self.assertEqual((op['title'],op['category'],op['amount']),(title,category,15000))
                self.assertFalse(result.get('marketOrders'))
                self.assertFalse(result.get('shopRecords'))
        for text in ('','Попробуйте продвижение объявления','Итого 150 ₽\n1. Доставка 20 ₽',
                     'Покупатель забрал заказ № 123456','1. Услуги 150 ₽',
                     '1. Доставка 20 ₽\n2. Оплата товара 130 ₽','1. Доставка 20 ₽\n2. Пылесос 130 ₽',
                     'Реклама. Назначение платежа: Продвижение объявления',
                     'Назначение платежа: Без доставки','Назначение платежа: Возврат за доставку'):
            with self.subTest(text=text):
                self.assertEqual(billing.receipt_hint('ofd.ru',head,text),('Авито','Платежи на Авито'))
        op,=overview(letter(1,'Оплачено размещение объявления 150 ₽','','avito.ru'))['operations']
        self.assertEqual((op['title'],op['category']),('Авито · Размещение объявления','Услуги'))

    def test_receipt_domain_is_a_hint_only_for_a_known_seller(self):
        host='cloudpayments.ru'
        head='Квитанция от intickets.ru'
        self.assertEqual(billing.receipt_hint(host,head),('Intickets · Билеты','Культура'))
        self.assertEqual(billing.receipt_hint(host,'Receipt from ticketland.ru')[1],'Культура')
        self.assertEqual(billing.receipt_hint(host,'Квитанция от rzd.ru')[1],'Дорога')
        for header,body in ((head+'.example',''),(head+' и подарок',''),(head,'Продавец: ВкусВилл'),
                            (head,'Организация: АО «ФПК»'),(head,'Продавец: ООО «Тестовый магазин»'),
                            ('Квитанция от info@intickets.ru',''),('Квитанция от plus.yandex.ru',''),
                            ('Реклама. '+head,'')):
            with self.subTest(header=header,body=body):
                self.assertEqual(billing.receipt_hint(host,header,body),('',''))
        self.assertEqual(billing.receipt_hint('unknown.example',head),('',''))
        data=overview(letter(1,head,'Кассовый чек\nИтого 150 ₽',host))
        op,=data['operations']
        self.assertEqual((op['category'],op['amount']),('Культура',15000))
        self.assertFalse(data['events'])
        self.assertFalse(data['subscriptions'])
        self.assertFalse(data.get('marketOrders'))
        op.update(category='Без категории',title='Кассовый чек')
        billing.reclassify(data)
        self.assertEqual((op['title'],op['category']),('Intickets · Билеты','Культура'))

    def test_explicit_date_is_not_a_promotion_or_an_order(self):
        self.assertEqual(paid(letter(1,'Чек от 21.03.2026 12:03 на сумму 150 ₽')),15000)
        for head in ('Подарок за чек от 700 ₽','Чек от 700 ₽', 'Чек-лист на 700 ₽'):
            self.assertEqual(paid(letter(1,head)),0)
        row=letter(1,'Чек за заказ № 2112543','Заказ № 2112543. Итого 150 ₽','vkusvill.ru')
        self.assertTrue(orders.order_fact(row))
        self.assertIsNone(orders.order_fact(dict(row,text='Заказ № 9991155. Итого 150 ₽')))

    def test_no_guessing_from_cashier_address_or_advertisements(self):
        for line in ('Адрес: улица Музейная, дом 1','Реклама. Скидка на авиабилеты',
                     'Рекомендуем новое кафе', 'Адрес: улица Примерная 1. Проезд Условный.'):
            op,=overview(letter(1,'Кассовый чек на 150 ₽','ФН: 33445000 ФД: 447\n'+line))['operations']
            self.assertEqual(op['category'],'Продавец не определён')

    def test_saved_overview_can_be_reclassified_without_mail(self):
        data = overview(letter(1, 'Кассовый чек', 'Итого 150 ₽'))
        op, = data['operations']
        src = op['sources'][0]
        data['sources'][src]['subject'] = 'Чек за аренду велосипеда'
        data['subscriptions'] = [dict(title='Booking.com', sources=[])]
        billing.reclassify(data)
        self.assertFalse(data['subscriptions'])
        self.assertEqual((op['title'],op['category']), ('Аренда велосипеда','Транспорт'))
        self.assertEqual((op['amount'],op['status']), (15000,'confirmed'))
        data['sources'][src]['subject']='Чек от АО ФПК на сумму 150 ₽'
        billing.reclassify(data)
        self.assertEqual((op['title'],op['category']), ('Аренда велосипеда','Транспорт'))

    def test_saved_overview_links_only_by_unambiguous_source(self):
        data=overview(letter(1,'Кассовый чек', 'Итого 150 ₽'))
        op,=data['operations']
        src,=op['sources']
        record=dict(kind='receipt',title='Самокат',category='Продукты',amount=op['amount'],date=op['date'])
        data['shopRecords']=[dict(record,sources=['other'])]
        billing.reclassify(data)
        self.assertEqual(op['category'],'Продавец не определён')
        data['shopRecords']=[dict(record,sources=[src]),dict(record,sources=[src],title='ВкусВилл')]
        billing.reclassify(data)
        self.assertEqual(op['category'],'Продавец не определён')
        data['shopRecords']=data['shopRecords'][:1]
        billing.reclassify(data)
        self.assertEqual((op['title'],op['category']),('Самокат','Продукты'))


class StoreReceipts(unittest.TestCase):
    def test_exact_retail_entities_have_one_receipt_and_a_detailed_expense(self):
        for seller,title,category in (
                ('АО «Мэлон Фэшн Груп»','Мэлон Фэшн Груп','Одежда'),
                ('ООО «Табер Трейд»','Подружка','Косметика'),
                ('ООО «Алькор и Ко»','ЛЭТУАЛЬ','Косметика'),
                ('ООО «Купишуз»','Lamoda','Одежда'),
                ('Peter Justesen','Peter Justesen','Покупки')):
            with self.subTest(seller=seller):
                data=overview(letter(1,'Чек на 150 ₽ от '+seller))
                op,=data['operations']
                record,=data['shopRecords']
                self.assertEqual((record['title'],record['kind'],record['category']), (title,'receipt','Покупки'))
                self.assertEqual((record['amount'],data['order_count']), (15000,0))
                self.assertEqual((op['title'],op['category']), (title,category))
                self.assertEqual(record['sources'],op['sources'])

    def test_competing_merchants_and_nonretail_entities_are_not_stores(self):
        for seller in ('АО «ФПК»','ООО «Тикетсклауд»','ГУП «Московский метрополитен»',
                       'ООО «Авиакомпания Победа»','АО «Мэлон Фэшн Груп» и ООО «Табер Трейд»',
                       'АО «Мэлон Фэшн Груп» и ООО «Умный ритейл»'):
            data=overview(letter(1,'Чек на 150 ₽ от '+seller))
            self.assertFalse(data['shopRecords'],seller)

    def test_only_a_numbered_order_counts(self):
        row=letter(1,'Чек от АО «Мэлон Фэшн Груп» за заказ № 2112543','Итого 150 ₽')
        data=overview(row)
        record,=data['shopRecords']
        self.assertEqual((record['kind'],record['amount'],data['order_count']),('order',15000,1))
        self.assertEqual(data['operations'][0]['category'],'Одежда')

    def test_duplicate_receipt_and_order_have_one_payment(self):
        a=letter(1,'Ваш чек № 123456','Продавец: ВкусВилл\nИтого 450 ₽')
        b=letter(2,a['subject'],a['text'])
        for more,kind in (('', 'receipt'), ('\nЗаказ № 2112543','order')):
            copy=dict(b,text=b['text']+more)
            for rows in ((a,copy),(copy,a)):
                data=overview(*rows)
                op,=data['operations']
                record,=data['shopRecords']
                self.assertEqual((record['kind'],record['amount'],record['date']), (kind,45000,a['date']))
                self.assertEqual(record['sources'],op['sources'])

    def test_receipt_number_can_repeat_across_sellers_and_settlement(self):
        a=letter(1,'Ваш чек № 123456','Продавец: ВкусВилл\nИтого 450 ₽')
        b=letter(2,a['subject'],'Продавец: Лента\nИтого 450 ₽')
        both=overview(a,b)
        self.assertCountEqual([o['title'] for o in both['operations']],['Лента','ВкусВилл'])
        self.assertEqual(sum(r['amount'] for r in both['shopRecords']),90000)
        closed=letter(2,a['subject'],a['text']+'\nЗачёт аванса 450.00')
        data=overview(a,closed)
        self.assertCountEqual([(r['status'],r['amount']) for r in data['shopRecords']],
                              [('settled',None),('receipt',45000)])

    def test_perfume_at_a_cosmetics_shop_is_not_a_drink(self):
        data=overview(letter(1,'Чек от ООО «Табер Трейд»','1. Парфюмерная вода 1 шт.\nИтого 450 ₽'))
        self.assertEqual(data['shopRecords'][0]['summary'],'Парфюмерия')

    def test_saved_recovery_is_idempotent_and_keeps_financial_details(self):
        data=overview(letter(1,'Кассовый чек на 150 ₽'))
        op,=data['operations']
        src,=op['sources']
        data['sources'][src]['subject']='Чек + (1) подарок. АО «Мэлон Фэшн Груп» 150 р'
        billing.reclassify(data)
        original=dict(op)
        self.assertIs(retail.recover_receipts(data),data)
        retail.recover_receipts(data)
        record,=standalone.snapshot(data)['shopRecords']
        self.assertEqual(record,dict(title='Мэлон Фэшн Груп',date=op['date'],kind='receipt',
            status='receipt',category='Покупки',summary='',amount=15000,currency='RUB',sources=[src]))
        self.assertEqual(op,original)
        self.assertEqual(op['category'],'Одежда')
        self.assertEqual(data['order_count'],0)

    def test_recovery_rejects_unproven_payments_and_duplicate_sources(self):
        data=overview(letter(1,'Кассовый чек на 150 ₽'))
        op,=data['operations']
        src,=op['sources']
        source=data['sources'][src]
        for subject in ('Кассовый чек на 150 ₽', 'Чек за покупку одежды', 'Чек от АО ФПК',
                        'Чек от ООО «Тикетсклауд»','Кассовый чек. Аванс. ООО «Табер Трейд»',
                        'Чек от ООО «Табер Трейд». Зачёт предоплаты', 'Чек на подписку от ООО «Табер Трейд»',
                        'Чек за билет от ООО «Табер Трейд»', 'Чек от ООО «Табер Трейд» и АО «Мэлон Фэшн Груп»'):
            source['subject']=subject
            retail.recover_receipts(data)
            self.assertFalse(data['shopRecords'],subject)
        source['subject']='Чек от ООО «Табер Трейд» на 150 ₽'
        for patch in (dict(status='review'),dict(event='other'),dict(category='Подписки'),dict(amount=0),
                      dict(title='ВкусВилл')):
            result=retail.recover_receipts(dict(data,operations=[dict(op,**patch)]))
            self.assertFalse(result['shopRecords'],patch)
        for group in ('subscriptions','events','ozonOrders'):
            result=retail.recover_receipts(dict(data,**{group:[dict(sources=[src])]}))
            self.assertFalse(result['shopRecords'],group)
        data['operations'].append(dict(op,id='second'))
        self.assertFalse(retail.recover_receipts(data)['shopRecords'])
