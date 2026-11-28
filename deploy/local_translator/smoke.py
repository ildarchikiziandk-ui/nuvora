"""Проверка реальной модели после конвертации; не использует пользовательские тексты."""
from pathlib import Path
import time
from server import Engine

engine = Engine(Path(__file__).resolve().parent)
for target in ('en', 'kk', 'be'):
    start = time.monotonic()
    value = engine.translate('Привет! Как твои дела?', target, 'ru', start + 150)
    assert value.strip() and value != 'Привет! Как твои дела?'
    print(target, repr(value), f'{time.monotonic() - start:.1f}s', flush=True)
value = engine.translate('Привет NVPH0000TOKEN!', 'kk', 'ru', time.monotonic() + 150)
assert value.count('NVPH0000TOKEN') == 1
print('Вставки сохранены.', flush=True)
for text in ('Привет! Как твои дела?', 'Настройки', 'Войти', 'Отправить сообщение', 'Выберите язык приложения'):
    english = engine.translate(text, 'en', 'ru', time.monotonic() + 150)
    for target in ('kk', 'be'):
        direct = engine.translate(text, target, 'ru', time.monotonic() + 150)
        pivot = engine.translate(english, target, 'en', time.monotonic() + 150)
        print('quality', target, repr(text), 'direct=', repr(direct), 'via_en=', repr(pivot), flush=True)

for target in ('kk', 'be'):
    split = ' '.join(engine.translate(t, target, 'ru', time.monotonic() + 150) for t in ('Привет!', 'Как твои дела?'))
    print('sentence-split', target, repr(split), flush=True)

import resource
print('Пиковая память службы KiB:', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
