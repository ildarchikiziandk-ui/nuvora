"""Fill static dictionaries using the local-only translator; resumable, placeholder-safe, atomic promotion."""
import argparse,hashlib,json,os,re,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services import i18n,translation_provider as provider
from tools.i18n_extract import collect

def atomic(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.locale-')
    try:
        with os.fdopen(fd,'w') as stream:json.dump(data,stream,ensure_ascii=False,indent=2,sort_keys=True)
        os.chmod(name,0o644);os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--languages',default='en,kk,be');parser.add_argument('--audit',action='store_true');args=parser.parse_args()
    languages=args.languages.split(',');required=sorted(set(collect(include_all=True))|i18n.ui_keys());root=Path(i18n.BASE)
    if not args.audit and (not provider.is_local() or not provider.configured()):raise SystemExit('Нужен подключённый локальный переводчик. Внешняя отправка не допускается.')
    for language in languages:
        if language not in provider.TARGETS:raise SystemExit('Неподдерживаемый язык')
        path=root/(language+'.json');checkpoint=root/(language+'.pending.json')
        values=json.loads(path.read_text()) if path.exists() else {}
        if checkpoint.exists():values.update(json.loads(checkpoint.read_text()))
        missing=[key for key in required if not isinstance(values.get(key),str) or not values[key].strip()]
        print(language, 'missing',len(missing),'of',len(required),flush=True)
        if args.audit:continue
        for index,key in enumerate(missing):
            # Never translate template placeholders, URLs or dynamic personal values.
            parts=[]
            def protect(match):parts.append(match.group());return f'NVPH{len(parts)-1:04d}TOKEN'
            safe=re.sub(r'\{[^{}]*\}|https?://[^\s<>]+',protect,key)
            result=provider.translate_batch([safe],language,source='ru')[0]
            for i,part in enumerate(parts):
                token=f'NVPH{i:04d}TOKEN'
                if result.count(token)!=1:raise RuntimeError('Переводчик изменил служебную вставку; словарь не опубликован.')
                result=result.replace(token,part)
            if key.count('{}')!=result.count('{}') or not result.strip():raise RuntimeError('Неверные вставки в переводе')
            values[key]=result
            if index%20==0:atomic(checkpoint,values);print(language,index+1,'/',len(missing),flush=True)
        atomic(path,values)
        atomic(root/(language+'.meta.json'),{'complete':True,'keys_sha256':i18n.keys_digest(required),'quality_reviewed':False,'provider':'local-machine-translation'})
        checkpoint.unlink(missing_ok=True)
        print(language,'coverage complete; human language and legal review pending',flush=True)
if __name__=='__main__':main()
