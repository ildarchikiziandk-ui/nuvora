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
NUMBER = r'(?:\d{1,2}|' + '|'.join(sorted(NUMBERS, key=len, reverse=True)) + r')(?:\s+(?:один|два|три|четыре|пять|шесть|семь|восемь|девять))?'
AGE = re.compile(r'(?<!\w)(?:мне\s+(?:сегодня\s+)?(?:исполнилось\s+)?|сегодня\s+мне\s+(?:исполнилось\s+)?|i\s+am\s+)(' + NUMBER + r')\s*(?:лет|год(?:а)?|years?\s+old)(?=$|[\s.,!;?])', re.I)
BIRTH = re.compile(r'(?<!\w)(?:я\s+родил(?:ся|ась)\s+в|i\s+was\s+born\s+in)\s+(19\d{2}|20\d{2})(?:\s+году)?\b', re.I)
BIRTHDAY = re.compile(r'(?<!\w)(?:отмечаю|праздную)\s+(?:сво[ейё]\s+)?(' + NUMBER + r')[-\s]*летие\b', re.I)
TURNED = re.compile(r'(?<!\w)мне\s+(?:сегодня\s+)?исполнилось\s+(' + NUMBER + r')(?=$|[\s.,!;?])', re.I)
CONTEXT = re.compile(r'\b(?:шутк\w*|шучу|пранк\w*|мем\w*|цитат\w*|персонаж\w*|ролев\w*|сценари\w*|спектакл\w*|опыта|стаж\w*|jok\w*|roleplay|play|quoted|fiction)\b', re.I)
REPORTED = re.compile(r'\b(?:сказал\w*|написал\w*|говорил\w*|спросил\w*|вспоминал\w*|said|says|wrote|asked)\b', re.I)
QUOTED = re.compile(r'«[^»]*»|“[^”]*”|"[^"\n]*"|`[^`]*`|(?:^|\n)\s*>[^\n]*')


def canonical(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text or '') if unicodedata.category(c) != 'Cf')


def number(value):
    if value.isdigit():
        return int(value)
    return sum(NUMBERS.get(w, 0) for w in value.lower().split())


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
        for regex, kind in ((AGE, 'age'), (BIRTHDAY, 'birthday'), (TURNED, 'age'), (BIRTH, 'birth_year')):
            for match in regex.finditer(sentence):
                before = sentence[:match.start()].lower()
                # Сообщение о третьем лице/прошлом или условная конструкция — недостаточно данных.
                if re.search(r'\b(?:он|она|ему|ей|брат\w*|сестр\w*|раньше|тогда|когда|если|would|when|if)\b', before):
                    continue
                if kind == 'birth_year':
                    year = int(match.group(1))
                    low, high = day.year - year - 1, day.year - year
                else:
                    low = high = number(match.group(1))
                if not 1 <= low <= high <= 120:
                    continue
                evidence = _evidence(kind, low, high, match.group(), day)
                if not any(e['lower'] == low and e['upper'] == high and e['kind'] == kind for e in results):
                    results.append(evidence)
    return results[:4]


def current_range(evidence, today):
    """Сдвигаем диапазон по возможным датам рождения; точность до календарного дня."""
    day = date.fromisoformat(evidence['date'])
    if day > today:
        return None
    youngest_birth = _shift_year(day, -int(evidence['lower']))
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
            unique.setdefault(item['fingerprint'], (item, age_range, 2 ** (-delta / 14)))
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
    return {'semantic_uncertain': uncertain, 'band': 'conflicting' if conflict else 'below_threshold' if young else 'at_or_above' if older else 'unknown',
            'priority': priority, 'calibrated': False, 'evidence_count': len(values),
            'independent_days': independent_days, 'contradictory': inconsistent,
            'age_min': min((r[0] for r in ranges), default=None),
            'age_max': max((r[1] for r in ranges), default=None), 'verified': False}
