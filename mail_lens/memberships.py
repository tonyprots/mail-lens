"""Подписка на услугу и заказ товаров могут приходить с одного адреса."""
import re

from .intake import key

_CHAT = r'(?:chat[ -]?gpt|чат[ -]?(?:gpt|гпт|джипити))'
_CLAUDE = r'(?:claude|клод)'
_TIER_SEP = r'[ :–—-]{1,5}'
_CHAT_TIERS = {'Plus':r'plus|плюс','Pro':r'pro|про','Go':r'go','Business':r'business|team'}
_CHAT_TITLES = {'ChatGPT '+name for name in _CHAT_TIERS}
_MAX = r'(?:max|макс)'
_NOT_PROMO = r'(?<!upgrade to )(?<!switch to )(?<!try )(?<!попробуйте )(?<!перейдите на )'
_ULTRA = _NOT_PROMO + _CLAUDE + _TIER_SEP + r'(?:ultra|ультра)'
_ULTRA_PLAN = re.compile(r'\b' + _ULTRA + r'\b(?: (qty|quantity)\.? *:? *[1-9]\d*\b)?')
_MAX_LEVEL = r'(?:(?:5|20) *[xх×]|[xх×] *(?:5|20))'
_MAX_PLAN = re.compile(
    rf'\b(?:{_CLAUDE}{_TIER_SEP}{_MAX}(?: plan)?|max plan|{_MAX}(?=[ (:–—-]*{_MAX_LEVEL}))'
    rf'(?=$|[^\w]|{_MAX_LEVEL})(?:[ (:–—-]*({_MAX_LEVEL})(?!\w))?')
_AI_RECEIPT = re.compile(r'\b(?:payment (?:successful|received|confirmed)|you paid|оплачено|'
                         r'платеж (?:прошел|выполнен)|(?:электронный|кассовый) чек)\b')
_AI_API = re.compile(r'\b(?:(?:open[ -]?ai|anthropic|claude) (?:api|platform credits?)|api (?:open[ -]?ai|anthropic|claude)|'
                     r'api (?:usage|requests?|calls?|charges|consumption|credits?)|оплата (?:за )?(?:использовани[ея] )?api)\b'
                     r'(?! (?:is )?(?:not included|sold separately|не входит))')

# Само название тарифа не подтверждает оплату. Варианты встречаются в темах
# продавцов и в строках чеков от независимых операторов фискальных данных.
_NAMES = {
    'Ozon Premium': r'(?:ozon|озон)[ .-]*(?:premium|премиум)(?: плюс| plus)?',
    'WB Клуб': r'(?:wb|вб|wildberries|вайлдберриз)[ .-]*(?:клуб|club)|(?:клуб|club)[ .-]*(?:wb|вб|wildberries|вайлдберриз)',
    'Пакет от X5': r'пакет (?:от )?[xх]5|[xх]5[ .-]*пакет',
    'СберПрайм': r'(?:сбер|sber)[ .-]*(?:прайм|prime)(?: плюс| plus)?',
    'МТС Premium': r'(?:мтс|mts)[ .-]*(?:премиум|premium)',
    'Битрикс24': r'(?:битрикс|bitrix)[ .-]*24',
    'МТС Линк': r'(?:мтс|mts)[ .-]*(?:линк|link)',
    'Telemetr': r'telemetr(?:\.me)?|телеметр',
    'Яндекс Плюс': r'(?:яндекс|yandex)[ .-]*(?:плюс|plus)(?: мульти| multi)?|плюс мульти',
    'Яндекс 360': r'(?:яндекс|yandex)[ .-]*360',
    'Т-Банк Pro': r'(?:т[ -]?банк|тинькофф|tinkoff|t[ -]?bank)[ .-]*(?:pro|про)',
    'VK Музыка': r'(?:vk|вк)[ .-]*(?:музык[ауи]|music)',
    'VK Combo': r'(?:vk|вк)[ .-]*(?:комбо|combo)',
    'Газпром Бонус': r'газпром[ .-]*бонус|огонь подписка',
    'Магнит Плюс': r'магнит[ .-]*плюс',
    'Литрес': r'литрес|litres',
    'Иви': r'иви|ivi',
    'Кинопоиск': r'кинопоиск(?:а|е)?|kinopoisk',
    'Okko': r'okko|окко',
    'KION': r'kion|кион',
    'Звук': r'(?:сбер[ .-]*)?звук|(?:sber[ .-]*)?zvuk',
    'START': r'(?<!trial )start(?! (?:your|a|the|free|trial|date|now|using|of)\b)|старт',
    'Wink': r'wink|винк',
    'Амедиатека': r'амедиатек[ауи]|amediateka',
    'Telegram Premium': r'(?:telegram|телеграм)[ .-]*(?:premium|премиум)',
    'YouTube Premium': r'youtube[ .-]*premium',
    'Google One': r'google one',
    'Apple Music': r'apple music',
    'Apple One': r'apple one',
    'iCloud+': r'icloud(?:\+| plus)',
    'Microsoft 365': r'microsoft 365',
    'Spotify Premium': r'spotify premium',
    'Netflix': r'netflix',
    **{'ChatGPT '+name:rf'{_CHAT}{_TIER_SEP}(?:{rule})' for name,rule in _CHAT_TIERS.items()},
    'Claude Pro': _CLAUDE + _TIER_SEP + r'(?:pro|про)',
    'Claude Max': _CLAUDE + _TIER_SEP + _MAX,
    'Claude Ultra': _ULTRA,
    'Claude Team': _CLAUDE + _TIER_SEP + 'team',
    'X Premium': r'(?:twitter|x) (?:premium|blue)',
    'GitHub Copilot': r'github copilot',
    'Cursor Pro': r'cursor pro',
    'Perplexity Pro': r'perplexity pro',
}
_BRAND = re.compile(r'(?<!\w)(?:'+'|'.join(f'(?P<p{i}>{rule})' for i,rule in enumerate(_NAMES.values()))+r')(?!\w)')
_TITLES = tuple(_NAMES)
_STOP = re.compile(r'отписаться от рассылки|вы получили (?:это )?письмо|unsubscribe|управлять рассылкой')
_OFFER = re.compile(r'оформите|подключите|продлите|попробуйте|скидк|выгод[аы]|сэконом|к[еэ]шб[еэ]к|'
                    r'по подписке|с подпиской|благодаря подписке|для подписчиков|предложени[ея]|купите|промокод')
_ACTION = re.compile(r'подписк\w*|автопродлен\w*|продл(?:ен[аоы]?|или|ени[ея])\b|списан[ыо]|'
                     r'оплат[аи] |оплачен\w*|подключен[ао]?|активирован[ао]?|абонентская плата|'
                     r'следующий платеж|доступ до|membership|subscription|renew(?:ed|al)|next payment|'
                     r'\b(?:monthly|annually|annual|yearly|charged|paid|cancel+ed)\b')
_CHECK = re.compile(r'кассовый чек|наименование (?:товара|услуги)|предмет расчета|чек (?:за|на|прихода?)\b|receipt|invoice paid|amount paid')
_GOODS = re.compile(r'заказ\w* *(?:№|#|\d|готов|доставлен|выдан|собран)|пункт выдачи|доставк[аи] заказа|получили товар')
_PLAN = re.compile(r'подписк\w* (?:на )?(?:услугу )?[«"]?$|(?:продление|оплата|списание за|подключение) (?:тарифа )?[«"]?$')
_PRODUCTS = {'Литрес','Иви','Okko','KION','Wink','Амедиатека','Яндекс 360','Звук','START','Кинопоиск'}
_BUSINESS = {'Битрикс24','МТС Линк','Telemetr'}
_GENERIC = re.compile(r'\b(?:автопродлен\w*|абонентская плата|подписк\w*(?!\w)(?! на (?:рассылк|новост|уведомлен))|subscription|membership)\b')
_PAYMENT = re.compile(r'(?:оплат[аи]|продление|списано за|предмет расчета|наименование услуги|чек за|заказ\w* .{0,26} на) (?:услуги )?подписк')
_UNPAID = re.compile(r'\b(?:не (?:была |был )?(?:оплачен|активирован|продлен|подключен|списан)|'
                      r'не удалось|платеж отклонен|оплата не прошла|not renewed|'
                      r'(?:payment|charge|card|renewal)(?: (?:attempt|was|has|has been|is))? (?:failed|declined|unsuccessful|rejected|pending|overdue|past due)|'
                      r'(?:failed|unable) to (?:collect|process|charge|pay|renew)|(?:could not|couldn.t|unable to) charge|'
                      r'(?:not|never) (?:been )?(?:paid|charged)|unpaid invoice|invoice (?:is )?(?:unpaid|overdue|past due|void)|'
                      r'(?:списано|оплачено)[: ]+0(?:[.,]00)? *(?:₽|руб|р\.))')
_FUTURE = re.compile(r'\b(?:(?:будут|будет|должно быть) (?:автоматически )?(?:оплачен|списан|продлен|активирован)|'
                     r'скоро (?:продл|списан)|предстоит (?:продление|списание)|will (?:be )?(?:charged|renew|paid)|'
                     r'upcoming (?:invoice|charge|payment|renewal)|payment reminder|(?:will|.ll) charge you)')
_USAGE = re.compile(r'\b(?:prepaid credits?|(?:api|usage|extra) credits?|credit (?:purchase|top[- ]?up)|'
                    r'(?:top[- ]?up|auto[- ]?recharge|pay[- ]as[- ]you[- ]go)|additional usage|extra usage|'
                    r'one[- ](?:time|off) (?:purchase|payment|charge)|разов(?:ая (?:покупка|оплата)|ый платеж|ое списание)|'
                    r'покупка фильма|аренда фильма)\b')
_CREDITS = re.compile(r'\b(?:пополн(?:ени[еяю]|или|ен[ао]?) (?:вашего |ваш |рекламного |лицевого |единого )?'
                      r'(?:счета?|баланса?|бюджета?)|(?:счет|баланс|бюджет) (?:(?:автоматически|успешно) )?пополнен|'
                      r'(?:деньги|средства) зачислены на (?:ваш )?(?:счет|баланс)|'
                      r'пополнен на(?: сумму)?(?= \d)|'
                      r'(?:credits? (?:purchase|top[- ]?up|(?:have been |were )?added)|(?:openrouter|prepaid|purchased|buy|purchase of) credits|'
                      r'top[- ]?up|auto[- ]?recharge|add(?:ed)? credits))\b')
_CREDIT_LINE = re.compile(r'\bcredits\b\s*[:–—-]?\s*(?:(?:us *)?\$|usd\b)')
_FILM = re.compile(r'\b(?P<action>покупк[аиу]|купили|приобретени[ея]|куплен[ао]?|аренд[аыу]|арендовали|прокат|'
                   r'прав[оа] (?:на )?просмотр[а]?|доступ к) (?:цифровой копии )?(?:кино)?(?:фильм[ау]?|сериал[ау]?)\b|'
                   r'\b(?:фильм|сериал) (?P<status>куплен|приобретен|в аренду|арендован)\b')


def one_time(words):
    """Пополнение счёта или разовая аренда не подтверждают автопродление."""
    head=words[:2200]
    return bool(_USAGE.search(head) or _CREDITS.search(head) or _FILM.search(head) or _AI_API.search(head))


# У платёжного посредника продавец указан в теме и в строках счёта.
# Только фиксированные имена. Не переносим название произвольного аккаунта на карточку.
_ONLINE = (
    ('Suno', r'suno(?:\.com|\.ai)?'),
    ('Lovable', r'lovable(?:\.dev)?'),
    ('OpenRouter', r'open[ -]?router(?:\.ai)?'),
    ('TwitterAPI.io', r'twitterapi\.io'),
    ('X API', r'(?:x|twitter)(?:\.com)? (?:developer(?: platform)?|api)|twitter dev'),
    ('ElevenLabs', r'eleven[ -]?labs'),
    ('Cursor', r'cursor|anysphere'),
    ('GitHub', r'github'),
    ('Notion', r'notion'),
    ('Perplexity', r'perplexity'),
    ('Figma', r'figma'),
    ('Adobe', r'adobe'),
    ('Canva', r'canva'),
    ('Dropbox', r'dropbox'),
    ('Replit', r'replit'),
    ('Vercel', r'vercel'),
    ('Midjourney', r'midjourney'),
    ('Linear', r'linear'),
    ('Slack', r'slack'),
    ('Zoom', r'zoom'),
    ('X', r'twitter|x corp|x\.com'),
)
_ONLINE = [(title,re.compile(r'\b(?:'+rx+r')\b')) for title,rx in _ONLINE]
_DIRECT = {'openai.com':'OpenAI','chatgpt.com':'ChatGPT','anthropic.com':'Claude','claude.ai':'Claude',
           'suno.com':'Suno','suno.ai':'Suno','lovable.dev':'Lovable',
           'openrouter.ai':'OpenRouter','bitrix24.ru':'Битрикс24','bitrix24.com':'Битрикс24',
           'mts-link.ru':'МТС Линк','webinar.ru':'МТС Линк','telemetr.me':'Telemetr',
           'direct.yandex.ru':'Яндекс Директ','direct.yandex.com':'Яндекс Директ',
           'twitterapi.io':'TwitterAPI.io',
           'elevenlabs.io':'ElevenLabs','developer.x.com':'X API','developer.twitter.com':'X API',
           'x.com':'X','twitter.com':'X','cursor.com':'Cursor','cursor.sh':'Cursor',
           'notion.so':'Notion','notion.com':'Notion','github.com':'GitHub','perplexity.ai':'Perplexity',
           'figma.com':'Figma','adobe.com':'Adobe','canva.com':'Canva','dropbox.com':'Dropbox',
           'replit.com':'Replit','vercel.com':'Vercel','midjourney.com':'Midjourney','linear.app':'Linear',
           'slack.com':'Slack','zoom.us':'Zoom','zoom.com':'Zoom'}
_PERIODIC = re.compile(
    r'\b(?:продление тарифа|ежемесячн\w* (?:оплат[аы]|списание)|(?:тариф\w*|лицензи\w*|доступ\w*)'
    r'.{0,34}? (?:на |за )?(?:\d{1,2} )?(?:месяц(?:а|ев)?|год|квартал|недел[юи])|абонентская плата)\b|'
    r'\b(?:monthly|annual|yearly|quarterly|weekly) (?:plan|subscription|membership|billing|renewal)|'
    r'\b(?:plan|tier|creator|starter|business|enterprise|pro|basic)(?: +| *[-(] *)(?:monthly|annual|yearly)\b|'
    r'\b(?:x|twitter) api (?:basic|pro|enterprise)\b.{0,50}(?:/month|per month|monthly|/year|annual)\b|'
    r'\b(?:recurring (?:charge|payment)|auto[- ]?renewal)\b')
_EMAIL_PLAN = re.compile(r'\b(?:email|newsletter|mailing list|marketing) subscription|'
                         r'(?:manage|change|update) (?:your )?subscription (?:preferences|settings)')


def online_plan(words):
    head = _EMAIL_PLAN.sub('',clean(words)[:1200])
    return bool(not one_time(head) and (_PERIODIC.search(head) or _GENERIC.search(head)))


def receipt_plan(host,words):
    """Некоторые продавцы в строке счёта указывают только тариф, без слова subscription."""
    text=clean(words)[:2200]
    # Сервис повторяет название тарифа и в уведомлении об отмене.
    if not (_CHECK.search(text[:320]) or _GENERIC.search(text[:320]) or _AI_RECEIPT.search(text[:320])) or one_time(text) or no_charge(text):return ''
    if re.search(r'\bяндекс[ .-]*плюс\b',text) and re.search(r'\bопция ',text):
        if re.search(r'\bопция [«"]?больше близких\b',text):return 'Яндекс Плюс · Больше близких'
        if _PROCESSOR.search(host) and 'безналичными' in text:return 'Яндекс Плюс · Опция'
    merchant=online_service(host,text)
    if merchant in ('ChatGPT','OpenAI'):
        explicit=_named_service(text,_CHAT_TITLES)
        if explicit and not _OFFER.search(text[:160]):return explicit
        # В счёте самого OpenAI иногда есть только название тарифа.
        plans={name for name,rule in _CHAT_TIERS.items() if re.search(
            rf'{_NOT_PROMO}\b(?:{rule}) (?:plan|subscription)\b',text)}
        if len(plans)==1:return 'ChatGPT '+plans.pop()
    if merchant=='Claude':
        matches=_MAX_PLAN.findall(text)
        # При упоминании старого тарифа выбираем строку оплаченной позиции с количеством.
        ultra=_ULTRA_PLAN.search(text)
        if ultra and (ultra[1] or not matches):return 'Claude Ultra'
        if matches:
            # В счёте за смену тарифа есть зачёт старого и цена нового.
            levels={re.sub(r'\D','',level)+'x' for level in matches if level}
            return 'Claude Max'+(' '+levels.pop() if len(levels)==1 else '')
        if re.search(r'\bclaude (?:pro|pro plan)\b',text):return 'Claude Pro'
    if merchant=='ElevenLabs':
        tiers=set(re.findall(r'\b(starter|creator|pro|scale|business)\s*(?:\(\s*)?(?:per subscription|subscription|plan)\b',text))
        if len(tiers)==1:return 'ElevenLabs '+tiers.pop().title()
    return ''


_PROCESSOR = re.compile(r'(?:^|\.)(?:yoomoney\.ru|money\.yandex\.ru|yookassa\.ru|platformaofd\.ru|'
                        r'ofd\.kontur\.ru|konturcheck\.ru|checkkontur\.ru|ofd\.ru|1-ofd\.ru|'
                        r'(?:ofd\.yandex|ofd-ya)\.(?:ru|net)|check\.yandex\.ru|(?:pofd|ofd1|ofd-ya-kassa|ofd-initpro|'
                        r'ofd-yandex|yandexofd|ofdt|ofdru|taxcom-check|atol|kontur-f|check-online|evotor|ofdplus|ofd-tandem)\.ru|'
                        r'taxcom\.ru|cloudpayments\.ru|robokassa\.ru|stripe\.com)$')
_CINEMA = {'kinopoisk.ru':'Кинопоиск','kino.yandex.ru':'Кинопоиск','ivi.ru':'Иви','okko.tv':'Okko',
           'kion.ru':'KION','wink.ru':'Wink','start.ru':'START','amediateka.ru':'Амедиатека'}
_TOPUP_SERVICES = _BUSINESS | {'Яндекс Директ','OpenRouter'}
_DIGITAL_HOSTS = tuple('.'+host for host in _CINEMA) + tuple(
    '.'+host for host,service in _DIRECT.items() if service in _TOPUP_SERVICES)
_VK = re.compile(r'(?:^|\.)(?:vk\.com|vk\.ru|vkontakte\.ru)$')
_ADS = re.compile(r'\b(?:рекламн\w* (?:кабинет|аккаунт|бюджет|счет)\w*|(?:реклам[аыу]|ads) (?:vk|вконтакте)|vk (?:ads|реклам[ауы]))\b')
_VK_GOODS = (
    ('Голоса',r'(?:покупк[аи]|оплат[аы]|приобретени[ея]) (?:\d+ )?голос(?:ов|а)?|голоса (?:вконтакте|vk)|\d+ голос(?:ов|а)?'),
    ('Стикеры',r'(?:покупк[аи]|оплат[аы]|набор|пакет) стикер(?:ов|а)|стикерпак\w*'),
    ('Цифровой товар',r'цифров(?:ой товар|ого товара)|виртуальн(?:ый подарок|ого подарка)|игров(?:ая валюта|ой валюты)'),
)


def _named_service(words,names):
    found={_TITLES[m.lastindex-1] for m in _BRAND.finditer(words) if _TITLES[m.lastindex-1] in names}
    return found.pop() if len(found)==1 else ''


def expense_category(service,kind):
    """В расходах показываем назначение платежа. Зачисление средств — способ оплаты."""
    if kind not in ('Пополнения','Онлайн-сервисы'):return kind
    return 'Реклама' if service in ('Яндекс Директ','ВКонтакте · Реклама') else 'Онлайн-сервисы'


def digital_item(host,words):
    """Распознаём услугу в чеке, не выводя имён аккаунтов, фильмов и получателей."""
    head=words[:2200]
    processor=_PROCESSOR.search(host)
    if not (processor or _VK.search(host) or ('.'+host).endswith(_DIGITAL_HOSTS)):return '',''
    if processor and re.search(r'\bуслуги [«"]?(?:яндекс[ .-]*директа?|yandex[ .-]*direct)\b',head):
        if re.search(r'\bпредоплата\b',head) and re.search(r'\bчек\b',head[:280]):
            return 'Яндекс Директ','Пополнения'
    if processor and re.search(r'\bооо [«"]?кино[ -]?клуб\b',head[:350]) and re.search(r'\bбилет(?:ы)? на\b',head):
        return 'Киноклуб · Билеты','Кино'
    if (re.search(r'(?:^|\.)(?:kinopoisk\.ru|kino\.yandex\.ru)$',host) or
            processor and _named_service(head,_CINEMA.values())=='Кинопоиск'):
        # По такой строке чека нельзя определить, был это прокат, покупка или серия.
        if (re.search(r'\bпоказ контента\b',head) and re.search(r'\bкассовый чек\b',head)
                and not re.search(r'\b(?:подписк\w*|абонемент\w*|яндекс[ .-]*плюс)\b',head)):
            return 'Кинопоиск · Показ контента','Кино'
    credit=_CREDITS.search(head)
    if credit or _CREDIT_LINE.search(head):
        name=online_service(host,head)
        if name=='OpenRouter' or credit and name in _TOPUP_SERVICES:
            return name,'Пополнения'
    if film:=_FILM.search(head):
        cinema=next((v for domain,v in _CINEMA.items() if host==domain or host.endswith('.'+domain)),'')
        if not cinema and processor:cinema=_named_service(head,_CINEMA.values())
        if cinema:
            action=film['action'] or film['status']
            kind='сериала' if 'сериал' in film[0] else 'фильма'
            reason='Аренда' if 'аренд' in action or 'прокат' in action else 'Просмотр' if action.startswith(('прав','доступ')) else 'Покупка'
            return f'{cinema} · {reason} {kind}','Кино'
    if _VK.search(host) or processor and re.search(r'\b(?:вконтакте|vkontakte|vk(?:\.com|\.ru)?)\b',head):
        if _ADS.search(head) and (credit or re.search(r'\bпополнен (?:на|бюджет|счет|баланс)\b',head)):
            return 'ВКонтакте · Реклама','Пополнения'
        for label,rule in _VK_GOODS:
            if re.search(r'\b(?:'+rule+r')\b',head):
                return 'ВКонтакте · '+label,'Онлайн-сервисы'
    return '',''


def named_tier(vendor,title):
    """Цена не идентификатор. Используем лишь конкретные тарифы известного поставщика."""
    if title in _CHAT_TITLES or title=='Claude Ultra' or re.fullmatch(r'Claude Max (?:5x|20x)|ElevenLabs (?:Starter|Creator|Pro|Scale|Business)',title):
        return key('known-tier',vendor,title)
    return ''


def processor_vendor(service):
    # В квитанции название продукта подробнее, чем в возврате продавца.
    return {'OpenAI API':'OpenAI','ChatGPT':'OpenAI','Anthropic API':'Claude','X API':'X'}.get(service,service)


_AI_STORES = re.compile(r'(?:^|\.)(?:apple\.com|itunes\.com|google\.com|paypal\.com|paddle\.(?:net|com)|lemonsqueezy\.com)$')
_OPENAI_BRAND = re.compile(rf'\b(?:open[ -]?ai|{_CHAT})\b')
_CLAUDE_BRAND = re.compile(rf'\b(?:anthropic|{_CLAUDE})\b')
_CHAT_BRAND = re.compile(rf'\b{_CHAT}\b')


def online_service(host,words):
    """Один и тот же поставщик в письмах от сервиса и Stripe."""
    stripe=host=='stripe.com' or host.endswith('.stripe.com')
    direct=next((title for root,title in _DIRECT.items() if host==root or host.endswith('.'+root)), '')
    processor=_PROCESSOR.search(host)
    if processor:
        section=words[:2200]
        names={s for s,rule in (('Яндекс Директ',r'\b(?:яндекс|yandex)[ .-]*(?:директ[ае]?|direct)\b|direct\.yandex\.ru'),
                               ('OpenRouter',r'\bopen[ -]?router(?:\.ai)?\b')) if re.search(rule,section)}
        if service:=_named_service(section,_BUSINESS):names.add(service)
        if len(names)==1:return names.pop()
        if names:return ''
    if processor or _AI_STORES.search(host) or direct in ('OpenAI','ChatGPT','Claude'):
        scope=words[:2200]
        # Для посредника нужен один явный поставщик. По цене тариф не определяем.
        openai=direct in ('OpenAI','ChatGPT') or not direct and _OPENAI_BRAND.search(scope)
        claude=direct=='Claude' or not direct and _CLAUDE_BRAND.search(scope)
        if openai and not claude:
            if _AI_API.search(scope):return 'OpenAI API'
            return 'ChatGPT' if direct=='ChatGPT' or _CHAT_BRAND.search(scope) else 'OpenAI'
        if claude and not openai:
            return 'Anthropic API' if _AI_API.search(scope) else 'Claude'
        if claude and openai:return ''
    if not (stripe or direct):
        return ''
    if stripe or direct in ('X','X API'):
        scope=words[:1300]
        for title,rx in _ONLINE:
            if rx.search(scope) and (stripe or title==direct or direct=='X' and title=='X API'):
                return title
    return direct


_YANDEX_PLAN = re.compile(r'(?:^|\.)(?:mail|plus|360|id|passport)\.yandex\.(?:ru|com)$')
_RENEWED = re.compile(r'\b(?:подписка(?: [^.!?\n]{1,48})? (?<!не )(?:успешно )?продл[её]на|'
                      r'продл[её]на (?:ваша )?подписка|мы продлили (?:вашу )?подписку)\b',re.I)


def notice_text(host,body):
    """Цена и название следующего предложения не относятся к продлению."""
    if _YANDEX_PLAN.search(host) and _RENEWED.search(body[:350]):
        from .finance.receipts import before_promo
        return before_promo(body)
    return body


def yandex_renewal(host,subject,words):
    """Домен Почты подтверждает отправителя, но не конкретный тариф."""
    return bool(_YANDEX_PLAN.search(host) and _RENEWED.search(subject) and '?' not in subject
                and not re.search(r'\b(?:не продлена|будет продлена|рассылк\w*|новости|уведомления)\b',words[:200]))


def no_charge(words):
    head=words[:280]
    return bool(_UNPAID.search(head) or (_FUTURE.search(head) and not re.search(
        r'\b(?:оплата прошла|успешно списано|кассовый чек|чек прихода|подписка продлена|receipt|'
        r'amount paid|payment (?:received|successful|succeeded)|invoice paid|you were charged)\b',head)))


def clean(text):
    value = re.sub(r'https?://\S+|[\u200b\u00ad\ufeff]', '', text[:6500], flags=re.I)
    return _STOP.split(' '.join(value.casefold().replace('ё','е').split()),1)[0]


def product(text):
    """Вернуть только однозначную услугу с контекстом, без действий и прогноза."""
    words = clean(text)[:2200]
    if one_time(words):
        return ''
    matches = set()
    for match in _BRAND.finditer(words):
        title = _TITLES[match.lastindex-1]
        before = words[max(0,match.start()-68):match.start()]
        after = words[match.end():match.end()+64]
        context = before+' '+after
        if title in _BUSINESS and not (_GENERIC.search(context) or _PERIODIC.search(context)):
            continue
        if title=='Кинопоиск' and not _GENERIC.search(context):
            continue
        if title=='START' and not re.search(r'подписк|продлен|автопродлен|онлайн-кинотеатр',context):
            continue
        if _OFFER.search(before) or re.match(r'\s*(?:подарит|дает|выгод|поможет|со скидкой)',after):
            continue
        explicit = _PLAN.search(before) or re.match(r'^[»" :—-]*(?:продлен|подключен|отключен|отменен|активирован)',after)
        goods=_GOODS.search(words[:400])
        if goods and (not explicit or (goods.start()<match.start() and not _PAYMENT.search(words[:match.start()]))):
            continue
        if title in _PRODUCTS and not _GENERIC.search(context) and not explicit:
            continue
        if explicit or _ACTION.search(context) or (_CHECK.search(words[:280]) and not _OFFER.search(context)):
            matches.add(title)
    if matches=={'Яндекс Плюс','Кинопоиск'}:return 'Яндекс Плюс'
    return next(iter(matches)) if len(matches)==1 else ''


def subscription_notice(text):
    words = clean(text)
    if product(words):
        return True
    head = words[:220]
    return bool(_GENERIC.search(head) and not _OFFER.search(head) and (
        not _GOODS.search(head) or _PAYMENT.search(head)))


_PLAN_HEADER = re.compile(r'\byour (?:(?:new|updated) plan|plan (?:update|has changed|has been updated)|'
                          r'(?:[a-z0-9]+ ){1,4}plan is now)\b|\bвы сменили тариф\b')


def plan_header(host,subject):
    return bool(_PLAN_HEADER.search(clean(subject)) and any(
        host==domain or host.endswith('.'+domain) for domain in _DIRECT))


def candidate(subject):
    words = clean(subject)
    return bool(_BRAND.search(words) and not _OFFER.search(words) and
                (_ACTION.search(words) or _CHECK.search(words) or re.search(r'отменен|отключен',words)))


def activation(subject):
    """Отдельное подтверждение подключения. Оно ещё ничего не говорит о списании."""
    words=clean(subject)
    if not re.search(r'\b(?:активирован[аоы]?|подключен[аоы]?|активировали|подключили)\b',words):
        return ''
    if _OFFER.search(words) or re.search(r'\bне\b|будет|если|скоро|оплат|списан|продл|отмен|отключ|подар|код |рассыл|бесплат|пробн',words):
        return ''
    return product(words)
