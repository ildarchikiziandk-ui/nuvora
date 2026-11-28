"""Загрузка фиксированной открытой модели и преобразование; только при установке."""
from pathlib import Path
import shutil
import os
from huggingface_hub import snapshot_download
from ctranslate2.converters import TransformersConverter

root = Path(__file__).resolve().parent
revision = "7b36184180524c1a1bbfa37f120a608046250b98"
snapshot_download("facebook/m2m100_1.2B", revision=revision, local_dir=str(root / "source"),
    allow_patterns=["*.json", "sentencepiece.bpe.model", "pytorch_model.bin", "README.md"])
# trust_remote_code не включается; torch>=2.6 использует безопасный weights_only.
work = root / "model.preparing"
if work.exists():
    shutil.rmtree(work)
TransformersConverter(str(root / "source"), load_as_float16=True, low_cpu_mem_usage=True).convert(str(work), quantization="int8")
os.replace(work, root / "model")
(root / "model-revision").write_text(revision + "\n")
import resource
print("Модель 1.2B подготовлена, int8. Пиковая память KiB:", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
