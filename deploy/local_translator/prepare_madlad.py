"""Pinned Apache-2.0 MADLAD checkpoint; conversion runs only in the staged service directory."""
from pathlib import Path
import json,os,shutil
from huggingface_hub import snapshot_download
from ctranslate2.converters import TransformersConverter
ROOT=Path(__file__).resolve().parent
REVISION='fa184c675da0b5c9e1c8694fccd4e12e2d422094'
snapshot_download('google/madlad400-3b-mt',revision=REVISION,local_dir=str(ROOT/'source'),allow_patterns=['*.json','*.model','model.safetensors','README.md'])
work=ROOT/'model.preparing'
if work.exists():raise SystemExit('Предыдущая незавершённая конвертация: используйте новую папку подготовки.')
TransformersConverter(str(ROOT/'source'),load_as_float16=True,low_cpu_mem_usage=True).convert(str(work),quantization='int8')
os.replace(work,ROOT/'model')
(ROOT/'engine.json').write_text(json.dumps({'architecture':'madlad400','revision':REVISION}))
print('MADLAD-400 подготовлен. Это машинный перевод; языковая проверка обязательна.')
