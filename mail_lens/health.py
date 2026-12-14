"""Изолированное расписание и указатель документов без извлечения диагнозов."""
from __future__ import annotations

import re
from datetime import datetime
from .intake import key

_MEDICAL_HOSTS = re.compile(
    r'@(?:[\w-]+\.)*(?:genotek\.ru|invitro\.ru|gemotest\.ru|kdl\.ru|helix\.ru|cmd-online\.ru|citilab\.ru|'
    r'labquest\.ru|dnkom\.ru|emias\.info|emias\.mos\.ru|medsi\.ru|medswiss\.ru|scandinavia\.ru|'
    r'smclinic\.ru|medicina\.ru|gorzdrav\.spb\.ru|doctu\.ru|prodoctorov\.ru|sberhealth\.ru|docdoc\.ru|'
    r'apteka\.ru|eapteka\.ru|zdravcity\.ru|gorzdrav\.org|rigla\.ru|asna\.ru|366\.ru)(?=$|[\s>])',re.I)

_CLINIC = re.compile(
    r'\b(?:генотек|genotek)\b|инвитро|инвитр[oa]|гемотест|хеликс|хел[иі]кс|ситилаб|клиник[аиуеой]|медицинск|'
    r'поликлиник|лаборатор[иья]|аптек[аиу]|рецепт врача|стационар|диспансер|медкарт|'
    r'результат[а-яё]* (?:ваших )?(?:анализ|исследован|обследован|тестирован)|пациент|'
    r'\b(?:врач[а-я]*|стоматолог[а-я]*|анализы|узи|мрт|экг|рентген|дмс|омс|диагноз|эпикриз)\b|'
    r'\b(?:кт|онколог\w*|кардиолог\w*|уролог\w*|гинеколог\w*|терапевт\w*|психиатр\w*|вакцинаци\w*|'
    r'эндокринолог\w*|невролог\w*|дерматолог\w*|педиатр\w*|офтальмолог\w*|хирург\w*|гастроэнтеролог\w*)\b|'
    r'invitro|gemotest|helix\.ru|cmd-online|emias|medsi|citilab|kdl\.ru|clinic|hospital|patient|medical|lab results|healthcare',re.I)
_STUDY = re.compile(r'(?:дата (?:проведения |забора |сдачи )?(?:анализ[аов]*|исследования|материала|пробы|при[её]ма)|'
                    r'дата и время|записаны на|при[её]м состоится|время при[её]ма)\s*[:—-]?\s*'
                    r'(\d{1,2}[./]\d{1,2}[./]\d{4}|\d{4}-\d{2}-\d{2})', re.I)
_KINDS = (
    (r'анализ|лаборатор|результаты готовы|lab result', 'Анализы'),
    (r'мрт|\bкт\b|рентген|узи|экг|исследован', 'Исследование'),
    (r'запис[ьи]|при[её]м|визит|appointment', 'Приём'),
    (r'выписка|заключение|эпикриз', 'Заключение'),
    (r'рецепт|аптек', 'Аптека'),
    (r'полис|дмс|омс', 'Страхование'),
)


def is_health(row: dict) -> bool:
    return bool(_MEDICAL_HOSTS.search(row.get('sender','')) or
                _CLINIC.search(' '.join(row.get(k,'') for k in ('sender','subject','text'))))


def index(rows: list[dict]) -> list[dict]:
    documents = []
    for row in rows:
        words = row['subject'] + '\n' + row['text']
        kind = next((title for pat,title in _KINDS if re.search(pat,words,re.I)), 'Другой документ')
        match = _STUDY.search(words)
        when = ''
        if match:
            value = match[1].replace('/', '.')
            try:
                when = datetime.strptime(value, '%Y-%m-%d' if '-' in value else '%d.%m.%Y').date().isoformat()
            except ValueError:
                pass
        status = 'cancelled' if re.search(r'(?:при[её]м|запись).{0,14}отмен[её]|отмен[её]н[аы]? (?:при[её]м|запись)',words,re.I) else 'review'
        documents.append(dict(id=key('document',row['id']),date=when,received=row['date'],title=kind,
                              attachment='[вложение]' in row['subject'],sources=[row['id']],status=status))
    return sorted(documents,key=lambda x:x['date'] or x['received'],reverse=True)
