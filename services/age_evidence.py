"""Контекстные свидетельства и временные диапазоны, не определение истинного возраста.

Оценка приоритета — эвристика, не вероятность. Манера письма, интересы и время
активности не служат прокси возраста. Источник фактов — только утверждения автора.
"""
import hashlib
import re
import unicodedata
from datetime import date, timedelta

NUMBERS = dict(zip(('один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать').split(), range(1, 20)))
NUMBERS.update({'двадцать': 20, 'тридцать': 30, 'сорок': 40, 'пятьдесят': 50, 'шестьдесят': 60, 'семьдесят': 70, 'восемьдесят': 80, 'девяносто': 90})
EN_NUMBERS = dict(zip('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), range(1,20)))
EN_NUMBERS.update(dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(),range(20,100,10))))
NUMBER = r'(?:\d{1,2}|' + '|'.join(sorted(NUMBERS, key=len, reverse=True)) + r')(?:\s+(?:один|два|три|четыре|пять|шесть|семь|восемь|девять))?'
EN_NUMBER = r'(?:\d{1,2}|'+ '|'.join(sorted(EN_NUMBERS,key=len,reverse=True))+r')(?:[-\s]+(?:one|two|three|four|five|six|seven|eight|nine))?'
FILLER = r'(?:(?:уже|всего|только|сейчас|лишь)\s+)*'
EN_FILLER = r'(?:(?:only|just|already)\s+)*'
YEAR = r'(19\d{2}|20\d{2})'
EN_AGE = re.compile(r"(?<!\w)i(?:\s+am|['’]m)\s+"+EN_FILLER+r'('+EN_NUMBER+r")\s+years?\s+old\b", re.I)
EN_IM_AGE = re.compile(r"(?<!\w)im\s+"+EN_FILLER+r'('+EN_NUMBER+r')\s+years?\s+old\b', re.I)
EN_MY_AGE = re.compile(r"(?<!\w)my\s+age\s+is\s+"+EN_FILLER+r'('+EN_NUMBER+r')(?:\s+years?\s+old)?(?=$|[\s.,!;?])', re.I)
EN_JUST_TURNED = re.compile(r'(?<!\w)i\s+just\s+turned\s+('+EN_NUMBER+r')(?=$|[\s.,!;?])', re.I)
EN_BIRTHDAY = re.compile(r'(?<!\w)i\s+turned\s+('+EN_NUMBER+r')(?:\s+years?\s+old)?\s+today\b',re.I)
EN_BIRTHDAY_PREFIX = re.compile(r'(?<!\w)today\s+i\s+turned\s+('+EN_NUMBER+r')(?:\s+years?\s+old)?\b',re.I)
BARE_AGE = re.compile(r"^\s*(?:мне|i(?:\s+am|['’]m))\s+"+FILLER+r"(\d{1,2})[.!]?\s*$", re.I)
BORN_SELF = re.compile(r'(?<!\w)я\s+(19\d{2}|20\d{2})\s*(?:года?\s+рождения|г\.?\s*р\.?)(?=$|[\s.,!?])',re.I)

AGE = re.compile(r'(?<!\w)(?:мне\s+(?:сегодня\s+)?'+FILLER+r'(?:исполнилось\s+)?|сегодня\s+мне\s+(?:исполнилось\s+)?'+FILLER+r'|i\s+am\s+'+EN_FILLER+r')(' + NUMBER + r')\s*(?:лет|год(?:а)?|years?\s+old)(?=$|[\s.,!;?])', re.I)
INVERTED_AGE = re.compile(r'^\s*'+FILLER+r'(' + NUMBER + r')\s+(?:лет|года?)\s+мне\s*[.!]?\s*$', re.I)
BIRTH = re.compile(r'(?<!\w)(?:я\s+родил(?:ся|ась)\s+в|i\s+was\s+born\s+in)\s+'+YEAR+r'(?:\s+году)?\b', re.I)
BIRTH_INVERTED = re.compile(r'(?<!\w)я\s+(?:в\s+)?'+YEAR+r'\s*(?:году|г\.?)?\s+родил(?:ся|ась)\b', re.I)
BIRTH_YEAR_PHRASE = re.compile(r'^\s*(?:мой\s+)?год\s+рождения\s*[:\-–—]?\s*'+YEAR+r'\s*(?:года?)?\s*[.!]?\s*$', re.I)
BIRTHDAY = re.compile(r'(?<!\w)(?:отмечаю|праздную)\s+(?:сво[ейё]\s+)?(' + NUMBER + r')[-\s]*летие\b', re.I)
TURNED = re.compile(r'(?<!\w)мне\s+(?:сегодня\s+)?'+FILLER+r'исполнилось\s+'+FILLER+r'(' + NUMBER + r')(?=$|[\s.,!;?])', re.I)
CONTEXT = re.compile(r'\b(?:шутк\w*|шучу|пранк\w*|мем\w*|цитат\w*|персонаж\w*|ролев\w*|сценари\w*|спектакл\w*|опыта|стаж\w*|jok\w*|roleplay|play|quoted|fiction)\b', re.I)
REPORTED = re.compile(r'\b(?:сказал\w*|написал\w*|говорил\w*|спросил\w*|вспоминал\w*|said|says|wrote|asked)\b', re.I)
QUOTED = re.compile(r'«[^»]*»|“[^”]*”|"[^"\n]*"|`[^`]*`|(?:^|\n)\s*>[^\n]*')


def canonical(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text or '') if unicodedata.category(c) != 'Cf')


def number(value):
    if value.isdigit():
        return int(value)
    return sum(NUMBERS.get(w, EN_NUMBERS.get(w,0)) for w in re.split(r'[\s-]+',value.lower()))


def _shift_year(day, years):
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def _age(born, day):
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def _evidence(kind, low, high, sentence, day):
    fingerprint = hashlib.sha256(re.sub(r'\W+', '', canonical(sentence).casefold()).encode()).hexdigest()
    return {'kind': kind, 'lower': low, 'upper': high, 'date': day.isoformat(), 'fingerprint': fingerprint}


def extract(text, day):
    text = canonical(text)[:6000]
    # Сохраняем границы предложений при удалении цитат; цитаты не приписываем автору.
    clean = QUOTED.sub(lambda m: ' ' * len(m.group()), text)
    results = []
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', clean):
        if CONTEXT.search(sentence) or REPORTED.search(sentence) or '?' in sentence:
            continue
        for regex, kind in ((AGE, 'age'), (EN_AGE, 'age'), (EN_IM_AGE, 'age'), (EN_MY_AGE, 'age'), (EN_JUST_TURNED, 'age'), (EN_BIRTHDAY, 'birthday_exact'), (EN_BIRTHDAY_PREFIX, 'birthday_exact'), (BARE_AGE, 'age'), (INVERTED_AGE, 'age'), (BIRTHDAY, 'birthday'), (TURNED, 'age'), (BIRTH, 'birth_year'), (BIRTH_INVERTED, 'birth_year'), (BIRTH_YEAR_PHRASE, 'birth_year'), (BORN_SELF, 'birth_year')):
            for match in regex.finditer(sentence):
                before = sentence[:match.start()].lower()
                # Сообщение о третьем лице/прошлом или условная конструкция — недостаточно данных.
                if re.search(r'\b(?:он|она|ему|ей|брат\w*|сестр\w*|раньше|тогда|когда|если|would|when|if)\b', before):
                    continue
                if re.search(r'(?:^|\s)не\s*$',before) or re.search(r'\b(?:представь|допустим|пусть|якобы)\b',before):
                    continue
                if re.search(r'\b(?:в|in)\s+(?:19|20)\d{2}\s*(?:году|г\.|,)?\s*$',before):
                    continue
                after=sentence[match.end():].lower()
                if re.match(r'[\s,—–-]*(?:(?:это\s+)?(?:неправда|неверно|not true)|будет|исполнится|было|назад|в\s+прошлом|last\s+(?:year|month)|(?:в|in)\s+(?:19|20)\d{2})\b',after) or re.search(r'\b(?:завтра|скоро|через|вчера|в прошлом|last year|tomorrow)\b',before):
                    continue
                actual_kind=kind
                explicit_today=('сегодня' in match.group().lower() or re.search(r'\bсегодня\s*$',before) or re.match(r'\s+сегодня\b',after))
                if kind in ('age','birthday') and explicit_today and ('исполнилось' in match.group().lower() or kind=='birthday'):
                    actual_kind='birthday_exact'
                if kind == 'birth_year':
                    year = int(match.group(1))
                    low, high = _age(date(year,12,31),day), _age(date(year,1,1),day)
                else:
                    low = high = number(match.group(1))
                if not 1 <= low <= high <= 120:
                    continue
                evidence = _evidence(actual_kind, low, high, match.group(), day)
                if not any(e['lower'] == low and e['upper'] == high and e['kind'] == actual_kind for e in results):
                    results.append(evidence)
    return results[:8]


def current_range(evidence, today):
    """Сдвигаем диапазон по возможным датам рождения; точность до календарного дня."""
    day = date.fromisoformat(evidence['date'])
    if day > today:
        return None
    low,high=int(evidence['lower']),int(evidence['upper'])
    if not 1<=low<=high<=120:
        return None
    if evidence.get('kind')=='birth_year':
        year=day.year-high
        return _age(date(year,12,31),today),_age(date(year,1,1),today)
    if evidence.get('kind')=='birthday_exact' and low==high:
        age=_age(_shift_year(day,-low),today)
        return age,age
    youngest_birth = _shift_year(day, -low)
    oldest_birth = _shift_year(day, -int(evidence['upper']) - 1) + timedelta(days=1)
    return _age(youngest_birth, today), _age(oldest_birth, today)


def aggregate(evidences, threshold, today):
    unique = {}
    for item in evidences:
        try:
            age_range = current_range(item, today)
            delta = (today - date.fromisoformat(item['date'])).days
            if not age_range or delta > 30:
                continue
            fingerprint=item['fingerprint']
            previous=unique.get(fingerprint)
            if previous is None or item['date']>previous[0]['date']:
                unique[fingerprint]=(item,age_range,2 ** (-delta/14))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    values = list(unique.values())
    young = [(e, r, w) for e, r, w in values if r[1] < threshold]
    older = [(e, r, w) for e, r, w in values if r[0] >= threshold]
    conflict = bool(young and older)
    ranges = [r for _, r, _ in values]
    inconsistent = bool(ranges and max(r[0] for r in ranges) > min(r[1] for r in ranges))
    # Повтор той же фразы и публикации одного дня не создают независимых подтверждений.
    independent_days = len({e['date'] for e, _, _ in young})
    kinds = len({e['kind'] for e, _, _ in young})
    strength = max((w for _, _, w in young), default=0)
    priority = round(min(90, 40 * strength + 15 * max(0, independent_days - 1) + 10 * max(0, kinds - 1)))
    if conflict or inconsistent:
        priority = min(priority, 30)
    uncertain = any(e.get('semantic_context') in ('joke', 'quoted', 'uncertain') for e, _, _ in values)
    if uncertain:
        priority = min(priority, 20)
    intersection=(max((r[0] for r in ranges),default=None),min((r[1] for r in ranges),default=None))
    status='unknown' if not values else 'uncertain' if uncertain else 'conflicting' if inconsistent else 'supported'
    estimated_min,estimated_max=intersection if status=='supported' else (None,None)
    all_days=len({e['date'] for e,_,_ in values})
    all_methods=sorted({e.get('kind','age') for e,_,_ in values})
    confidence='none' if status!='supported' else 'moderate' if all_days>=2 and len(all_methods)>=2 else 'limited'
    return {'estimate_status':status,'estimated_min':estimated_min,'estimated_max':estimated_max,
            'estimated_age':estimated_min if estimated_min==estimated_max else None,
            'confidence':confidence,'support_days':all_days,'methods':all_methods,
            'semantic_uncertain': uncertain, 'band': 'conflicting' if conflict else 'below_threshold' if young else 'at_or_above' if older else 'unknown',
            'priority': priority, 'calibrated': False, 'evidence_count': len(values),
            'independent_days': independent_days, 'contradictory': inconsistent,
            'age_min': min((r[0] for r in ranges), default=None),
            'age_max': max((r[1] for r in ranges), default=None), 'verified': False}
