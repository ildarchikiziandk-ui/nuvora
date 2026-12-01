#!/usr/bin/env python3
"""Operator-only indexing. No public URL-submission endpoint."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services.nuvora_search import Index
from services.search_crawler import crawl
p=argparse.ArgumentParser(description='Индекс Nuvora Search');p.add_argument('--index');p.add_argument('--host',action='append',default=[]);p.add_argument('--seed',action='append',default=[]);p.add_argument('--pages',type=int,default=30);p.add_argument('--import-jsonl',type=Path);p.add_argument('--remove');a=p.parse_args();index=Index(a.index)
if a.import_jsonl:
    with a.import_jsonl.open() as stream:
        for line in stream:
            if len(line)>500000:raise SystemExit('Запись слишком большая')
            d=json.loads(line);index.add(d['url'],d['title'],d['text'],d.get('description',''))
if a.seed:crawl(a.seed,a.host,index,a.pages)
if a.remove:index.remove(a.remove)
print('Страниц в индексе:',index.count())
