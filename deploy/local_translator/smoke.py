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
