"""Игры 3.0: «Словечко» (слово дня из 5 букв за 6 попыток), 2048 с таблицей рекордов и «Игры без интернета».

«Игры без интернета» (/games/offline) целиком работают в браузере: каждая игра — файл static/packs/v3/offline/<id>.js,
общий каркас — offline/core.js. Сервер только отдаёт страницу и словари; сервис-воркер кладёт всё это в кэш заранее.
Игра по локальной сети (Wi‑Fi без интернета) браузеру недоступна — он не умеет искать устройства рядом; для неё нужна
нативная часть Android-приложения (поиск через NSD/Wi‑Fi Direct и мост в WebView). Пока есть бот и игра вдвоём на одном телефоне.
"""
import json
import zlib
from pathlib import Path
from services import i18n
from datetime import datetime

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

import models
from database import get_db
from deps import current_user, json_error, login_redirect, render
from routers.posts import read_payload
from services import gamification, social

from . import models as m
from .common import router, s, today

# игры без интернета: порядок = порядок карточек на странице (одиночные игры каркас сам ставит в конец)
OFFLINE_GAMES = ("ttt", "c4", "sea", "checkers", "reversi", "dots", "nim", "hang", "rps",
                 "g2048", "mines", "snake", "sudoku", "fifteen", "word")

# Слова дня: обычные существительные из 5 букв (без «ё» — её приравниваем к «е»)
_RAW = """абзац аванс автор акула алмаз альбом ангел арбуз арена атлас афиша багаж бакен балет банан баран барин бархат башня
бегун белка берег бетон билет бизон блеск блюдо бочка бревно бровь брюки бублик буква булка бурав бутон быстро вагон
вафля ведро веник верба весна ветер вечер вилка винт вишня влага вожак вокал волна ворон вывод гамак гараж гвоздь гений
гитара глина globe голос город горох грант гроза груша гусар дверь девиз демон дождь доска дрова дубок дудка дятел
жабра жезл жилет жираф жетон завод загар закат замок запах заяц звезда зебра зелье земля зерно зефир знамя зонтик
игрок икона иголка индюк искра кабан какао камин канал капля карта каток кафель квест кефир кисть класс клоун ключ книга
кобра козёл койка кокос колос комар компас конус копьё кора корма короб космос кость котёл кофта кошка краб кран кровь
крона крыло кубик кукла купол кусок лагерь лампа лапша ласка лебедь лента лесок лиана лидер лимон линза лиса лодка ложка
локон лосось лотос лужа лунка лыжи магия майка манго марка маска масло мачта медаль метро мешок минус мираж модем молот
море мороз мотор мусор мысль мышка навык налог номер норка носок нота обида облако образ океан окрас опера орган оскал
отдых отзыв охота очерк пальма папка парус пасть пауза пачка пенал пепел перец песня петля пилот пирог пицца плащ пляж
повар поезд пояс приз проза птица пудра пульт пупок пушка пьеса радар радио разум ракета рамка рация ребус речка рикша
ринг рожок ролик роман роса рубин рукав рынок рысак рюкзак салат сапог сахар свеча север секта семья сено сетка сироп
скала сказ скрип слива слово сокол сосна спорт стакан стена стиль стол страх струя судно сумка сфера сцена табак талант
танец тапок тарел театр текст тепло тесто тигр толпа топор торт трава тренд труба туман тыква уголь узник улица успех
утюг факел фасад ферма фильм флаг форма фраза фрукт халат хвост хлеб холод хомяк хорда хребет цапля цветок цирк чайка
чашка шапка шарик шахта шифр шишка шкаф школа шорты шторм штрих шутка щенок экран эскиз юрист якорь ягода яхта"""
_ALL = {w.replace("ё", "е") for w in _RAW.split() if all("а" <= ch <= "я" for ch in w.replace("ё", "е"))}
WORDS = sorted(w for w in _ALL if len(w) == 5)
HANG_WORDS = sorted(w for w in _ALL if 4 <= len(w) <= 10)  # бот загадывает их в офлайн-«Виселице»


EN_ALLOWED = frozenset((Path(__file__).resolve().parents[2] / 'static/wordle/wordle-en.txt').read_text().split())
_EN_COMMON = """about above abuse actor acute adapt admit adopt adult after again agent agree ahead alarm album alert alien align alike alive allow alone along alter amber angel anger angle angry apart apple apply apron arena argue arise armor arrow aside asset audio audit avoid awake award aware badly baker basic beach beard beast begin being below bench berry birth black blade blame blank blast blaze bleak blend bless blind block blood bloom blown board boast bonus boost booth bound brain brake brand brave bread break breed brick bride brief bring broad broke brown brush build built buyer cable camel canal candy carry carve catch cause chain chair chalk charm chart chase cheap check cheek cheer chess chest chick chief child chill china choir choke chose civil claim clash class clean clear clerk click cliff climb clock close cloth cloud coach coast color comic coral could count court cover crack craft crane crash crawl crazy cream creek crime crisp cross crowd crown cruel crush curve cycle daily dairy dance doubt dozen draft drama dream dress dried drill drink drive eager early earth eight elder elect elite empty enemy enjoy enter entry equal error essay event every exact exist extra faint fairy faith false fancy fault feast fence ferry fever field fifth fifty fight final first flame flash fleet flesh float flood floor flour fluid focus force forty found frame frank fresh fried front frost fruit funny giant given glass globe glory glove goose grace grade grain grand grant grape graph grasp grass grave great green greet grief grind gross group grown guard guess guest guide guilt habit happy harsh haunt heart heavy hello honey honor horse hotel house human humor ideal image imply index inner input issue ivory joint judge juice knife knock known label labor large laser later laugh layer learn lease least leave legal lemon level light limit linen liver local logic loose lover lower lucky lunch magic major maker march match maybe mayor medal media mercy metal meter might minor mixed model money month moral motor mount mouse mouth movie music naive nasty never newly night noble noise north noted novel nurse occur ocean offer often olive onion opera orbit order other ought outer owner paint panel paper party patch pause peace pearl phase phone photo piano piece pilot pitch place plain plane plant plate point polar pound power press price pride prime print prize proof proud prove queen query quest quick quiet quite quote radio raise rally ranch range rapid ratio reach react ready realm rebel refer relax repay reply reset right rigid rival river roast robot rocky rogue rough round route royal rural saint salad scale scene scent scope score scout screw shade shake shall shame shape share shark sharp sheep sheer sheet shelf shell shift shine shiny shirt shock shoot shore short shout shown sight silly since skill skirt skull slate sleep slice slide slope small smart smell smile smoke snack snake solar solid solve sorry sound south space spare spark speak speed spell spend spent spice spill spine spite split sport spray squad staff stage stain stair stake stale stand stare start state steal steam steel steep steer stick still stock stone stood stool store storm story strip stuck study stuff style sugar suite sunny super sweet swing table taken taste teach teeth thank their theme there thick thief thing think third those three throw thumb tiger tight timer tired title toast today token topic total touch tough tower track trade trail train treat trend trial tribe trick tried troop truck truly trust truth twice twist uncle under union unity until upper upset urban usage usual vague valid value video virus visit vital vivid vocal voice voter waist waste watch water weary weigh weird whale wheat wheel where which while white whole whose width woman women world worry worse worst worth would wound write wrong wrote yacht yield young youth zebra"""
EN_WORDS = sorted(set(_EN_COMMON.split()) & EN_ALLOWED)


def word_language(value=None):
    return value if value in ('ru','en') else 'en' if i18n.current() == 'en' else 'ru'


def word_model(language):
    if language == 'en':
        from packs.zz_chat import EnglishWordGame
        return EnglishWordGame
    return m.WordGame


def keyboard(language):
    return ['qwertyuiop','asdfghjkl','⏎zxcvbnm⌫'] if language == 'en' else ['йцукенгшщзх','фывапролджэ','⏎ячсмитьбю⌫']


def word_of(day, language="ru"):
    words = EN_WORDS if language == "en" else WORDS
    seed = "nuvora-word-" + day + ("-en" if language == "en" else "")
    return words[zlib.crc32(seed.encode()) % len(words)]


def score(guess, answer):
    """Цвета букв как в Wordle: g — на месте, y — есть в слове, n — нет (повторы учитываются честно)."""
    res, left = ["n"] * 5, {}
    for i, (g, a) in enumerate(zip(guess, answer)):
        if g == a:
            res[i] = "g"
        else:
            left[a] = left.get(a, 0) + 1
    for i, g in enumerate(guess):
        if res[i] != "g" and left.get(g):
            res[i], left[g] = "y", left[g] - 1
    return "".join(res)


def _state(row, answer):
    guesses = json.loads(row.guesses or "[]") if row else []
    rows = [{"word": g, "score": score(g, answer)} for g in guesses]
    over = bool(row and (row.solved or len(guesses) >= 6))
    return {"rows": rows, "solved": bool(row and row.solved), "over": over, "answer": answer if over else None}


@router.get("/games")
def games(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    best = db.get(m.Score2048, user.id)
    played = db.query(word_model(word_language())).filter_by(user_id=user.id, day=today(user)).first()
    return render(request, db, "packs/v3/games.html", best2048=best.best if best else 0, word_done=bool(played and (played.solved or len(json.loads(played.guesses)) >= 6)))


@router.get("/games/word")
def word_page(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    language = word_language(request.query_params.get('language'))
    model = word_model(language)
    t = today(user)
    row = db.query(model).filter_by(user_id=user.id, day=t).first()
    wins = db.query(model).filter_by(user_id=user.id, solved=True).count()
    played = db.query(model).filter_by(user_id=user.id).count()
    return render(request, db, "packs/v3/word.html", state=_state(row, word_of(t, language)), day=t, wins=wins, played=played,
                  word_language=language, word_keyboard=keyboard(language))


@router.post("/games/word/guess")
async def word_guess(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return json_error("auth", 401)
    data = await read_payload(request)
    language = word_language(data.get('language'))
    model = word_model(language)
    g = s(data.get("word")).strip().lower().replace("ё", "е")
    alphabet = 'abcdefghijklmnopqrstuvwxyz' if language == 'en' else 'абвгдежзийклмнопрстуфхцчшщъыьэюя'
    if len(g) != 5 or not all(ch in alphabet for ch in g):
        return json_error("Нужно слово из 5 английских букв" if language == 'en' else "Нужно слово из 5 русских букв")
    if language == 'en' and g not in EN_ALLOWED:
        return json_error("Такого слова нет в словаре")
    t = today(user)
    answer = word_of(t, language)
    row = db.query(model).filter_by(user_id=user.id, day=t).first()
    if not row:
        row = model(user_id=user.id, day=t, guesses="[]")
        db.add(row)
    guesses = json.loads(row.guesses or "[]")
    if row.solved or len(guesses) >= 6:
        return json_error("Сегодняшнее слово уже сыграно — новое завтра")
    guesses.append(g)
    row.guesses = json.dumps(guesses, ensure_ascii=False)
    if g == answer:
        row.solved = True
        other = word_model("ru" if language == "en" else "en")
        if not db.query(other).filter_by(user_id=user.id, day=t, solved=True).first():
            gamification.add_points(user, db, 5 + (6 - len(guesses)))
    db.commit()
    return JSONResponse({"ok": True, **_state(row, answer)})


# ---------------------------------------------------------------- 2048
@router.get("/games/2048")
def g2048(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return login_redirect(request)
    best = db.get(m.Score2048, user.id)
    ids = social.following_ids(db, user) | {user.id}
    top = (db.query(m.Score2048, models.User).join(models.User, models.User.id == m.Score2048.user_id)
           .filter(m.Score2048.user_id.in_(ids)).order_by(m.Score2048.best.desc()).limit(10).all())
    return render(request, db, "packs/v3/g2048.html", best=best.best if best else 0, top=top)


@router.post("/games/2048/score")
async def g2048_score(request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    if not user:
        return json_error("auth", 401)
    data = await read_payload(request)
    sc = s(data.get("score"))
    if not sc.isdigit() or len(sc) > 7:
        return json_error("Неверный счёт")
    sc = int(sc)
    row = db.get(m.Score2048, user.id)
    if not row:
        row = m.Score2048(user_id=user.id, best=0)
        db.add(row)
    new = sc > (row.best or 0)
    if new:
        row.best, row.updated_at = sc, datetime.utcnow()
    db.commit()
    return JSONResponse({"ok": True, "best": row.best, "record": new})


# ---------------------------------------------------------------- игры без интернета
def offline_files():
    """Скрипты и стили раздела (пути внутри /static)."""
    return ["packs/v3/offline/offline.css", "packs/v3/offline/core.js"] + [f"packs/v3/offline/{g}.js" for g in OFFLINE_GAMES]


def offline_precache():
    """Что сервис-воркер скачивает заранее, чтобы раздел открылся без сети: страница, её стили, скрипты, иконки и шрифты."""
    import config
    import packs
    from services import icons
    v = config.STATIC_V
    files = ["css/app.css", "css/v3.css", "js/app.js", "js/more.js", *packs.CSS, *packs.JS, *offline_files()]
    out = ["/games/offline"] + [f"/static/{f}?v={v}" for f in dict.fromkeys(files)]
    out.append(f"/static/icons.svg?v={icons.SPRITE_V or v}")
    out += ["/static/fonts/onest-cyrillic-wght-normal.woff2", "/static/fonts/unbounded-cyrillic-wght-normal.woff2"]
    return out


@router.get("/games/offline")
def offline_games(request: Request, db: Session = Depends(get_db)):
    """Открывается и без входа: игры не трогают аккаунт, а страницу должно быть можно положить в кэш."""
    language = word_language()
    data = {"language": language, "words5": EN_WORDS if language == "en" else WORDS,
            "validWords5": sorted(EN_ALLOWED) if language == "en" else WORDS,
            "words": EN_WORDS if language == "en" else HANG_WORDS,
            "dictionary_license": (Path(__file__).resolve().parents[2] / "static/wordle/wordle-en-LICENSE.txt").read_text() if language=="en" else "",
            "kb": [row.replace("⏎", "").replace("⌫", "") for row in keyboard(language)]}  # раскладка клавиатуры — в шаблоне, как в «Словечке»
    return render(request, db, "packs/v3/games_offline.html", og_files=offline_files(), og_data=data)
