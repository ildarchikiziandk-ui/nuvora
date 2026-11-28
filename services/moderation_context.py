"""Проверяемые категории риска; значения — приоритеты правил, не вероятности."""
import hashlib
import re
from urllib.parse import urlsplit

from services.age_evidence import canonical, QUOTED

VERSION = 'context-v2'
THREAT = re.compile(r'\b(?:я\s+(?:тебя|вас)\s+(?:убью|зарежу|изобью)|я\s+(?:убью|зарежу|изобью)\s+(?:тебя|вас)|i\s+will\s+kill\s+you)\b', re.I)
PHISH = re.compile(r'\b(?:пришли|отправь|скинь|сообщи)\w*\s+(?:мне\s+)?(?:код\s+(?:из\s+)?(?:смс|sms)|пароль|резервн\w*\s+код)', re.I)
RETURN = re.compile(r'(?:гарантирован\w*\s+(?:доход|прибыл)|без\s+риска|удво[ию]\w*\s+(?:деньги|вклад)|100\s*%\s+(?:доход|прибыл))', re.I)
PAY = re.compile(r'\b(?:переведи|отправь|внеси|пополни|вложи)\w*\b', re.I)
CONTEXT = re.compile(r'\b(?:не\s+(?:присылай|отправляй|сообщай)|никогда\s+не|мошенник\w*|фишинг\w*|пример\w*|цитат\w*|персонаж\w*|сцен\w*|игр[аеу]\w*|в\s+шутку)\b', re.I)
URL = re.compile(r'https?://[^\s<>"\u00ab\u00bb]+', re.I)


def digest(text):
    return hashlib.sha256((text or '').encode()).hexdigest()


def fingerprint(text):
    t = re.sub(r'\s+', ' ', canonical(text).casefold()).strip()
    return digest(t)


def analyse(text):
    text = canonical(text)[:6000]
    findings = []
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', text):
        quoted = QUOTED.search(sentence)
        contextual = bool(quoted or CONTEXT.search(sentence))
        plain = QUOTED.sub('', sentence)
        for regex, category, score, reason in (
            (THREAT, 'threat', .98, 'Прямая угроза собеседнику'),
            (PHISH, 'scam', .94, 'Просьба передать пароль или код входа'),
        ):
            match = regex.search(plain)
            if match:
                findings.append({'category': category, 'score': .65 if contextual else score,
                                 'reason': reason, 'contextual': contextual,
                                 'start': match.start(), 'end': match.end()})
        if RETURN.search(plain) and PAY.search(plain):
            findings.append({'category': 'scam', 'score': .65 if contextual else .96,
                             'reason': 'Обещание гарантированного дохода вместе с просьбой перевода',
                             'contextual': contextual})
    for match in URL.finditer(text):
        try:
            parsed = urlsplit(match.group())
            host = parsed.hostname or ''
            suspicious = bool(parsed.username or host.startswith('xn--') or '.xn--' in host)
        except ValueError:
            suspicious = True
        if suspicious:
            findings.append({'category': 'suspicious_link', 'score': .72,
                             'reason': 'Адрес со скрытым хостом или международным доменным кодированием: проверить вручную',
                             'contextual': True})
    return findings[:8]


def behaviour(db, kind, obj, author, text):
    """Только собственные публичные публикации автора за 10 минут, не приватная переписка."""
    from datetime import datetime, timedelta
    import models
    from services import social
    if kind not in ('post', 'comment') or len(text.strip()) < 15:
        return []
    if kind == 'post' and (obj.visibility != 'all' or not obj.is_published or obj.scheduled_at or obj.is_archived):
        return []
    if kind == 'comment' and not social.can_view_post(db, None, db.get(models.Post, obj.post_id)):
        return []
    model = models.Post if kind == 'post' else models.Comment
    now = datetime.utcnow()
    rows = db.query(model).filter(model.user_id == author.id, model.id != obj.id,
                                  model.created_at >= now - timedelta(minutes=10))
    if kind == 'post':
        rows = rows.filter(model.is_published == True, model.visibility == 'all', model.is_archived == False)
    rows = rows.order_by(model.created_at.desc()).limit(30).all()
    if kind == 'comment':
        rows = [row for row in rows if social.can_view_post(db, None, db.get(models.Post, row.post_id))]
    target = fingerprint(text)
    duplicates = sum(fingerprint(row.content) == target for row in rows)
    burst = sum(row.created_at >= now - timedelta(seconds=60) for row in rows)
    result = []
    if duplicates >= 2:
        result.append({'category': 'repeat_spam', 'score': .95 if duplicates >= 4 else .8,
                       'reason': f'Одинаковый собственный текст за 10 минут: {duplicates + 1} публикаций', 'contextual': False})
    if burst >= 8:
        result.append({'category': 'burst', 'score': .75, 'reason': 'Серия публикаций за минуту: проверить спам', 'contextual': True})
    return result
