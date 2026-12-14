"""Домены перевозчиков и броней. Сам по себе отправитель не подтверждает поездку."""

import re

# Первая запись группы — общий ключ заказов. Остальные — домены того же сервиса.
_GROUPS = {
    'flight': (
        'aeroflot.ru aeroflot.com', 's7.ru s7airlines.ru', 'pobeda.aero flypobeda.ru',
        'uralairlines.ru uralairlines.com u6.ru', 'smartavia.ru flysmartavia.com',
        'utair.ru', 'nordwindairlines.ru nordwindairlines.com', 'azimuth.aero', 'azurair.ru',
        'rossiya-airlines.com', 'flyredwings.com', 'nordstar.ru', 'yakutia.aero',
        'severstal-avia.ru', 'iraero.ru', 'rusline.aero', 'yamalaero.ru yamal.aero',
        'uvtaero.ru', 'flyone.eu flyone.am', 'flykhiva.uz', 'aeronomad.kg',
        'centrum-air.com centrum-air.ru', 'vietravelairlines.com',
        'flyaurora.ru', 'belavia.by', 'airastana.com', 'flyarystan.com',
        'uzairways.com', 'aircompanyarmenia.com', 'azal.az', 'georgian-airways.com',
        'turkishairlines.com', 'flypgs.com e-flypgs.com', 'ajet.com', 'sunexpress.com',
        'airserbia.com', 'emirates.com', 'etihad.com', 'flydubai.com', 'qatarairways.com',
        'airarabia.com', 'gulfair.com', 'omanair.com', 'saudia.com', 'egyptair.com',
        'elal.com', 'lufthansa.com', 'swiss.com', 'austrian.com', 'brusselsairlines.com',
        'airfrance.com airfrance.fr', 'klm.com', 'britishairways.com', 'iberia.com',
        'ita-airways.com', 'flytap.com', 'lot.com',
        'aerlingus.com', 'finnair.com', 'flysas.com sas.se', 'icelandair.com',
        'wizzair.com', 'ryanair.com', 'easyjet.com', 'vueling.com', 'eurowings.com',
        'transavia.com', 'norwegian.com', 'aegeanair.com', 'airbaltic.com',
        'airchina.com airchina.cn', 'ceair.com', 'csair.com', 'hnair.com hainanairlines.com',
        'china-airlines.com', 'cathaypacific.com', 'evaair.com', 'singaporeair.com',
        'jal.co.jp', 'ana.co.jp', 'koreanair.com', 'flyasiana.com', 'thaiairways.com',
        'airasia.com', 'vietjetair.com', 'vietnamairlines.com', 'airindia.com',
        'goindigo.in', 'malaysiaairlines.com', 'qantas.com', 'jetstar.com',
        'united.com', 'aa.com', 'delta.com', 'southwest.com', 'jetblue.com',
        'aircanada.com', 'westjet.com', 'latam.com', 'avianca.com',
    ),
    'train': (
        'rzd.ru rzd-bonus.ru rzdbonus.ru', 'aeroexpress.ru', 'central-ppk.ru',
        'pass.rw.by', 'bilet.railways.kz', 'belgiantrain.be b-europe.com b-rail.be', 'eurostar.com thalys.com',
        'sncf-connect.com oui.sncf sncf.fr', 'ouigo.com', 'bahn.de bahn.com', 'oebb.at',
        'trenitalia.com trenitalia.it', 'italotreno.it', 'renfe.com', 'iryo.eu',
        'sbb.ch', 'ns.nl nsinternational.com', 'cd.cz', 'intercity.pl',
        'trainline.com thetrainline.com', 'raileurope.com', 'nationalrail.co.uk',
        'avantiwestcoast.co.uk', 'lner.co.uk', 'vr.fi', 'sj.se', 'amtrak.com',
        'viarail.ca', 'irctc.co.in', 'jr-central.co.jp', 'jreast.co.jp', 'smart-ex.jp',
    ),
    'transport': (
        'flixbus.com flixbus.de flixbus.fr flixbus.it flixbus.ru', 'blablabus.com',
        'luxexpress.eu', 'ecolines.net ecolines.ru', 'eurolines.com', 'busticket.ru',
        'busfor.ru busfor.com', 'unitiki.com', 'avtovokzaly.ru', 'avibus.ru',
        'biletnaavto.ru', 'bus.tutu.ru', 'busbud.com', 'alsa.es',
        'nationalexpress.com', 'greyhound.com', 'megabus.com', 'redbus.in',
    ),
    'hotel': (
        'ostrovok.ru zenhotels.com', 'booking.com', 'travelline-mail.com travellinemail.com travelline.ru travelline.pro',
        'sutochno.ru', 'bronevik.com', 'airbnb.com airbnb.ru', 'agoda.com', 'hotels.com',
        'hostelworld.com', 'accor.com',
        'marriott.com', 'hilton.com', 'hyatt.com', 'ihg.com', 'radissonhotels.com',
        'bestwestern.com', 'premierinn.com', 'azimuthotels.com', 'cosmosgroup.ru',
        '101hotels.com', 'tvil.ru', 'otello.ru',
    ),
    'cinema': ('kinopoisk.ru', 'kinobilety.ru', 'cinemapark.ru', 'karofilm.ru'),
    'excursion': ('tripster.ru', 'sputnik8.com'),
    'culture': ('afisha.yandex.ru', 'afisha.ru', 'kassir.ru', 'ticketland.ru'),
    '': (
        'travel.yandex.ru travel.yandex.com travel.yandex.kz travel.yandex.by', 'tutu.ru',
        'trip.com ctrip.com', 'onetwotrip.com onetwotrip.ru', 'kupibilet.ru kupibilet.com',
        'ozon.travel travel.ozon.ru', 'travel.tbank.ru travel.tinkoff.ru',
        'expedia.com', 'omio.com goeuro.com', 'regiojet.com regiojet.cz',
        '12go.asia', '12go.com', 'blablacar.com blablacar.ru', 'kiwi.com', 'gotogate.com',
        'tickets.ru', 'biletix.ru', 'aviakassa.com', 'city.travel', 'level.travel',
    ),
}

DOMAINS={kind:tuple(suffix for group in groups for suffix in group.split())
         for kind,groups in _GROUPS.items()}
_SERVICES={suffix:(group.split()[0],kind) for kind,groups in _GROUPS.items()
           for group in groups for suffix in group.split()}


def service(domain):
    """Сначала самое узкое совпадение. Домен перевозчика может быть частью агрегатора."""
    host=domain.rstrip('.').casefold()
    while host:
        if host in _SERVICES:return _SERVICES[host]
        host=host.partition('.')[2]
    return domain,''

# Марки задаём явно, чтобы домен без проверенного названия не подменять догадкой.
_NAMES = {
    'eurolines.com':'Eurolines', 'aircompanyarmenia.com':'Armenia',
    'busticket.ru':'BusTicket.ru', 'biletnaavto.ru':'Билет на авто',
    'aeroflot.ru':'Аэрофлот', 's7.ru':'S7 Airlines', 'pobeda.aero':'Победа',
    'uralairlines.ru':'Уральские авиалинии', 'smartavia.ru':'Smartavia', 'utair.ru':'Utair',
    'nordwindairlines.ru':'Nordwind Airlines', 'azimuth.aero':'Азимут', 'azurair.ru':'Azur Air',
    'rossiya-airlines.com':'Россия', 'flyredwings.com':'Red Wings', 'nordstar.ru':'NordStar',
    'yakutia.aero':'Якутия', 'flyaurora.ru':'Аврора', 'belavia.by':'Белавиа',
    'severstal-avia.ru':'Северсталь', 'iraero.ru':'ИрАэро', 'rusline.aero':'РусЛайн',
    'yamalaero.ru':'Ямал', 'uvtaero.ru':'ЮВТ Аэро', 'flyone.eu':'FLYONE',
    'flykhiva.uz':'Fly Khiva', 'aeronomad.kg':'Aero Nomad Airlines',
    'centrum-air.com':'Centrum Air', 'vietravelairlines.com':'Vietravel Airlines',
    'airastana.com':'Air Astana', 'flyarystan.com':'FlyArystan', 'uzairways.com':'Uzbekistan Airways',
    'azal.az':'Azerbaijan Airlines', 'georgian-airways.com':'Georgian Airways',
    'turkishairlines.com':'Turkish Airlines', 'flypgs.com':'Pegasus Airlines',
    'ajet.com':'AJet', 'sunexpress.com':'SunExpress', 'airserbia.com':'Air Serbia',
    'emirates.com':'Emirates', 'etihad.com':'Etihad Airways', 'flydubai.com':'flydubai',
    'qatarairways.com':'Qatar Airways', 'airarabia.com':'Air Arabia', 'gulfair.com':'Gulf Air',
    'omanair.com':'Oman Air', 'saudia.com':'Saudia', 'egyptair.com':'EgyptAir', 'elal.com':'El Al',
    'lufthansa.com':'Lufthansa', 'swiss.com':'SWISS', 'austrian.com':'Austrian Airlines',
    'brusselsairlines.com':'Brussels Airlines', 'airfrance.com':'Air France', 'klm.com':'KLM',
    'britishairways.com':'British Airways', 'iberia.com':'Iberia', 'ita-airways.com':'ITA Airways',
    'flytap.com':'TAP Air Portugal', 'lot.com':'LOT', 'aerlingus.com':'Aer Lingus',
    'finnair.com':'Finnair', 'flysas.com':'SAS', 'icelandair.com':'Icelandair',
    'wizzair.com':'Wizz Air', 'ryanair.com':'Ryanair', 'easyjet.com':'easyJet', 'vueling.com':'Vueling',
    'eurowings.com':'Eurowings', 'transavia.com':'Transavia', 'norwegian.com':'Norwegian',
    'aegeanair.com':'Aegean Airlines', 'airbaltic.com':'airBaltic',
    'airchina.com':'Air China', 'ceair.com':'China Eastern Airlines', 'csair.com':'China Southern Airlines',
    'hnair.com':'Hainan Airlines', 'china-airlines.com':'China Airlines', 'cathaypacific.com':'Cathay Pacific',
    'evaair.com':'EVA Air', 'singaporeair.com':'Singapore Airlines', 'jal.co.jp':'Japan Airlines',
    'ana.co.jp':'ANA', 'koreanair.com':'Korean Air', 'flyasiana.com':'Asiana Airlines',
    'thaiairways.com':'Thai Airways', 'airasia.com':'AirAsia', 'vietjetair.com':'Vietjet Air',
    'vietnamairlines.com':'Vietnam Airlines', 'airindia.com':'Air India', 'goindigo.in':'IndiGo',
    'malaysiaairlines.com':'Malaysia Airlines', 'qantas.com':'Qantas', 'jetstar.com':'Jetstar',
    'united.com':'United Airlines', 'aa.com':'American Airlines', 'delta.com':'Delta Air Lines',
    'southwest.com':'Southwest Airlines', 'jetblue.com':'JetBlue', 'aircanada.com':'Air Canada',
    'westjet.com':'WestJet', 'latam.com':'LATAM Airlines', 'avianca.com':'Avianca',
    'rzd.ru':'РЖД', 'aeroexpress.ru':'Аэроэкспресс', 'central-ppk.ru':'ЦППК',
    'pass.rw.by':'Белорусская железная дорога', 'bilet.railways.kz':'Казахстанские железные дороги',
    'belgiantrain.be':'SNCB', 'eurostar.com':'Eurostar', 'sncf-connect.com':'SNCF Connect',
    'ouigo.com':'OUIGO', 'bahn.de':'Deutsche Bahn', 'oebb.at':'ÖBB', 'trenitalia.com':'Trenitalia',
    'italotreno.it':'Italo', 'renfe.com':'Renfe', 'iryo.eu':'iryo', 'sbb.ch':'SBB',
    'ns.nl':'NS', 'cd.cz':'České dráhy', 'intercity.pl':'PKP Intercity', 'trainline.com':'Trainline',
    'raileurope.com':'Rail Europe', 'nationalrail.co.uk':'National Rail', 'avantiwestcoast.co.uk':'Avanti West Coast',
    'lner.co.uk':'LNER', 'vr.fi':'VR', 'sj.se':'SJ', 'amtrak.com':'Amtrak', 'viarail.ca':'VIA Rail',
    'irctc.co.in':'IRCTC', 'jr-central.co.jp':'JR Central', 'jreast.co.jp':'JR East', 'smart-ex.jp':'SmartEX',
    'flixbus.com':'FlixBus', 'blablabus.com':'BlaBlaBus', 'luxexpress.eu':'Lux Express', 'ecolines.net':'Ecolines',
    'busfor.ru':'Busfor', 'unitiki.com':'Unitiki', 'avtovokzaly.ru':'Автовокзалы.ру', 'avibus.ru':'Авибус',
    'bus.tutu.ru':'Туту', 'busbud.com':'Busbud', 'alsa.es':'ALSA', 'nationalexpress.com':'National Express',
    'greyhound.com':'Greyhound', 'megabus.com':'Megabus', 'redbus.in':'redBus',
    'ostrovok.ru':'Островок', 'booking.com':'Booking.com', 'travelline-mail.com':'TravelLine',
    'sutochno.ru':'Суточно.ру', 'bronevik.com':'Bronevik', 'airbnb.com':'Airbnb', 'agoda.com':'Agoda',
    'hotels.com':'Hotels.com', 'hostelworld.com':'Hostelworld', 'accor.com':'Accor',
    'marriott.com':'Marriott', 'hilton.com':'Hilton', 'hyatt.com':'Hyatt', 'ihg.com':'IHG',
    'radissonhotels.com':'Radisson Hotels', 'bestwestern.com':'Best Western', 'premierinn.com':'Premier Inn',
    'azimuthotels.com':'Azimut Hotels', 'cosmosgroup.ru':'Cosmos Hotel Group', '101hotels.com':'101Hotels',
    'tvil.ru':'ТВИЛ', 'otello.ru':'Отелло', 'travel.yandex.ru':'Яндекс Путешествия', 'tutu.ru':'Туту',
    'trip.com':'Trip.com', 'onetwotrip.com':'OneTwoTrip', 'kupibilet.ru':'Купибилет',
    'ozon.travel':'Ozon Travel', 'travel.tbank.ru':'Т-Путешествия', 'expedia.com':'Expedia',
    'omio.com':'Omio', 'regiojet.com':'RegioJet', '12go.asia':'12Go', '12go.com':'12Go',
    'blablacar.com':'BlaBlaCar', 'kiwi.com':'Kiwi.com', 'gotogate.com':'Gotogate',
    'tickets.ru':'Tickets.ru', 'biletix.ru':'Biletix', 'aviakassa.com':'Авиакасса',
    'city.travel':'City.Travel', 'level.travel':'Level.Travel',
}
BRANDS = {}
for _host,(_primary,_mode) in _SERVICES.items():
    if _primary in _NAMES:
        _name=_NAMES[_primary]
        if _host=='zenhotels.com':_name='ZenHotels'
        BRANDS[_name]=(BRANDS.get(_name,'')+' '+_host).strip()


# Для каждого кода используем то же название, что и в списке сервисов.
_IATA_HOSTS={
    'SU':'aeroflot.ru','S7':'s7.ru','DP':'pobeda.aero','U6':'uralairlines.ru','5N':'smartavia.ru',
    'UT':'utair.ru','N4':'nordwindairlines.ru','A4':'azimuth.aero','ZF':'azurair.ru','FV':'rossiya-airlines.com',
    'WZ':'flyredwings.com','Y7':'nordstar.ru','R3':'yakutia.aero','D2':'severstal-avia.ru','IO':'iraero.ru',
    '7R':'rusline.aero','YC':'yamalaero.ru','RT':'uvtaero.ru','HZ':'flyaurora.ru','B2':'belavia.by',
    'KC':'airastana.com','HY':'uzairways.com','J2':'azal.az','A9':'georgian-airways.com',
    'TK':'turkishairlines.com','PC':'flypgs.com','VF':'ajet.com','XQ':'sunexpress.com','JU':'airserbia.com',
    'EK':'emirates.com','EY':'etihad.com','FZ':'flydubai.com','QR':'qatarairways.com','G9':'airarabia.com',
    'GF':'gulfair.com','WY':'omanair.com','SV':'saudia.com','MS':'egyptair.com','LY':'elal.com',
    'LH':'lufthansa.com','LX':'swiss.com','OS':'austrian.com','SN':'brusselsairlines.com','AF':'airfrance.com',
    'KL':'klm.com','BA':'britishairways.com','IB':'iberia.com','AZ':'ita-airways.com','TP':'flytap.com',
    'LO':'lot.com','EI':'aerlingus.com','AY':'finnair.com','SK':'flysas.com','FI':'icelandair.com',
    'W6':'wizzair.com','FR':'ryanair.com','U2':'easyjet.com','VY':'vueling.com','EW':'eurowings.com',
    'HV':'transavia.com','DY':'norwegian.com','A3':'aegeanair.com','BT':'airbaltic.com',
    'CA':'airchina.com','MU':'ceair.com','CZ':'csair.com','HU':'hnair.com','CI':'china-airlines.com',
    'CX':'cathaypacific.com','BR':'evaair.com','SQ':'singaporeair.com','JL':'jal.co.jp','NH':'ana.co.jp',
    'KE':'koreanair.com','OZ':'flyasiana.com','TG':'thaiairways.com','AK':'airasia.com','VJ':'vietjetair.com',
    'VN':'vietnamairlines.com','AI':'airindia.com','6E':'goindigo.in','MH':'malaysiaairlines.com',
    'QF':'qantas.com','JQ':'jetstar.com','UA':'united.com','AA':'aa.com','DL':'delta.com',
    'WN':'southwest.com','B6':'jetblue.com','AC':'aircanada.com','WS':'westjet.com','LA':'latam.com','AV':'avianca.com',
}
AIRLINES={code:_NAMES[host] for code,host in _IATA_HOSTS.items()}
_AIR_NAMES={name.casefold():name for name in AIRLINES.values()}
_AIR_NAMES.update({'aeroflot':'Аэрофлот','pobeda':'Победа','ural airlines':'Уральские авиалинии',
                   's7':'S7 Airlines','rossiya airlines':'Россия','азимут':'Азимут',
                   'китайские восточные авиалинии':'China Eastern Airlines','победа':'Победа'})
_FLIGHT_ID=re.compile(r'(?<![\w-])([A-Z][A-Z0-9]|[0-9][A-Z]) ?[-–—]? ?\d{1,4}[A-Z]?(?![\w:/-]|\.\d)')
_AIR_NAME=re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,sorted(_AIR_NAMES,key=len,reverse=True)))+r')(?!\w)',re.I)
_OPERATING=re.compile(r'\b(?:operated by|выполняет|выполняется авиакомпанией|operating carrier)\b',re.I)
_AIR_LABEL=re.compile(r'^(?:перевозчик|авиакомпания|airline|carrier|air carrier|operated by|рейс|flight)\b',re.I)
_RAIL_OPERATORS={
    'фпк':'ФПК','ржд':'РЖД','ru railways':'РЖД','russian railways':'РЖД','china railway':'China Railway',
    'china railways':'China Railway','jr east':'JR East','jr central':'JR Central','jr west':'JR West',
    'eurostar':'Eurostar','sncf':'SNCF','sncb':'SNCB','nmbs':'SNCB',
    'trenitalia':'Trenitalia','lner':'LNER','deutsche bahn':'Deutsche Bahn',
    'avanti west coast':'Avanti West Coast','great western railway':'Great Western Railway',
    'thameslink':'Thameslink','renfe':'Renfe','amtrak':'Amtrak','аэроэкспресс':'Аэроэкспресс',
}
_RAIL_LABEL=re.compile(r'\b(?:перевозчик|железнодорожный оператор|operated by|rail operator|operator|carrier)\b'
                       r'[: \n«"]*(?:(?:ао|оао|ооо) [«"]?)?('+'|'.join(map(re.escape,_RAIL_OPERATORS))+r')\b',re.I)


def _unique(values):
    return next(iter(values)) if len(values)==1 else ''


def _airline(event,row,text):
    from .airport_codes import AIRFIELDS
    from .international import airports, personal_field, skip_line
    legs=row.get('_air_segments')
    codes=set()
    if isinstance(legs,list):
        for leg in legs[:24]:
            if not isinstance(leg,(list,tuple)) or len(leg)!=7 or not all(isinstance(s,str) for s in leg):continue
            a,b,day,_,time,_,code=leg
            if (AIRFIELDS.get(a),AIRFIELDS.get(b),day,time)==tuple(event.get(k) for k in ('origin','city','date','time')) and code in AIRLINES:
                codes.add(AIRLINES[code])
    if codes:return _unique(codes)
    operators=set()
    aligned=set()
    lines=text.splitlines()[:240]
    for i,line in enumerate(lines):
        if len(line)>360 or personal_field(line) or skip_line(line) or re.search(r'номер заказа|PNR|reference|booking id',line,re.I):
            continue
        names={AIRLINES[m[1]] for m in _FLIGHT_ID.finditer(line) if m[1] in AIRLINES}
        if operating:=_OPERATING.search(line):
            operators.update(_AIR_NAMES[m[0].casefold()] for m in _AIR_NAME.finditer(line[operating.end():]))
        elif _AIR_LABEL.search(line) or line.casefold() in _AIR_NAMES or i and _AIR_LABEL.match(lines[i-1]):
            names.update(_AIR_NAMES[m[0].casefold()] for m in _AIR_NAME.finditer(line))
        if not names:continue
        codes.update(names)
        route=airports(line)
        if not route and i+3<len(lines):
            route=airports(' '.join(lines[i+1:i+4]))
        if route==[event.get('origin'),event.get('city')]:aligned.update(names)
    if operators and len(codes)<=1:return _unique(operators)
    if aligned:return _unique(aligned)
    return _unique(codes)


def travel_provider(event,row,vendor):
    """Строго справочное название. Не переносим произвольный текст из поля отправителя."""
    mode=event.get('kind')
    if mode=='hotel':
        if vendor in ('emails.tbank.ru','emails.tinkoff.ru'):return 'Т-Путешествия'
        if vendor=='avito.ru' or vendor.endswith('.avito.ru'):return 'Авито'
        return _NAMES.get(vendor,'') if vendor in DOMAINS['hotel']+DOMAINS[''] else ''
    text=row.get('subject','')[:512]+'\n'+row.get('text','')[:30000]
    if mode=='flight':
        airline=_airline(event,row,text)
        if airline:return airline
        return _NAMES.get(vendor,'') if vendor in DOMAINS['flight'] else ''
    if mode=='train':
        names={_RAIL_OPERATORS[m[1].casefold()] for m in _RAIL_LABEL.finditer(text)}
        if names:return _unique(names)
        if vendor in DOMAINS['train'] and vendor not in ('trainline.com','raileurope.com','nationalrail.co.uk','smart-ex.jp'):
            return _NAMES.get(vendor,'')
    return ''
