from io import BytesIO
from datetime import datetime,timedelta
import json,os,zipfile
import pytest
from database import SessionLocal
from packs.nuva_tools import documents,providers,python_runner,web
from packs.nuva_tools.models import Artifact


@pytest.fixture(autouse=True)
def artifacts(tmp_path,monkeypatch):
    monkeypatch.setenv('NUVA_ARTIFACT_DIR',str(tmp_path/'files'))
    monkeypatch.delenv('NUVA_VISION_URL',raising=False);monkeypatch.delenv('NUVA_SEARCH_URL',raising=False)


def test_real_word_and_presentation_outputs():
    from docx import Document
    from pptx import Presentation
    body='# Задача\nПроверить русский текст.\n\n# Вывод\n- Всё готово'
    doc=Document(BytesIO(documents.render('docx','Нува',body)))
    assert 'Нува' in [p.text for p in doc.paragraphs]
    ppt=Presentation(BytesIO(documents.render('pptx','Нува',body)))
    assert len(ppt.slides)==3 and ppt.slide_width>ppt.slide_height
    assert documents.render('py','Тест','print(1)')==b'print(1)'
    long=Presentation(BytesIO(documents.render('pptx','Тест','# '+('А'*110)+'ХВОСТ\nОписание')))
    assert 'ХВОСТ' in '\n'.join(shape.text for slide in long.slides for shape in slide.shapes if shape.has_text_frame)
    with pytest.raises(ValueError):documents.render('pptx','x','\n\n'.join('Тема\n'+str(i) for i in range(30)))


def test_artifact_ownership_and_expiry(alice,bob,anon):
    assert anon.post('/ai/workshop/document',json={}).status_code==401
    r=alice.post('/ai/workshop/document',json={'kind':'docx','title':'Секретный документ','content':'Текст'}).json()
    assert r['ok'] and r['url'].startswith('/ai/workshop/files/')
    download=alice.get(r['url']);assert download.content[:2]==b'PK' and download.headers['cache-control']=='private, no-store'
    assert bob.get(r['url']).status_code==404
    with SessionLocal() as db:
        row=db.get(Artifact,r['url'].split('/')[-1]);row.expires_at=datetime.utcnow()-timedelta(seconds=1);db.commit()
    assert alice.get(r['url']).status_code==410
    with SessionLocal() as db:web.cleanup(db);assert db.query(Artifact).count()==0
    assert not list(web.root().iterdir())


def test_unconfigured_capabilities_are_honest(alice):
    assert 'ещё не подключена' in alice.get('/ai/workshop').text
    assert alice.post('/ai/workshop/research',json={'question':'Новости'}).status_code==503
    assert alice.post('/ai/workshop/vision',data={}).status_code==503


def test_search_does_not_fetch_result_urls(monkeypatch):
    monkeypatch.setenv('NUVA_SEARCH_URL','http://127.0.0.1:8080/search')
    calls=[]
    def fake(url,payload=None,key=''):
        calls.append(url)
        return {'results':[{'url':'javascript:alert(1)','title':'bad'},{'url':'https://example.org','title':'Документ','content':'<b>Текст</b>'}]}
    monkeypatch.setattr(providers,'_json',fake)
    results=providers.search('новости')
    assert len(calls)==1 and len(results)==1 and results[0]['snippet']=='Текст'


def test_image_is_normalized_and_requires_explicit_external_permission(monkeypatch):
    from PIL import Image
    raw=BytesIO();Image.new('RGB',(20,20)).save(raw,format='PNG')
    monkeypatch.setenv('NUVA_VISION_URL','https://example.org/v1')
    with pytest.raises(RuntimeError):providers.vision(raw.getvalue(),'что это')
    monkeypatch.setenv('NUVA_VISION_URL','http://127.0.0.1:8091/v1')
    seen=[]
    def fake(url,payload=None,key=''):
        seen.append(payload);return {'choices':[{'message':{'content':'Цветное изображение.'}}]}
    monkeypatch.setattr(providers,'_json',fake)
    assert providers.vision(raw.getvalue(),'что это')=='Цветное изображение.'
    assert seen[0]['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')


def test_python_fails_closed_without_sandbox(alice,monkeypatch):
    monkeypatch.setattr(python_runner.shutil,'which',lambda name:None)
    assert alice.post('/ai/workshop/python',json={'code':'print(2+2)'}).status_code==503


def test_actual_python_isolation_or_explicitly_unavailable():
    try:result=python_runner.run("import os,socket\nassert not os.path.exists('/opt/nuvora/.env')\nassert not os.environ.get('SECRET_KEY')\nprint(2+2)")
    except RuntimeError as exc:
        assert 'изоляц' in str(exc) or 'Изолированный' in str(exc)
    else:assert result['ok'] and result['output'].strip()=='4'


def test_training_masks_only_assistant_and_separates_eval():
    import importlib.util
    from pathlib import Path
    root=Path(__file__).parents[1]/'training/nuva'
    spec=importlib.util.spec_from_file_location('nuva_train_test',root/'train.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    train=module.load(root/'ru_train.jsonl');evaluation=module.load(root/'ru_eval.jsonl')
    assert len(train)==40 and len(evaluation)==10
    assert not {r['question'] for r in train}&{r['question'] for r in evaluation}
    class Tokenizer:
        def apply_chat_template(self,messages,tokenize=True,add_generation_prompt=False,**kwargs):
            value=''.join(row['role']+':'+row['content']+'\n' for row in messages)
            if add_generation_prompt:value+='assistant:'
            return list(value.encode())
    encoded=module.encode(Tokenizer(),{'question':'Привет','answer':'Здравствуйте.'})
    first=next(i for i,v in enumerate(encoded['labels']) if v!=-100)
    assert first>0 and all(v==-100 for v in encoded['labels'][:first])
    assert encoded['labels'][first:]==encoded['input_ids'][first:]


def test_chat_offers_real_tools_without_claiming_execution(alice):
    r=alice.post('/ai/chat',json={'question':'Создай презентацию о воде'}).json()
    assert r['ok'] and r['links'][0]['url']=='/ai/workshop?kind=pptx'
    assert 'создать настоящий файл' in r['text'] and not r['ai']
    from packs.nuva_tools.skills import offer
    assert offer('Как работает Python?') is None
    assert offer('Напиши код на Python')['links'][0]['url'].endswith('kind=py')


def test_seccomp_policy_is_compiled_or_tool_stays_unavailable(tmp_path):
    try:handle=python_runner._filter(tmp_path)
    except RuntimeError as exc:assert 'seccomp' in str(exc) or 'защит' in str(exc)
    else:
        with handle:assert len(handle.read())>32


def test_reused_user_identity_cannot_inherit_artifacts(alice):
    import models
    r=alice.post('/ai/workshop/document',json={'kind':'py','title':'Личный код','content':'print(1)'}).json()
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one();user.created_at+=timedelta(days=1);db.commit()
    assert alice.get(r['url']).status_code==404


def test_provider_redirect_cannot_forward_bearer_key():
    import urllib.request
    request=urllib.request.Request('https://configured.example/v1',headers={'Authorization':'Bearer private-key'})
    assert providers.NoRedirect().redirect_request(request,None,302,'redirect',{},'https://other.example/') is None
