"""Подписки и разовые операции в искусственных квитанциях за ИИ-сервисы."""
import unittest

from mail_lens import billing, engine, insights


def receipt(host,subject,text,number=1,month=11):
    return dict(sender='billing@'+host,subject=subject,text=text,id=str(number),date=f'2026-{month:02}-10')


def report(*rows,sparse=False):
    result=engine.report([] if sparse else rows,today='2026-12-14')
    return billing.enhance(result,rows) if sparse else insights.decorate(result,rows)


class AIPlans(unittest.TestCase):
    def test_paid_plans_via_different_processors(self):
        examples=[
            ('openai.com','Payment received','Chat GPT Plus. Amount paid $20.00','ChatGPT Plus'),
            ('openai.com','Payment received','ChatGPT Plus. Total $20.00','ChatGPT Plus'),
            ('openai.com','Your receipt from OpenAI','ChatGPT Plus. Upgrade to Pro plan. Total $20','ChatGPT Plus'),
            ('openai.com','Your receipt from OpenAI','ChatGPT Plus. API usage is not included. Total $20','ChatGPT Plus'),
            ('stripe.com','Your receipt from OpenAI','ChatGPT – Pro. Amount paid $200.00','ChatGPT Pro'),
            ('openai.com','Your receipt from OpenAI','Plus plan. Amount paid $20.00','ChatGPT Plus'),
            ('stripe.com','Receipt from Anthropic','Max 5x (per subscription). Total $100','Claude Max 5x'),
            ('stripe.com','Your receipt from Anthropic','Claude Ultra Qty 1. Amount paid $200','Claude Ultra'),
            ('anthropic.com','Payment received','Claude Ultra Qty: 1. Total $200','Claude Ultra'),
            ('stripe.com','Your receipt from Anthropic','Claude Max 20x Qty 1. Amount paid $200','Claude Max 20x'),
            ('claude.ai','Receipt','Claude Ultra Qty 1 (formerly Claude Max 20x). Total $200','Claude Ultra'),
            ('claude.ai','Receipt','Claude Max 20x. Upgrade to Claude Ultra. Total $200','Claude Max 20x'),
            ('anthropic.com','Payment successful','Max Plan (20×). Total $200','Claude Max 20x'),
            ('apple.com','Your receipt from Apple','Claude Max (x5) monthly subscription. Total $100','Claude Max 5x'),
            ('google.com','Google Play order receipt','Claude Max 20 x (Claude). Total $200','Claude Max 20x'),
            ('paypal.com','Your payment to Anthropic','You paid $100. Max Plan (5x)','Claude Max 5x'),
            ('platformaofd.ru','Кассовый чек','Подписка на Chat GPT Плюс на месяц. Итого 2000 ₽','ChatGPT Plus'),
            ('yoomoney.ru','Платёж выполнен','Подписка на Claude Max 5х. Сумма 14000 ₽','Claude Max 5x'),
            ('ofd.kontur.ru','Электронный чек','Подписка на Клод Макс ×20. Итого 23000 ₽','Claude Max 20x'),
        ]
        for host,subject,text,title in examples:
            for sparse in (True,False):
                with self.subTest(host=host,text=text,sparse=sparse):
                    data=report(receipt(host,subject,text),sparse=sparse)
                    op,=data['operations']
                    plan,=data['subscriptions']
                    self.assertEqual((op['title'],op['category'],op['status']),(title,'Подписки','confirmed'))
                    self.assertEqual((plan['title'],len(plan['renewals'])),(title,1))

    def test_usage_and_individual_payments_are_not_renewals(self):
        examples=[
            ('stripe.com','Receipt from OpenAI','API usage. Monthly billing. Amount paid $12','OpenAI API'),
            ('openai.com','Payment successful','API usage. Manage your subscription. Total $12','OpenAI API'),
            ('stripe.com','Receipt from Anthropic','Anthropic API. Claude Max 5x. Amount paid $12','Anthropic API'),
            ('claude.ai','Receipt','Claude Max 5x. API usage. Amount paid $12','Anthropic API'),
            ('stripe.com','Receipt from Anthropic','Claude Ultra. API requests. Amount paid $12','Anthropic API'),
            ('claude.ai','Receipt','Claude Ultra. One-time payment. Amount paid $12','Claude'),
            ('anthropic.com','Receipt','API usage. Upgrade to Claude Ultra. Amount paid $12','Anthropic API'),
            ('cloudpayments.ru','Кассовый чек','Оплата API OpenAI. Ежемесячное списание. Итого 2000 ₽','OpenAI API'),
            ('stripe.com','Receipt from OpenAI','ChatGPT Plus. One-time payment. Amount paid $10','ChatGPT'),
            ('stripe.com','Receipt from OpenAI','ChatGPT Plus. One-off charge. Amount paid $10','ChatGPT'),
            ('stripe.com','Receipt from OpenAI','OpenAI Platform Credits. Monthly billing. Amount paid $12','OpenAI API'),
            ('cloudpayments.ru','Кассовый чек','Разовая оплата подписки ChatGPT Plus. Итого 2000 ₽','ChatGPT'),
            ('platformaofd.ru','Электронный чек','Разовый платёж за Claude Max 5x. Итого 900 ₽','Claude'),
        ]
        for host,subject,text,title in examples:
            with self.subTest(host=host,text=text):
                data=report(receipt(host,subject,text))
                op,=data['operations']
                self.assertEqual((op['title'],op['category']),(title,'Онлайн-сервисы'))
                self.assertFalse(data['subscriptions'])

    def test_unrelated_or_unpaid_messages_do_not_create_paid_plans(self):
        for sender,subject,text in [
            ('stripe.com','Receipt from Another Service','Max Plan 5x. Amount paid $100'),
            ('stripe.com','Receipt from Anthropic','Amount paid $100'),
            ('openai.com','Payment declined','ChatGPT Plus monthly subscription $20'),
            ('claude.ai','Upcoming invoice','Max Plan (20x). Total $200'),
            ('claude.ai','Upcoming invoice','Claude Ultra Qty 1. Total $200'),
            ('stripe.com','Receipt from Anthropic','Upgrade to Claude Ultra. Total $200'),
            ('stripe.com','Receipt from Another Service','Ultra Qty 1. Total $200'),
            ('platformaofd.ru','Оплата отклонена','Клод Макс 20x. Итого 19000 ₽'),
        ]:
            with self.subTest(subject=subject):
                data=report(receipt(sender,subject,text))
                self.assertFalse([p for p in data['subscriptions'] if p.get('renewals') or p['status']=='active'])

    def test_one_history_despite_different_names_or_prices(self):
        data=report(receipt('stripe.com','Receipt from OpenAI','ChatGPT Plus. Amount paid $20',1,9),
                    receipt('apple.com','Receipt from Apple','Chat GPT Plus. Amount paid $23',2,10),
                    receipt('openai.com','Payment received','ChatGPT Plus. Amount paid $25',3,11))
        plan,=data['subscriptions']
        self.assertEqual((plan['title'],len(plan['renewals'])),('ChatGPT Plus',3))

    def test_equal_prices_do_not_rename_earlier_operations(self):
        data=report(receipt('stripe.com','Receipt from Anthropic','Claude Max 5x Qty 1. Amount paid $73',1,5),
                    receipt('stripe.com','Receipt from Anthropic','Claude Ultra Qty 1. Amount paid $73',2,6))
        self.assertCountEqual([(op['date'],op['title']) for op in data['operations']],
                              [('2026-05-10','Claude Max 5x'),('2026-06-10','Claude Ultra')])
