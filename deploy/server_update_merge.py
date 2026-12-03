"""Точечное объединение известных серверных правок 2026-11; неизвестные конфликты запрещены."""
import ast
import re

CONFLICT = re.compile(r'^<<<<<<< [^\n]+\n(.*?)^\|\|\|\|\|\|\| [^\n]+\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]+\n?', re.M | re.S)
FILES = {'routers/auth_routes.py': 11, 'routers/admin.py': 1, 'routers/misc.py': 1,
         'templates/register.html': 1, 'templates/signup_finish.html': 1, 'templates/terms.html': 1}


def require(value, message='Неожиданный конфликт: нужно проверить изменения вручную.'):
    if not value:
        raise ValueError(message)


def auth_block(ours, base, theirs):
    if 'from services import jurisdictions,' in ours:
        require('age_assurance as ages' in theirs)
        return ours.replace('import jurisdictions,', 'import age_assurance as ages, jurisdictions,', 1)
    if 'country: str = Form' in ours and 'db: Session' in ours:
        require('birth_date: str = Form' in theirs)
        return ours.replace('db: Session = Depends(get_db)', 'birth_date: str = Form(""), db: Session = Depends(get_db)', 1)
    if 'form = {"username":' in ours:
        require('"birth_date": birth_date' in theirs)
        return ours.replace('"full_name": name,', '"full_name": name, "birth_date": birth_date,', 1)
    if 'pd_consent_version=jurisdictions.version(country)' in ours:
        require('private_birth_date=parsed_birth_date' in theirs and ours.rstrip().endswith(')'))
        return ours.rstrip()[:-1] + ',\n                       private_birth_date=parsed_birth_date, age_policy_version=ages.POLICY_VERSION)\n'
    if 'avatar=await _yandex_avatar(yu)' in ours:
        require('age_policy_version=ages.POLICY_VERSION' in theirs)
        return ours.replace('legal_country=country,', 'legal_country=country, age_policy_version=ages.POLICY_VERSION,', 1)
    if 'return render' in ours and '"signup_finish.html"' in ours:
        require('birth_date=' in theirs and '**jurisdictions.form_context(' in ours)
        value = 'birth_date' if 'error=msg' in ours else 'user.private_birth_date or ""'
        return ours.replace('**jurisdictions.form_context(', f'birth_date={value}, **jurisdictions.form_context(', 1)
    if 'Регистрация доступна' in ours:
        require('    try:\n' in theirs and 'ages.parse_birth_date(birth_date)' in theirs)
        extra = theirs[theirs.index('    try:\n'):].split('    if not public:\n', 1)[0]
        return ours + extra
    if '    if not agree:\n' in ours:
        require('jurisdictions.validate(country, legal_version)' in ours and not theirs.strip())
        return ours
    raise ValueError('Неизвестный конфликт регистрации; рабочий сайт не изменён.')


def block(name, ours, base, theirs):
    if name == 'routers/auth_routes.py':
        return auth_block(ours, base, theirs)
    if name == 'routers/admin.py':
        require('legal_processors=' in ours and 'ai_details=ai_details' in theirs)
        return ''.join(line for line in ours.splitlines(keepends=True) if not line.lstrip().startswith('ai_flags=')) + theirs
    if name == 'routers/misc.py':
        require('"/consent/transfer"' in ours and 'must-revalidate' in theirs)
        return theirs + ours.split('\n', 1)[1]
    if name in ('templates/register.html', 'templates/signup_finish.html'):
        require(ours.strip() == '{% include "legal/registration_consents.html" %}' and 'partials/registration_age.html' in theirs)
        return '  {% include "partials/registration_age.html" %}\n' + ours
    require(name == 'templates/terms.html' and not base.strip() and 'operator.name' in ours and 'ui_lang()' in theirs)
    return ours + theirs


def resolve(name, source):
    require(name in FILES and len(list(CONFLICT.finditer(source))) == FILES[name], f'Неожиданное число конфликтов: {name}')
    result = CONFLICT.sub(lambda m: block(name, *m.groups()), source)
    if name == 'routers/auth_routes.py':
        require(result.count('ages.parse_birth_date(birth_date)') == 2)
        result = result.replace('ages.parse_birth_date(birth_date)', '_registration_birth_date(birth_date, country)')
        require('_registration_birth_date(value, country)' not in result and result.count('router = APIRouter()') == 1)
        helper = '''
def _registration_birth_date(value, country):
    value = ages.parse_birth_date(value)
    minimum = max(int(config.MIN_AGE), int(jurisdictions.COUNTRIES.get(country, {}).get("age", config.MIN_AGE)))
    if ages.age_on(datetime.fromisoformat(value).date(), ages.utc_today()) < minimum:
        raise ValueError(f"Регистрация доступна с {minimum} лет.")
    return value

'''
        result = result.replace('router = APIRouter()', helper + 'router = APIRouter()', 1)
        anchor = '    user.pd_consent_at, user.pd_consent_version, user.age_confirmed = datetime.utcnow(), legal.CONSENT_VERSION, True'
        require(result.count(anchor) == 1)
        result = result.replace(anchor, '    if username:\n        user.username = username\n    user.private_birth_date = parsed_birth_date\n    user.age_policy_version = ages.POLICY_VERSION\n' + anchor, 1)
    require(not re.search(r'^(<<<<<<< |\|\|\|\|\|\|\| |=======\s*$|>>>>>>> )', result, re.M))
    if name.endswith('.py'):
        ast.parse(result, filename=name)
    return result
