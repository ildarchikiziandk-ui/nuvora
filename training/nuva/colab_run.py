"""One fail-fast entry point. Run only on a Colab GPU, not the live server."""
import json,os,subprocess,sys,venv,shutil
from pathlib import Path


def ensure_environment(environment):
    environment=Path(environment)
    # Retry a partially created venv too: ensurepip failure can leave
    # include-system-site-packages=false despite an existing bin/python.
    venv.EnvBuilder(with_pip=False,system_site_packages=True).create(environment)
    python=str(environment/'bin/python')
    probe=subprocess.run([python,'-m','pip','--version'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if probe.returncode:
        host_pip=shutil.which('pip') or shutil.which('pip3')
        if not host_pip:raise RuntimeError('Не найдена рабочая команда pip в Colab. Установка зависимостей не началась.')
        # Host pip can manage a target interpreter even if target pip is absent.
        subprocess.run([host_pip,'--python',python,'install','--upgrade','pip'],check=True)
        subprocess.run([python,'-m','pip','--version'],check=True)
    return python


def main():
    root=Path(__file__).resolve().parents[2]
    environment=Path('/content/nuva-training-env')
    output=Path('/content/nuva-ru-adapter')
    python=ensure_environment(environment)
    subprocess.run([python,'-m','pip','install','--only-binary=:all:','--upgrade','--upgrade-strategy','only-if-needed','-r',str(root/'training/nuva/requirements.txt')],check=True)
    # A fresh interpreter avoids Colab's already-imported Transformers 5.x.
    subprocess.run([python,'-c',
        "import torch,transformers,peft,accelerate,datasets; "
        "assert torch.cuda.is_available(), 'Выберите T4 GPU в настройках Colab'; "
        "print('GPU:',torch.cuda.get_device_name(0)); "
        "print('transformers:',transformers.__version__,'peft:',peft.__version__); "
        "assert transformers.__version__=='4.57.6'; assert peft.__version__=='0.18.1'"],check=True)
    subprocess.run([python,str(root/'training/nuva/train.py'),'--output',str(output)],check=True,
                   env={**os.environ,'TOKENIZERS_PARALLELISM':'false','USE_TF':'0','USE_FLAX':'0'})
    comparison=output/'comparison.json'
    if not comparison.is_file():raise RuntimeError('Обучение не создало comparison.json. Архив не сформирован.')
    for row in json.loads(comparison.read_text()):
        print('ВОПРОС:',row['question'],'\nДО:',row['before'],'\nПОСЛЕ:',row['after'],'\n',flush=True)
    archive=shutil.make_archive(str(output),'zip',output)
    print('Готово:',archive,flush=True)
    return archive

if __name__=='__main__':main()
