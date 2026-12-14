"""Синтетические квитанции Яндекс Денег и ЮMoney."""
import unittest
from mail_lens import engine, insights, mailbox, standalone
from mail_lens.finance.receipts import wallet_payment


def row(purpose, body='Со счёта списано 1 540 руб. 05 коп.', host='money.yandex.ru'):
    return dict(id='282611',sender='notice@'+host,subject='Вы заплатили со счёта',
        text=f'Платёж. Назначение платежа: {purpose}. {body} Комиссия 12 руб. Баланс 9000 руб. Детали платежа в Яндекс Деньгах.',
        date='2018-05-01',is_read=True)


def report(r):
    return standalone.snapshot(insights.decorate(engine.report([r],today='2026-04-04'),[r],link=True))


class Wallet(unittest.TestCase):
    def test_details_hidden_and_purpose_recognized(self):
        for host in ('money.yandex.ru','notice.yoomoney.ru'):
            r=row('Мобильная связь. МТС. Лицевой счёт 12345678',host=host)
            self.assertEqual(mailbox.category(r),'money')
            op,=report(r)['operations']
            self.assertEqual((op['title'],op['amount'],op['category']),('МТС',154005,'Связь'))
            self.assertNotIn('12345678',str(report(r)))
            self.assertFalse(report(r)['subscriptions'])

    def test_balance_is_not_a_payment(self):
        for body in ('Списание не удалось','Сумма неизвестна','Баланс 9000 руб.','Не списано 123 руб.',
                     'Платёж отменён. Списано 125 руб.','Списано 998,00 ₽. Возврат'):
            self.assertFalse(report(row('МТС',body))['operations'])
        self.assertFalse(report(row('Перевод на карту МТС Банка'))['operations'])
        self.assertFalse(report(row('Перевод на счёт 12345678'))['operations'])
        self.assertIsNone(wallet_payment('yoomoney.ru.example','вы заплатили назначение платежа мтс списано 130 руб.'))

    def test_other_wallet_formats(self):
        for body,amount in [('Сумма 600 руб.',60000),('Списано 25,50 ₽',2550),('Сумма платежа 15 руб. 3 коп.',1503)]:
            op,=report(row('Оплата магазина',body))['operations']
            self.assertEqual((op['title'],op['amount']),('Платёж через ЮMoney',amount))
        op,=report(row('Пополнение счёта Яндекс Директ'))['operations']
        self.assertEqual((op['title'],op['category']),('Яндекс Директ','Реклама'))

    def test_incomplete_or_cancelled_wallet_receipt(self):
        for text in ('Перевод на карту. Списано 100 ₽','Назначение платежа: Списано 89 руб.',
                     'Назначение платежа: МТС. Сумма к оплате 130 руб.',
                     'Назначение платежа: МТС. Списано 130 руб. Детали платежа: Платёж отменён',
                     'Назначение платежа: МТС. Списано 130 руб. Списано 113 руб.',
                     'Назначение платежа: Перевод на карту. Оплата подписки Яндекс Плюс. Списано 130 руб.'):
            r=dict(row('',host='yoomoney.ru'),text=text)
            for result in (engine.report([r]),report(r)):
                self.assertFalse(result['operations'],text)
                self.assertFalse(result['subscriptions'],text)

    def test_only_known_purchases_affect_spending(self):
        for purpose,status,category in [('Интернет-магазин','confirmed','Покупки'),('ВКонтакте','confirmed','Онлайн-сервисы'),
                                       ('Лицевой счёт 123456','review','Нужно уточнить покупку')]:
            op,=report(row(purpose))['operations']
            self.assertEqual((op['status'],op['category']),(status,category))
        self.assertFalse(report(row('Пожертвование в фонд'))['operations'])
        transfer=dict(row(''),subject='Вы заплатили 1 200 ₽',text='Перевод на карту. Яндекс.Директ. Пополнение счета.')
        self.assertFalse(report(transfer)['operations'])
