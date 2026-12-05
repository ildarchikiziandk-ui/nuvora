import importlib.util,json
from pathlib import Path
ROOT=Path(__file__).parents[1]

def module():
    spec=importlib.util.spec_from_file_location('nuva_colab_train',ROOT/'training/nuva/train.py');value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


def test_generation_accepts_batchencoding_instead_of_calling_cuda_on_mapping():
    m=module()
    class Tensor:
        def to(self,device):self.device=device;return self
    ids=Tensor();mask=Tensor()
    class Tokenizer:
        def apply_chat_template(self,*args,**kwargs):
            assert kwargs['return_dict'] is True and kwargs['return_tensors']=='pt'
            return {'input_ids':ids,'attention_mask':mask}
    result=m.generation_inputs(Tokenizer(),[{'role':'user','content':'Привет'}],'cuda')
    assert result=={'input_ids':ids,'attention_mask':mask} and ids.device==mask.device=='cuda'


def test_encode_normalizes_batchencoding_and_preserves_answer_mask():
    m=module()
    class Tokenizer:
        def apply_chat_template(self,messages,**kwargs):
            return {'input_ids':[1,2,3] if len(messages)==2 else [1,2,3,4,5]}
    result=m.encode(Tokenizer(),{'question':'Привет','answer':'Здравствуйте'})
    assert result['input_ids']==[1,2,3,4,5] and result['labels']==[-100,-100,-100,4,5]


def test_colab_is_single_fail_fast_pipeline_without_sentencepiece():
    notebook=json.loads((ROOT/'training/nuva/nuva_russian_lora.ipynb').read_text())
    code=[c for c in notebook['cells'] if c['cell_type']=='code']
    assert len(code)==1 and 'check=True' in ''.join(code[0]['source'])
    assert 'sentencepiece' not in (ROOT/'training/nuva/requirements.txt').read_text().lower()
    compile(''.join(code[0]['source']),'colab','exec')


def runner():
    spec=importlib.util.spec_from_file_location('nuva_colab_runner',ROOT/'training/nuva/colab_run.py');value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


def test_repairs_real_existing_venv_without_pip(tmp_path):
    import subprocess,venv
    environment=tmp_path/'broken-env'
    venv.EnvBuilder(with_pip=False,system_site_packages=False).create(environment)
    python=str(environment/'bin/python')
    assert subprocess.run([python,'-m','pip','--version'],capture_output=True).returncode!=0
    assert runner().ensure_environment(environment)==python
    assert subprocess.run([python,'-m','pip','--version'],capture_output=True).returncode==0
    assert 'include-system-site-packages = true' in (environment/'pyvenv.cfg').read_text()


def test_bootstraps_missing_target_pip_via_host_pip(tmp_path,monkeypatch):
    from types import SimpleNamespace
    m=runner();calls=[]
    monkeypatch.setattr(m.venv,'EnvBuilder',lambda **kw:SimpleNamespace(create=lambda path:None))
    monkeypatch.setattr(m.shutil,'which',lambda name:'/host/bin/pip')
    def run(command,**kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=1 if len(calls)==1 else 0)
    monkeypatch.setattr(m.subprocess,'run',run)
    python=m.ensure_environment(tmp_path/'env')
    assert calls[1]==['/host/bin/pip','--python',python,'install','--upgrade','pip']
    assert calls[2]==[python,'-m','pip','--version']
