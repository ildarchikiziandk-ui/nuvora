"""Nuvora Search: bounded local index plus explicitly identified web sources.
No social posts, messages, credentials or per-account query history are indexed.
"""
from __future__ import annotations
import asyncio
from contextlib import contextmanager
import ipaddress
import json
import os
import re
import sqlite3
import time
from collections import OrderedDict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import httpx

MAX_QUERY = 240

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript','svg'): self.skip+=1
    def handle_endtag(self, tag):
        if tag in ('script','style','noscript','svg'): self.skip=max(0,self.skip-1)
    def handle_data(self, data):
        if not self.skip:self.parts.append(data)

def plain(value, limit=500):
    parser=Text()
    try:parser.feed(str(value or '')[:500000])
    except Exception:return ''
    return re.sub(r'\s+',' ',' '.join(parser.parts)).strip()[:limit]

def safe_url(value):
    if not isinstance(value,str) or len(value)>4096 or re.search(r'[\x00-\x20\x7f\\]',value):return None
    try:
        u=urlsplit(value); host=(u.hostname or '').encode('idna').decode().lower()
        if u.scheme not in ('http','https') or not host or u.username or u.password:return None
        if host=='localhost' or host.endswith(('.localhost','.local','.internal')):return None
        try:
            if not ipaddress.ip_address(host).is_global:return None
        except ValueError:
            if '.' not in host:return None
        port=u.port
        if port is not None and not 0<port<65536:return None
        authority=('['+host+']' if ':' in host else host)+((':'+str(port)) if port else '')
        return urlunsplit((u.scheme,authority,u.path or '/',u.query,''))
    except (ValueError,UnicodeError):return None

def clean_query(value):
    if not isinstance(value,str):return ''
    return re.sub(r'\s+',' ',value.replace('\x00','')).strip()[:MAX_QUERY]

def index_path():return Path(os.getenv('NUVORA_SEARCH_INDEX','data/search/index.sqlite'))

class Index:
    def __init__(self,path=None):self.path=Path(path or index_path())
    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=4);db.row_factory=sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY,url TEXT UNIQUE NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,description TEXT NOT NULL,updated INTEGER NOT NULL)')
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 2')")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback();raise
        finally:db.close()
    def add(self,url,title,body,description=''):
        url=safe_url(url)
        if not url:raise ValueError('Нужен публичный HTTP(S)-адрес')
        title=plain(title,250);body=plain(body,120000);description=plain(description or body,450)
        if not title or not body:raise ValueError('У страницы нет заголовка или текста')
        with self.connect() as db:
            db.execute('INSERT INTO pages(url,title,body,description,updated) VALUES(?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,body=excluded.body,description=excluded.description,updated=excluded.updated',(url,title,body,description,int(time.time())))
            row=db.execute('SELECT id FROM pages WHERE url=?',(url,)).fetchone()
            db.execute('DELETE FROM pages_fts WHERE rowid=?',(row['id'],))
            db.execute('INSERT INTO pages_fts(rowid,title,body) VALUES(?,?,?)',(row['id'],title.casefold().replace('ё','е'),body.casefold().replace('ё','е')))
    def remove(self,url):
        with self.connect() as db:
            row=db.execute('SELECT id FROM pages WHERE url=?',(safe_url(url),)).fetchone()
            if row:db.execute('DELETE FROM pages_fts WHERE rowid=?',(row['id'],));db.execute('DELETE FROM pages WHERE id=?',(row['id'],))
    def count(self):
        if not self.path.exists():return 0
        with self.connect() as db:return db.execute('SELECT count(*) FROM pages').fetchone()[0]
    def search(self,query,page=1):
        if not self.path.exists():return []
        site_match=re.search(r'(?:^|\s)site:([a-zA-Z0-9.\-]+)',query)
        site=(site_match.group(1).lower().strip('.') if site_match else '')
        query=re.sub(r'(?:^|\s)site:[^\s]+',' ',query)
        tokens=re.findall(r'[^\W_]+',query.casefold().replace('ё','е'),re.UNICODE)[:20]
        if not tokens:return []
        match=' AND '.join('"'+t+'"*' for t in tokens)
        with self.connect() as db:
            rows=db.execute('SELECT p.*,bm25(pages_fts,7,1) AS score FROM pages_fts JOIN pages p ON p.id=pages_fts.rowid WHERE pages_fts MATCH ? ORDER BY score,p.updated DESC LIMIT 300',(match,)).fetchall()
        hits=[]
        for row in rows:
            host=urlsplit(row['url']).hostname or ''
            if site and host!=site and not host.endswith('.'+site):continue
            hits.append(dict(url=row['url'],title=row['title'],text=row['description'],host=host,source='Индекс Nuvora',kind='index'))
        return hits[(page-1)*10:page*10]

_cache=OrderedDict()

def endpoint():
    value=os.getenv('NUVORA_SEARCH_ENDPOINT','').strip()
    if not value:return ''
    try:
        u=urlsplit(value)
        if u.username or u.password or u.query or u.fragment or not u.hostname:raise ValueError()
        if u.scheme=='https' or (u.scheme=='http' and u.hostname in ('localhost','127.0.0.1','::1')):return value
    except ValueError:pass
    raise ValueError('Поисковый endpoint должен быть HTTPS или локальным HTTP')

async def get_json(url,params):
    # Endpoint is operator configuration, never a URL supplied by the query.
    async with asyncio.timeout(7):
        async with httpx.AsyncClient(timeout=5,follow_redirects=False,trust_env=False) as client:
            async with client.stream('GET',url,params=params,headers={'Accept':'application/json','User-Agent':'NuvoraSearch/0.1'}) as response:
                response.raise_for_status();body=bytearray()
                async for part in response.aiter_bytes():
                    body.extend(part)
                    if len(body)>1500000:raise ValueError('Слишком большой ответ источника')
                return json.loads(body)

def result(item,source,kind):
    url=safe_url(item.get('url'))
    if not url:return None
    title=plain(item.get('title'),250)
    if not title:return None
    return dict(url=url,title=title,text=plain(item.get('content') or item.get('text'),500),host=urlsplit(url).hostname,source=source,kind=kind)

async def external(query,page,lang='en'):
    url=endpoint()
    if url:
        try:
            data=await get_json(url,{'q':query,'format':'json','pageno':page,'language':lang,'safesearch':2,'categories':'general'})
            hits=[]
            for item in data.get('results',[])[:50]:
                if isinstance(item,dict):
                    hit=result(item,'Интернет · SearXNG','web')
                    if hit:hits.append(hit)
            unavailable=bool(data.get('unresponsive_engines'))
            return hits[:10],('Некоторые источники не ответили.' if unavailable else ''),'web'
        except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError,TimeoutError):
            return [],'Поиск в интернете временно недоступен. Результаты собственного индекса по-прежнему доступны.','unavailable'
    if os.getenv('NUVORA_SEARCH_WIKI','1')!='0':
        try:
            data=await get_json('https://'+lang+'.wikipedia.org/w/api.php',{'action':'query','format':'json','list':'search','srsearch':query,'srlimit':10,'sroffset':(page-1)*10,'utf8':1})
            hits=[]
            for item in data.get('query',{}).get('search',[])[:10]:
                if not isinstance(item,dict) or not isinstance(item.get('pageid'),int):continue
                hit=result({'url':'https://'+lang+'.wikipedia.org/?curid='+str(item['pageid']),'title':item.get('title'),'text':item.get('snippet')},'Википедия','wiki')
                if hit:hits.append(hit)
            return hits,'Сейчас доступны собственный индекс и Википедия. Широкий поиск по сайтам ещё не подключён.','wiki'
        except (httpx.HTTPError,ValueError,TypeError,KeyError,AttributeError,TimeoutError):pass
    return [],'Сейчас доступен собственный индекс. Внешние источники пока недоступны.','index'

async def search(query,page=1,mode='all',lang='en'):
    lang=lang if lang in ('ru','en','kk','be','de','fr','es','it','pt','pl','nl','sv','fi','da') else 'en'
    query=clean_query(query);page=max(1,min(20,int(page)));mode=mode if mode in ('all','index') else 'all'
    local=Index()
    if not query:return dict(query='',results=[],notice='',provider='index',indexed=local.count(),page=page,more=False)
    try:configured=endpoint()
    except ValueError:configured='invalid'
    key=(query,page,mode,lang,configured,os.getenv('NUVORA_SEARCH_WIKI','1'),str(local.path))
    cached=_cache.get(key)
    if cached and time.monotonic()-cached[0]<120:return dict(cached[1])
    hits=await asyncio.to_thread(local.search,query,page);notice='';provider='index'
    if mode=='all':
        try:online,notice,provider=await external(query,page,lang)
        except ValueError:online=[];notice='Внешний поиск не настроен.'
        seen={h['url'] for h in hits}
        for h in online:
            if h['url'] not in seen:hits.append(h);seen.add(h['url'])
    output=dict(query=query,results=hits[:20],notice=notice,provider=provider,indexed=await asyncio.to_thread(local.count),page=page,more=len(hits)>=10)
    _cache[key]=(time.monotonic(),output)
    while len(_cache)>128:_cache.popitem(last=False)
    return output
