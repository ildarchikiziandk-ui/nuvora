"""Изолированная проверка MADLAD; работает на CI, не читает базу/настройки сайта."""
import os
from pathlib import Path
import resource
import sys
import time

REVISION = 'fa184c675da0b5c9e1c8694fccd4e12e2d422094'
root = Path('/tmp/nuvora-madlad-probe')
if '--infer' not in sys.argv:
    from huggingface_hub import snapshot_download
    from ctranslate2.converters import TransformersConverter
    snapshot_download('google/madlad400-3b-mt', revision=REVISION, local_dir=str(root / 'source'),
        allow_patterns=['*.json', 'spiece.model', 'model.safetensors', 'README.md'])
    TransformersConverter(str(root / 'source'), load_as_float16=True, low_cpu_mem_usage=True).convert(str(root / 'model'), quantization='int8')
    print('MADLAD prepare peak KiB:', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
    os.execv(sys.executable, [sys.executable, __file__, '--infer'])

os.environ['USE_TORCH'] = '0'
os.environ['USE_TF'] = '0'
os.environ['HF_HUB_OFFLINE'] = '1'
import ctranslate2
from transformers import AutoTokenizer
translator = ctranslate2.Translator(str(root / 'model'), device='cpu', compute_type='int8', inter_threads=1, intra_threads=2)
tokenizer = AutoTokenizer.from_pretrained(str(root / 'source'), local_files_only=True)
for target in ('en', 'kk', 'be'):
    for text in ('Привет! Как твои дела?', 'Настройки', 'Войти', 'Отправить сообщение', 'Выберите язык приложения',
                 'Вы можете изменить язык в настройках профиля.', 'Не удалось отправить сообщение. Попробуйте ещё раз.',
                 'Завтра мы встретимся в школе после уроков.'):
        start = time.monotonic()
        tokens = tokenizer.convert_ids_to_tokens(tokenizer.encode(f'<2{target}> {text}'))
        result = translator.translate_batch([tokens], beam_size=2, max_input_length=0, max_decoding_length=256)[0].hypotheses[0]
        output = tokenizer.decode(tokenizer.convert_tokens_to_ids(result), skip_special_tokens=True)
        assert output.strip()
        print('MADLAD', target, repr(text), '=>', repr(output), f'{time.monotonic()-start:.2f}s', flush=True)
print('MADLAD runtime:', next(line for line in Path('/proc/self/status').read_text().splitlines() if line.startswith('VmHWM:')), flush=True)
