"""Загрузка фиксированной открытой модели и преобразование; только при установке."""
from pathlib import Path
import shutil
import os
from huggingface_hub import snapshot_download
from ctranslate2.converters import TransformersConverter

root = Path(__file__).resolve().parent
revision = "55c2e61bbf05dfb8d7abccdc3fae6fc8512fd636"
snapshot_download("facebook/m2m100_418M", revision=revision, local_dir=str(root / "source"),
    allow_patterns=["*.json", "sentencepiece.bpe.model", "pytorch_model.bin", "README.md"])
# trust_remote_code не включается; torch>=2.6 использует безопасный weights_only.
work = root / "model.preparing"
if work.exists():
    shutil.rmtree(work)
TransformersConverter(str(root / "source"), load_as_float16=True, low_cpu_mem_usage=True).convert(str(work), quantization="int8")
os.replace(work, root / "model")
(root / "model-revision").write_text(revision + "\n")
print("Модель подготовлена, int8.")
