"""Потоковая статистика одного ящика без сохранения писем, тем и адресов."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from hashlib import blake2b
from heapq import nsmallest
import re

from . import health, newsletters
from .culture import CULTURE_BRANDS
from .life.providers import BRANDS as TRAVEL_BRANDS


# У каждого сервиса первый домен — ключ объединения. Порядок обхода домена
# от длинного к короткому отделяет, например, билеты Афиши от Путешествий.
_BRANDS = {
    'Поездки': {
        'Яндекс Путешествия': 'travel.yandex.ru travel.yandex.com travel.yandex.kz travel.yandex.by',
        'Яндекс Go': 'taxi.yandex.ru go.yandex.ru taxi.yandex.com yandexgo.com yango.com',
        'Яндекс Драйв': 'drive.yandex.ru',
        'РЖД': 'rzd.ru rzd-bonus.ru rzdbonus.ru',
        'Аэрофлот': 'aeroflot.ru aeroflot.com',
        'S7 Airlines': 's7.ru s7airlines.ru',
        'Победа': 'pobeda.aero',
        'Уральские авиалинии': 'uralairlines.ru uralairlines.com',
        'Utair': 'utair.ru',
        'Smartavia': 'flysmartavia.com',
        'Emirates': 'emirates.com',
        'Turkish Airlines': 'turkishairlines.com',
        'Air Serbia': 'airserbia.com',
        'Air Astana': 'airastana.com',
        'Aviasales': 'aviasales.ru aviasales.com jetradar.com',
        'Туту': 'tutu.ru',
        'Купибилет': 'kupibilet.ru',
        'OneTwoTrip': 'onetwotrip.com onetwotrip.ru',
        'Ozon Travel': 'ozon.travel travel.ozon.ru',
        'Т-Путешествия': 'travel.tbank.ru travel.tinkoff.ru',
        'Островок': 'ostrovok.ru',
        'Суточно.ру': 'sutochno.ru',
        'Bronevik': 'bronevik.com',
        'TravelLine': 'travelline.ru travelline.pro',
        'Level.Travel': 'level.travel',
        'Booking.com': 'booking.com',
        'Trip.com': 'trip.com ctrip.com',
        'Airbnb': 'airbnb.com airbnb.ru',
        'Agoda': 'agoda.com',
        'Hotels.com': 'hotels.com',
        'Expedia': 'expedia.com',
        'Skyscanner': 'skyscanner.ru skyscanner.net skyscanner.com',
        'BlaBlaCar': 'blablacar.ru blablacar.com',
        'Ситидрайв': 'citydrive.ru youdrive.today',
        'Делимобиль': 'delimobil.ru',
        'BelkaCar': 'belkacar.ru',
        'Cars7': 'cars7.ru',
        'RentRide': 'rentride.ru',
        'Whoosh': 'whoosh.bike',
        'МТС Юрент': 'urent.ru',
        'Велобайк': 'velobike.ru',
        'Lite': 'lite.rent',
        'Lime': 'li.me limebike.com',
        'TIER': 'tier.app',
        'Dott': 'ridedott.com',
        'Voi': 'voi.com voiscooters.com',
        'Bird': 'bird.co',
        'nextbike': 'nextbike.de nextbike.net nextbike.at nextbike.pl',
        'velOH': 'veloh.lu',
        'Villo': 'villo.be',
        'JCDecaux': 'jcdecaux.com jcdecaux.lu jcdecaux.be cyclocity.com',
        'Vélib': 'velib-metropole.fr',
        'VéloV': 'velov.grandlyon.com',
        'GRAOULIB': 'graoulib-eurometropolemetz.eu',
        'Velo Antwerpen': 'velo-antwerpen.be',
        'Donkey Republic': 'donkey.bike',
        'Spin': 'spin.app spin.pm',
        'Beryl': 'beryl.cc',
        'Citi Bike': 'citibikenyc.com',
        'Ситимобил': 'city-mobil.ru',
        'Uber': 'uber.com support-uber.com',
        'Gett': 'gett.com',
        'Bolt': 'bolt.eu',
        'Максим': 'taximaxim.ru',
        'Таксовичкоф': 'taxovichkof.ru',
    },
    'Досуг': {
        'Яндекс Афиша': 'afisha.yandex.ru afisha.yandex.kz',
        'Кинопоиск': 'kinopoisk.ru kino.yandex.ru',
        'Яндекс Музыка': 'music.yandex.ru music.yandex.com',
        'Яндекс Книги': 'books.yandex.ru bookmate.ru bookmate.com',
        'Афиша': 'afisha.ru',
        'МТС Live': 'live.mts.ru',
        'Ticketland': 'ticketland.ru',
        'Пономиналу': 'ponominalu.ru',
        'Кассир.ру': 'kassir.ru',
        'Ticketscloud': 'ticketscloud.com ticketscloud.org',
        'Timepad': 'timepad.ru',
        'Рамблер/касса': 'kassa.rambler.ru',
        'КАРО': 'karofilm.ru',
        'Синема Парк': 'kinoteatr.ru',
        'Киноход': 'kinohod.ru',
        'Tripster': 'tripster.ru',
        'Sputnik8': 'sputnik8.com',
        'СберЗвук': 'zvuk.com',
        'Литрес': 'litres.ru litres.com',
        'Иви': 'ivi.ru',
        'Okko': 'okko.tv',
        'START': 'start.ru',
        'KION': 'kion.ru',
        'Wink': 'wink.ru',
        'Амедиатека': 'amediateka.ru',
        'Netflix': 'netflix.com',
        'Spotify': 'spotify.com',
        'YouTube': 'youtube.com',
        'Steam': 'steampowered.com steamcommunity.com',
        'Epic Games': 'epicgames.com',
        'PlayStation': 'playstation.com playstation.net',
    },
    'Покупки': {
        'Мир Кубиков': 'mir-kubikov.ru mirkubikov.ru',
        '585 Золотой': '585zolotoy.ru 585gold.ru',
        '585 GOLD': '585gold.com zoloto585.ru',
        'Подписные издания': 'podpisnie.ru',
        'PiterGSM': 'pitergsm.ru',
        'SOKOLOV': 'sokolov.ru',
        'SUNLIGHT': 'sunlight.net',
        'Бронницкий ювелир': 'bronnitsy.com',
        'Мосигра': 'mosigra.ru',
        'Hobby Games': 'hobbygames.ru',
        'Book24': 'book24.ru',
        'Яндекс Маркет': 'market.yandex.ru market.yandex.com beru.ru',
        'Ozon': 'ozon.ru ozon.com',
        'Wildberries': 'wildberries.ru wb.ru wildberries.by wildberries.kz wildberries.am wildberries.kg',
        'Магнит Маркет': 'mm.ru kazanexpress.ru',
        'Читай-город': 'chitai-gorod.ru',
        'Буквоед': 'bookvoed.ru',
        'РИВ ГОШ': 'rivegauche.ru',
        'ЛЭТУАЛЬ': 'letu.ru',
        'Hoff': 'hoff.ru',
        'Петрович': 'petrovich.ru',
        'Сима-ленд': 'sima-land.ru',
        'O’STIN': 'ostin.com',
        'restore:': 're-store.ru',
        'Авито': 'avito.ru avito.com',
        'Мегамаркет': 'megamarket.ru sbermegamarket.ru goods.ru',
        'AliExpress': 'aliexpress.ru aliexpress.com alibaba.com',
        'Ярмарка Мастеров': 'livemaster.ru',
        'М.Видео': 'mvideo.ru',
        'Эльдорадо': 'eldorado.ru',
        'Технопарк': 'technopark.ru',
        'Регард': 'regard.ru',
        'KNS': 'kns.ru',
        'BORK': 'bork.ru',
        'SuperStep': 'superstep.ru',
        'Rendez-Vous': 'rendez-vous.ru',
        'DNS': 'dns-shop.ru',
        'Ситилинк': 'citilink.ru',
        'Лемана ПРО': 'lemanapro.ru leroymerlin.ru',
        'ВсеИнструменты.ру': 'vseinstrumenti.ru',
        'IKEA': 'ikea.com ikea.ru',
        'Lamoda': 'lamoda.ru',
        'SELA': 'sela.ru',
        'ZARINA': 'zarina.ru',
        'befree': 'befree.ru',
        'Periodica': 'periodica.press',
        'Airalo': 'airalo.com',
        'Леонардо': 'leonardo.ru',
        'Спортмастер': 'sportmaster.ru',
        'Золотое Яблоко': 'goldapple.ru',
        'Детский мир': 'detmir.ru',
        'Яндекс Доставка': 'delivery.yandex.ru',
        'Почта России': 'pochta.ru russianpost.ru',
        'СДЭК': 'cdek.ru cdek.com',
        'Boxberry': 'boxberry.ru',
        'Amazon': 'amazon.com amazon.de amazon.co.uk',
        'eBay': 'ebay.com',
    },
    'Еда': {
        'Яндекс Еда': 'eda.yandex.ru eats.yandex.com',
        'Яндекс Лавка': 'lavka.yandex.ru lavka.yandex.com',
        'Деливери': 'delivery-club.ru market-delivery.ru market-delivery.yandex.ru',
        'Самокат': 'samokat.ru',
        'Купер': 'kuper.ru sbermarket.ru',
        'Утконос': 'utkonos.ru',
        'Ozon fresh': 'fresh.ozon.ru',
        'ВкусВилл': 'vkusvill.ru',
        # По общему домену X5 нельзя установить конкретную сеть.
        'Перекрёсток': 'perekrestok.ru',
        'Впрок': 'vprok.ru',
        'Пятёрочка': '5ka.ru',
        'Чижик': 'chizhik.club',
        'Пакет от X5': 'x5paket.ru paket.x5.ru',
        'Магнит': 'magnit.ru',
        'Лента': 'lenta.com',
        'Азбука вкуса': 'av.ru',
        'METRO': 'metro-cc.ru',
        'АШАН': 'auchan.ru',
        'Дикси': 'dixy.ru',
        'Глобус': 'globus.ru',
        'О’КЕЙ': 'okeydostavka.ru okeymarket.ru',
        'SPAR': 'myspar.ru spar-online.ru',
        'Верный': 'verno-info.ru',
        'ДА!': 'market-da.ru',
        'Монетка': 'monetka.ru',
        'Ярче!': 'yarcheplus.ru',
        'Бахетле': 'bahetle.com',
        'Табрис': 'tabris.ru',
        'Слата': 'slata.ru',
        'Магнолия': 'mgnl.ru',
        'SimpleWine': 'simplewine.ru',
        'Красное&Белое': 'krasnoeibeloe.ru',
        'ВинЛаб': 'winelab.ru',
        'Ароматный Мир': 'amwine.ru',
        'Бристоль': 'bristol.ru',
        'WineStyle': 'winestyle.ru',
        'LUDING': 'luding.ru',
        'Шефмаркет': 'chefmarket.ru',
        'Grow Food': 'growfood.pro',
        'Level Kitchen': 'levelkitchen.com',
        'Достаевский': 'dostaevsky.ru',
        'Тануки': 'tanuki.ru',
        'Суши Wok': 'sushiwok.ru',
        'Теремок': 'teremok.ru',
        'Вкусно — и точка': 'vkusnoitochka.ru',
        'Ростикс': 'rostics.ru kfc.ru',
        'Бургер Кинг': 'burgerkingrus.ru',
        'Додо Пицца': 'dodopizza.ru dodobrands.io',
        'Чиббис': 'chibbis.ru',
        'Много лосося': 'mnogolososya.ru',
        'Якитория': 'yakitoriya.ru',
        'ТОКИО-CITY': 'tokyo-city.ru',
        'СушиСтор': 'sushistore.ru',
        'Штолле': 'stolle.ru',
        'Папа Джонс': 'papajohns.ru',
        'ПиццаФабрика': 'pizzafabrika.ru',
        'Пиццарони': 'pizzaroni.ru',
        'Pizza Hut': 'pizzahut.ru',
        'FoodBand': 'foodband.ru',
        'FARFOR': 'farfor.ru',
        'JustFood': 'justfood.pro',
        'YamDiet': 'yamdiet.com',
    },
    'Деньги': {
        'Invoicebox': 'invoicebox.ru invoicebox.com',
        'iBox': 'ibox.ru',
        'Яндекс Пэй': 'pay.yandex.ru bank.yandex.ru split.yandex.ru',
        'ЮMoney': 'yoomoney.ru money.yandex.ru',
        'ЮKassa': 'yookassa.ru',
        'Т-Банк': 'tbank.ru tinkoff.ru tinkoffbank.ru',
        'Т—Ж': 't-j.ru journal.tinkoff.ru journal.tbank.ru',
        'Сбер': 'sberbank.ru sber.ru sberbank.com',
        'СберПрайм': 'sberprime.sber.ru sberprime.ru',
        'Газпром Бонус': 'gazprombonus.ru',
        'Альфа-Банк': 'alfabank.ru alfabank.com',
        'ВТБ': 'vtb.ru',
        'Газпромбанк': 'gazprombank.ru',
        'Райффайзенбанк': 'raiffeisen.ru',
        'Банк Открытие': 'open.ru',
        'Совкомбанк': 'sovcombank.ru',
        'Ozon Банк': 'ozonbank.ru bank.ozon.ru',
        'Точка': 'tochka.com',
        'Московская биржа': 'moex.com',
        'Банки.ру': 'banki.ru',
        'Сравни': 'sravni.ru',
        'Ингосстрах': 'ingos.ru',
        'АльфаСтрахование': 'alfastrah.ru',
        'PayPal': 'paypal.com',
        'Stripe': 'stripe.com',
        'CloudPayments': 'cloudpayments.ru',
        'Робокасса': 'robokassa.ru robokassa.com',
        'Чеки Яндекса': 'check.yandex.ru ofd.yandex.ru ofd.yandex.net ofd-ya.ru ofd-ya.net',
        'Платформа ОФД': 'platformaofd.ru',
        'crpo.su': 'crpo.su',
        'Первый ОФД': '1-ofd.ru',
        'ОФД.ру': 'ofd.ru',
        'Такском': 'taxcom.ru',
        'Контур': 'kontur.ru kontur-f.ru',
        'Контур.ОФД': 'ofd.kontur.ru kontur.ofd.ru konturcheck.ru checkkontur.ru',
        'АТОЛ': 'atol.ru atol.online',
    },
    'Дом и связь': {
        'Яндекс Недвижимость': 'realty.yandex.ru',
        'Циан': 'cian.ru',
        'Домклик': 'domclick.ru',
        'Авто.ру': 'auto.ru',
        'Дром': 'drom.ru',
        'Ростелеком': 'rt.ru rostelecom.ru',
        'МТС': 'mts.ru',
        'МТС Premium': 'premium.mts.ru',
        'МегаФон': 'megafon.ru',
        'Билайн': 'beeline.ru',
        'Т2': 't2.ru tele2.ru',
        'Yota': 'yota.ru',
        'Дом.ру': 'dom.ru',
        'Мосэнергосбыт': 'mosenergosbyt.ru',
        'Госуслуги': 'gosuslugi.ru',
        'Госуслуги Санкт-Петербурга': 'gu.spb.ru',
        'Мос.ру': 'mos.ru',
        'Налоговая служба': 'nalog.ru nalog.gov.ru',
    },
    'Общение': {
        'ВКонтакте': 'vk.com vk.ru vkontakte.ru',
        'Одноклассники': 'ok.ru odnoklassniki.ru',
        'Telegram': 'telegram.org',
        'WhatsApp': 'whatsapp.com',
        'Discord': 'discord.com discordapp.com',
        'LinkedIn': 'linkedin.com',
        'Facebook': 'facebook.com facebookmail.com',
        'Instagram': 'instagram.com',
        'X': 'x.com twitter.com',
        'Pinterest': 'pinterest.com',
        'Reddit': 'reddit.com redditmail.com',
        'Дзен': 'dzen.ru zen.yandex.ru',
        'Мой Мир': 'my.mail.ru',
        'Пикабу': 'pikabu.ru',
        'Medium': 'medium.com',
        'Substack': 'substack.com',
    },
    'Работа и учёба': {
        'Suno': 'suno.com suno.ai',
        'Lovable': 'lovable.dev',
        'Яндекс Практикум': 'practicum.yandex.ru practicum.ru praktikum.yandex.ru',
        'Яндекс Трекер': 'tracker.yandex.ru',
        'Яндекс Вебмастер': 'webmaster.yandex.ru',
        'Яндекс Директ': 'direct.yandex.ru direct.yandex.com',
        'Битрикс24': 'bitrix24.ru bitrix24.com 1c-bitrix.ru',
        'МТС Линк': 'mts-link.ru webinar.ru',
        'Telemetr': 'telemetr.me',
        'OpenRouter': 'openrouter.ai',
        'TwitterAPI.io': 'twitterapi.io',
        'Яндекс Метрика': 'metrika.yandex.ru',
        'Яндекс Бизнес': 'business.yandex.ru',
        'Яндекс Крауд': 'crowd.yandex.ru',
        'Яндекс Карты': 'maps.yandex.ru',
        'Яндекс Заправки': 'fuel.yandex.ru',
        'Яндекс Диск': 'disk.yandex.ru disk.yandex.com',
        'Яндекс Почта': 'mail.yandex.ru mail.yandex.com',
        'Яндекс Календарь': 'calendar.yandex.ru',
        'Яндекс Телемост': 'telemost.yandex.ru',
        'Яндекс Услуги': 'uslugi.yandex.ru',
        'Яндекс Взгляд': 'surveys.yandex.ru',
        'Яндекс 360': '360.yandex.ru 360.yandex.com',
        'Яндекс ID': 'id.yandex.ru passport.yandex.ru passport.yandex.com',
        'Яндекс Плюс': 'plus.yandex.ru plus.yandex.com',
        'Yandex Cloud': 'cloud.yandex.ru cloud.yandex.com yandex.cloud',
        'REG.RU': 'reg.ru',
        'Google Play': 'play.google.com',
        'Google': 'google.com google.ru',
        'Apple': 'apple.com itunes.com',
        'Microsoft': 'microsoft.com microsoftonline.com',
        'Облако Mail': 'cloud.mail.ru',
        'GitHub': 'github.com',
        'GitLab': 'gitlab.com',
        'Atlassian': 'atlassian.com atlassian.net',
        'Notion': 'notion.so notion.com',
        'Figma': 'figma.com',
        'Miro': 'miro.com',
        'Zoom': 'zoom.us zoom.com',
        'Slack': 'slack.com',
        'Trello': 'trello.com',
        'Dropbox': 'dropbox.com',
        'Adobe': 'adobe.com',
        'Canva': 'canva.com',
        'OpenAI': 'openai.com chatgpt.com',
        'Claude': 'anthropic.com claude.ai',
        'ElevenLabs': 'elevenlabs.io',
        'Cursor': 'cursor.com cursor.sh anysphere.inc',
        'Midjourney': 'midjourney.com',
        'Replit': 'replit.com',
        'Vercel': 'vercel.com',
        'Perplexity': 'perplexity.ai',
        'HeadHunter': 'hh.ru hh.kz',
        'Хабр': 'habr.com habrahabr.ru',
        'vc.ru': 'vc.ru',
        'Coursera': 'coursera.org',
        'Stepik': 'stepik.org',
        'Duolingo': 'duolingo.com',
        'Skyeng': 'skyeng.ru',
        'Skillbox': 'skillbox.ru',
        'Нетология': 'netology.ru',
    },
}
_BRANDS['Чтение']={
    'The Information':'theinformation.com','BetaList':'betalist.com',
    'Every':'every.to','Quora':'quora.com','Синхронизация':'synchronize.ru synchronization.ru',
    'Лабиринт':'labirint.ru labirintmail.ru labirint-mail.ru',
    'The Bell':'thebell.io thebell.ru','Product Hunt':'producthunt.com',
    'The Verge':'theverge.com','Wired':'wired.com',
    'Tilda':'tilda.cc','Медуза':'meduza.io',
    'Boosty':'boosty.to boosty.ru',
    'Бюро Горбунова':'bureau.ru artgorbunov.ru',
    'Epic Growth':'epicgrowth.io epicgrowth.ru',
    'Patreon':'patreon.com','Лайфхакер':'lifehacker.ru','SETTERS Media':'setters.media',
    'Коммерсантъ':'kommersant.ru',
    'Ведомости':'vedomosti.ru','Forbes':'forbes.ru','ТАСС':'tass.ru',
    'РБК':'rbc.ru','Яндекс Кью':'q.yandex.ru',
    'N+1':'nplus1.ru',
    'Spark':'spark.ru','Hacker News':'ycombinator.com',
    'The New York Times':'nytimes.com','Pocket':'getpocket.com',
    'GoPractice':'gopractice.ru gopractice.io',
}
for _category, _providers in (('Поездки',TRAVEL_BRANDS),('Досуг',CULTURE_BRANDS)):
    for _name, _aliases in _providers.items():
        _old = _BRANDS[_category].get(_name,'')
        _BRANDS[_category][_name] = ' '.join(dict.fromkeys((_old+' '+_aliases).split()))
_DOMAINS = {domain: (brand, aliases.split()[0], category)
            for category, brands in _BRANDS.items() for brand, aliases in brands.items()
            for domain in aliases.split()}
_CATEGORIES = {brand: category for brand, _, category in _DOMAINS.values()}
_PERSONAL = set('yandex.ru yandex.com yandex.kz yandex.by yandex.ua ya.ru yandex.com.tr '
                'mail.ru list.ru bk.ru inbox.ru internet.ru rambler.ru gmail.com googlemail.com '
                'outlook.com outlook.ru hotmail.com msn.com live.com yahoo.com yahoo.ru yahoo.co.uk '
                'icloud.com me.com mac.com protonmail.com proton.me pm.me tut.by ukr.net '
                'tuta.com tutanota.com mail.com ro.ru fmail.ru qip.ru mail.ua fastmail.com'.split())
_COMPOUND = {'com.ru', 'net.ru', 'org.ru', 'co.uk', 'com.au', 'com.tr', 'com.ua', 'com.kz', 'co.jp'}
_SENDER = re.compile(r'^[\w.+-]+@[\w.-]+$')
_DOMAIN = re.compile(r'[\w-]+(?:\.[\w-]+)+')
_ROLE = re.compile(r'^(?:no[._-]?reply|do[._-]?not[._-]?reply|robot|info|support|hello|news|digest|newsletter|'
                   r'notify|notifications?|mail|mailing|letters?|newsletters?|shop|order[s]?|sales|tickets?|'
                   r'receipts?|checks?|billetterie|admissions?|boxoffice|e-?tickets?|reservations?|booking|offers?|payment[s]?|service|billing|promo|bonus|alert[s]?|marketing|editor|'
                   r'security|account[s]?|team|help|welcome|updates?|delivery|postmaster|subscribe)(?:[._+-]|$)')
_SERVICE = re.compile(r'\b(?:код(?: для)? (?:входа|подтверждения|авторизации)|одноразов\w* код|код[: ]+\d{4,8}\b|'
                      r'пароль|заявк\w* принята|доступ к|регистраци[яию]|подписк[аиу]|восстановлени\w* доступа|'
                      r'ваш[аи]? билет\w*|посадочн\w* талон|статус заказа|ваш заказ|вход с|автопродлени\w*|'
                      r'security alert|your (?:code|booking|ticket)|sign[ -]?in|login|unsubscribe confirmation|'
                      r'(?:membership|subscription) (?:has been |was )?(?:renewed|cancel+ed|expired)|'
                      r'payment (?:successful|received|confirmed|failed|declined)|invoice paid|you were charged)\b',re.I)
_DIGEST = re.compile(r'\b(?:дайджест|обзор за|новости|итоги|подборк[аиу]|рассылк[аиу]|топ[- ]?\d+|'
                     r'еженедельн\w*|ежедневн\w*|выпуск|digest|monthly|highlights|roundup)\b',re.I)
_OFFER = re.compile(r'\b(?:промо[- ]?код|распродаж\w*|скидк\w*|акци[яию]|предложение|бонус\w*|'
                    r'выгодн\w*|выгода|подарок|подарки|в подарок|баллы|горящие|чёрная пятница|черная пятница|'
                    r'cashback|exclusive offer|offers?|deals?|specials?|coupon|promotion)\b',re.I)
_USE = re.compile(r'\b(?:кассовый чек|чек (?:по|за|на|от)|ваш(?:а|е|и)? (?:заказ|билет|бронирование|бронь|поездка)|'
                  r'заказ\b.{0,30}(?:оплачен|доставлен|выдан)|(?:билеты|бронь|бронирование) подтвержден[аоы]?|'
                  r'подписка продлена|оплата прошла|плат[её]ж (?:получен|выполнен)|your (?:order|receipt|booking)|booking confirmed|'
                  r'payment (?:successful|received|confirmed)|invoice paid|you were charged|subscription (?:was |has been )?renewed)\b',re.I)
_OPT_OUT = re.compile(r'отписаться от рассылки|управлять рассылкой|unsubscribe',re.I)


def _digest(value: str) -> bytes:
    return blake2b(value.encode('utf-8'), digest_size=16).digest()


def _sender(raw: str) -> str:
    raw = raw.strip().lower()
    return raw if _SENDER.fullmatch(raw) else newsletters.address(raw)


def _classify(domain: str, local: str) -> tuple[str, str, str] | None:
    domain = domain.lower()
    labels = domain.split('.')
    if len(labels) < 2 or len(domain) > 253 or not _DOMAIN.fullmatch(domain):
        return None
    for i in range(len(labels)-1):
        suffix = '.'.join(labels[i:])
        if suffix in _DOMAINS:
            return _DOMAINS[suffix]
        # Название сервиса в имени общедоступного ящика может выбрать любой человек.
        if suffix in _PERSONAL:
            return None
    n = 3 if '.'.join(labels[-2:]) in _COMPOUND else 2
    if len(labels) < n or len(labels[-n]) > 48:
        return None
    root = '.'.join(labels[-n:])
    return root, root, 'Другие сервисы'


_TRANSACTIONAL = re.compile(
    r'(?:no[._-]?reply|do[._-]?not[._-]?reply|robot|info|support|notify|notifications?|notices?|'
    r'mail|shop|orders?|sales|receipts?|checks?|invoices?|bills?|billing|payments?|service|'
    r'alerts?|updates?|delivery|shipping|dispatch|rides?|trips?|rentals?)'
    r'(?:[._-](?:orders?|delivery|receipts?|billing|rides?|notify|noreply))?')
_DNS_LABEL = re.compile(r'[a-zа-яё0-9](?:[a-zа-яё0-9-]{0,61}[a-zа-яё0-9])?')


def service_domain(row: dict) -> str:
    """Метка незнакомой службы для личного отчёта. Не доказывает саму операцию."""
    from .templates import safe_header, _PRIVATE
    address = safe_header(row)
    if not address or not _TRANSACTIONAL.fullmatch(address[0]):
        return ''
    local, domain = address
    brand = _classify(domain, local)
    if not brand or brand[2] != 'Другие сервисы' or len(brand[1]) > 40:
        return ''
    labels = domain.split('.')
    if not labels[-1].isalpha() or not all(_DNS_LABEL.fullmatch(label) for label in labels):
        return ''
    # Не принимать известный адрес внутри чужого домена, например shop.ozon.ru.example.
    for stop in range(2, len(labels)):
        for size in (2, 3):
            if stop < size:
                continue
            part = '.'.join(labels[stop-size:stop])
            if part in _DOMAINS or part in _PERSONAL:
                return ''
    head = (row.get('subject') or '').strip()
    body = row.get('text') or ''
    if (not isinstance(body, str) or health.is_health(dict(sender=row['sender'],subject=head,text=body))
            or _PRIVATE.search(body)
            or re.match(r'(?:re|fw|fwd|ответ|пересл)\s*:', head, re.I)
            or _OFFER.search(head) or newsletters._PROMO.search(head) or newsletters._DIGEST.search(head)):
        return ''
    return brand[1]


def _stream(subject: str, text: str) -> str:
    """Особое значение для защищённого письма. Обычная переписка даёт пустую строку."""
    if text and (newsletters._SERVICE.search(text[:250]) or _SERVICE.search(text[:250])):
        return 'Служебное'
    if re.match(r'^(?:re|fw|fwd|ответ|пересл)\s*:', subject, re.I):
        return ''
    if newsletters.travel_offer(subject):
        return 'Акции'
    if newsletters._SERVICE.search(subject) or _SERVICE.search(subject):
        return 'Служебное'
    if newsletters._DIGEST.search(subject) or _DIGEST.search(subject):
        return 'Дайджест'
    if newsletters._PROMO.search(subject) or _OFFER.search(subject):
        return 'Акции'
    if _OPT_OUT.search(text):
        return 'Другие выпуски'
    return ''


def _iso(ordinal: int) -> str:
    return date.fromordinal(ordinal).isoformat() if ordinal else ''


@dataclass(slots=True)
class _Activity:
    count: int = 0
    first: int = 0
    last: int = 0
    recent: int = 0
    previous: int = 0
    confirmations: int = 0
    last_use: int = 0
    months: set[int] = field(default_factory=set)

    def add(self, day: int, month: int, age: int):
        self.count += 1
        self.first = min(self.first or day, day)
        self.last = max(self.last, day)
        self.months.add(month)
        self.recent += age < 90
        self.previous += 90 <= age < 180

    def merge(self, other: _Activity):
        if not other.count:
            return
        self.count += other.count
        self.first = min(self.first or other.first, other.first)
        self.last = max(self.last, other.last)
        self.recent += other.recent
        self.previous += other.previous
        self.months.update(other.months)
        self.confirmations += other.confirmations
        self.last_use = max(self.last_use, other.last_use)

    def card(self, brand: tuple) -> dict:
        title, domain, category = brand
        return dict(title=title, domain=domain, category=category, count=self.count, first=_iso(self.first),
                    last=_iso(self.last), recent=self.recent, previous=self.previous, months=len(self.months),
                    confirmations=self.confirmations, last_use=_iso(self.last_use))


@dataclass(slots=True)
class _Stream(_Activity):
    templates: set[bytes] = field(default_factory=set)

    def merge(self, other: _Stream):
        _Activity.merge(self, other)
        self.templates.update(other.templates)


def _rank(items, latest=False, limit=100):
    def order(item):
        key, value = item
        return (-value.last, -value.count, key) if latest else (-value.count, -value.last, key)
    return nsmallest(limit, items, key=order)


class MailProfile:
    """Один день отсечения, один ящик. Повторы устраняет источник до передачи строки."""

    def __init__(self, today: str | None = None):
        now = date.fromisoformat(today) if today is not None else datetime.now(timezone(timedelta(hours=3))).date()
        self.today = now.isoformat()
        self._day = now.toordinal()
        self._year_days = self._day - now.replace(month=1, day=1).toordinal() + 1
        self._year_services = defaultdict(_Activity)
        self._previous_services = defaultdict(_Activity)
        self._previous_year = now.year - 1
        self._previous_days = (date(now.year, 1, 1) - date(max(1, now.year - 1), 1, 1)).days
        self._incoming = _Activity()
        self._outgoing = _Activity()
        self._days = set()
        self._week = Counter()
        self._daily = Counter()
        self._months = Counter()
        self._years = Counter()
        self._addresses = set()
        self._senders = defaultdict(_Activity)
        self._services = defaultdict(_Activity)
        self._lists = defaultdict(_Stream)
        self._protected = Counter()
        self._unread = self._known = self._skipped = 0

    def add(self, row: dict, sent: bool = False):
        """Добавить нормализованное письмо. Дата — день в часовом поясе источника."""
        if not isinstance(sent, bool):
            raise TypeError('Укажите направление письма логическим значением.')
        try:
            stamp = date.fromisoformat(row['date'])
        except (ValueError, KeyError, TypeError):
            self._skipped += 1
            return
        day = stamp.toordinal()
        age = self._day - day
        if age < 0:
            self._skipped += 1
            return
        month = stamp.year * 12 + stamp.month - 1
        (self._outgoing if sent else self._incoming).add(day, month, age)
        self._months[month, sent] += 1
        self._years[stamp.year, sent] += 1
        if sent:
            return
        self._days.add(day)
        if age < max(90, self._year_days + self._previous_days):
            self._daily[age] += 1
        self._week[stamp.weekday()] += 1
        if isinstance(row.get('is_read'), bool):
            self._known += 1
            self._unread += not row['is_read']
        sender = _sender(row.get('sender') or '')
        if not sender or '.' not in sender.partition('@')[2]:
            return
        token = _digest(sender)
        self._addresses.add(token)
        local, _, domain = sender.partition('@')
        brand = _classify(domain, local)
        if not brand or row.get('medical'):
            return
        subject, body = row.get('subject') or '', row.get('text') or ''
        if health.is_health({'sender':sender, 'subject':subject, 'text':body}):
            return
        # Пропускаем неизвестные домены, даже если у них есть рассылка.
        # Названия в годовом рейтинге берём только из словаря сервисов.
        if age < self._year_days + self._previous_days and brand[1] in _DOMAINS:
            services = self._year_services if age < self._year_days else self._previous_services
            services[brand[0]].add(day, month, age)
        kind = _stream(subject, body)
        if brand[2] == 'Другие сервисы' and not kind and not _ROLE.match(local):
            return
        self._senders[brand, token].add(day, month, age)
        self._services[brand].add(day, month, age)
        if _USE.search(subject) and not newsletters.is_promo(subject) and not re.search(
                r'^(?:re:|fw:|ответ:)|не оплачен|оформите|(?:отмен|верн|возврат|ошибк|отклон)',subject,re.I):
            for activity in (self._senders[brand, token],self._services[brand]):
                activity.confirmations += 1
                activity.last_use = max(activity.last_use,day)
        if kind == 'Служебное':
            self._protected[token] += 1
        elif kind:
            stream = self._lists[brand, token, kind]
            stream.add(day, month, age)
            stream.templates.add(_digest(newsletters.template(subject)))

    def merge(self, other: MailProfile) -> MailProfile:
        """Объединить непересекающиеся части одного ящика с общим днём отсечения."""
        if self is other or other.today != self.today:
            raise ValueError('Нужны разные части одного отчёта, рассчитанные на один день.')
        self._incoming.merge(other._incoming)
        self._outgoing.merge(other._outgoing)
        self._days.update(other._days)
        self._addresses.update(other._addresses)
        self._months.update(other._months)
        self._years.update(other._years)
        self._week.update(other._week)
        self._daily.update(other._daily)
        self._protected.update(other._protected)
        self._known += other._known
        self._unread += other._unread
        self._skipped += other._skipped
        for mine, theirs in ((self._senders,other._senders),(self._services,other._services),
                             (self._lists,other._lists),(self._year_services,other._year_services),
                             (self._previous_services,other._previous_services)):
            for key, stats in theirs.items():
                mine[key].merge(stats)
        return self

    def year_activity(self, *, previous=False) -> dict:
        """Дни и сервисы за текущий или предыдущий календарный год."""
        services = self._previous_services if previous else self._year_services
        offset, days = (self._year_days, self._previous_days) if previous else (0, self._year_days)
        ranked = sorted(services.items(), key=lambda item: (-item[1].count, item[0]))
        result = dict(year=f'{self._previous_year:04d}' if previous else self.today[:4],
                      daily=[self._daily[age] for age in range(offset+days-1, offset-1, -1)],
                      senders=[dict(name=name, count=stats.count) for name, stats in ranked[:5]])
        if ranked:
            result['services'] = [
                dict(title=name, category=_CATEGORIES[name], count=stats.count,
                     first=_iso(stats.first), last=_iso(stats.last)) for name, stats in ranked
            ]
        return result

    def result(self, *, directory_limit=100) -> dict:
        """Снимок без исходных текстов, имён корреспондентов, адресов и идентификаторов писем."""
        incoming, outgoing = self._incoming, self._outgoing
        days = [d for d in (incoming.first, outgoing.first) if d]
        months = [dict(month=f'{m//12:04d}-{m%12+1:02d}', received=self._months[m, False], sent=self._months[m, True])
                  for m in sorted(incoming.months | outgoing.months)]
        years = [dict(year=f'{y:04d}', received=self._years[y, False], sent=self._years[y, True])
                 for y in sorted({y for y,_ in self._years})]
        regular = [(key, s) for key,s in self._lists.items() if s.count >= 2]
        def lists(latest=False):
            return [dict(s.card(brand), kind=kind, templates=len(s.templates), protected=self._protected[token])
                    for (brand,token,kind),s in _rank(regular, latest, 20 if latest else 100)]
        senders=[]
        sender_numbers=Counter()
        for (brand,_),s in _rank(self._senders.items(),limit=directory_limit):
            card=s.card(brand)
            sender_numbers[brand]+=1
            if sender_numbers[brand]>1:
                card['title']+=' · адрес '+str(sender_numbers[brand])
            senders.append(card)
        return dict(
            first=_iso(min(days,default=0)), last=_iso(max(incoming.last,outgoing.last)),
            first_received=_iso(incoming.first), last_received=_iso(incoming.last),
            first_sent=_iso(outgoing.first), last_sent=_iso(outgoing.last),
            received=incoming.count, sent=outgoing.count, recent=incoming.recent, previous=incoming.previous,
            unread=self._unread, read_known=self._known, active_days=len(self._days), skipped=self._skipped,
            last90=[self._daily[age] for age in range(89,-1,-1)],
            yearActivity=self.year_activity(),
            **({'previousActivity': self.year_activity(previous=True)}
               if self._years[self._previous_year, False] else {}),
            months=months, years=years, weekdays=[self._week[i] for i in range(7)],
            sender_count=len(self._addresses), service_count=len(self._services),
            senders=senders,
            services=[s.card(brand) for brand,s in _rank(self._services.items(),limit=directory_limit)],
            latest_services=[s.card(brand) for brand,s in _rank(self._services.items(),True,20)],
            list_count=len(regular), list_messages=sum(s.count for _,s in regular),
            lists=lists(), latest_lists=lists(True),
        )
