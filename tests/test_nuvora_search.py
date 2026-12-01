import asyncio
import ipaddress
import json
from pathlib import Path
import pytest
from services import nuvora_search as ns
from services import search_crawler as crawler

@pytest.fixture(autouse=True)
def search_env(monkeypatch,tmp_path):
    monkeypatch.setenv('NUVORA_SEARCH_INDEX',str(tmp_path/'index.sqlite'))
    monkeypatch.setenv('NUVORA_SEARCH_WIKI','0');monkeypatch.delenv('NUVORA_SEARCH_ENDPOINT',raising=False);ns._cache.clear()


def test_own_index_update_rank_unicode_and_site():
    index=ns.Index();index.add('https://nvra.pro/about','Nuvora Browser','Наш браузер. Поиск и вкладки.');index.add('https://example.org/a','Заметка','Nuvora Browser и поиск');index.add('https://example.org/b','Ёлки','Зелёные ёлки в городе')
    assert index.count()==3
    assert index.search('nuvora browser')[0]['url']=='https://nvra.pro/about'
    assert index.search('елки')[0]['title']=='Ёлки'
    assert len(index.search('browser site:nvra.pro'))==1
    index.add('https://nvra.pro/about','Новое название','Изменённый текст')
    assert not index.search('browser site:nvra.pro')
    index.remove('https://example.org/b');assert index.count()==2
    assert index.search('" OR 1=1 --')==[]

@pytest.mark.parametrize('url',['file:///etc/passwd','javascript:alert(1)','http://127.0.0.1/a','https://[::1]/','http://169.254.169.254/latest','https://user:pass@example.com','https://example.com/\nabc','https://localhost/a'])
def test_search_links_cannot_be_active_or_private(url):assert ns.safe_url(url) is None


def test_api_works_without_provider_and_does_not_expose_social_data(anon):
    ns.Index().add('https://nvra.pro/about','Nuvora Search','Собственный индекс и поиск')
    r=anon.get('/api/nuvora-search?q=Nuvora&mode=index');assert r.status_code==200
    assert len(r.json()['results'])==1 and r.json()['provider']=='index'
    assert r.headers['cache-control']=='no-store'
    assert anon.get('/find').status_code==200
    assert 'Nuvora Search' in anon.get('/find').text
    assert 'Nuvora Browser' in anon.get('/browser').text
    assert 'OpenSearchDescription' in anon.get('/opensearch.xml').text


def test_provider_results_are_normalized_and_deduplicated(anon,monkeypatch):
    monkeypatch.setenv('NUVORA_SEARCH_ENDPOINT','http://127.0.0.1:8888/search')
    ns.Index().add('https://nvra.pro/a','Браузер Nuvora','Описание браузера')
    async def response(url,params):
        assert params['safesearch']==2 and params['q']=='браузер'
        return {'results':[{'url':'javascript:alert(1)','title':'bad'},{'url':'https://nvra.pro/a','title':'duplicate'},{'url':'https://example.com/x','title':'<b>Browser</b>','content':'<script>bad()</script><p>Описание</p>'}]}
    monkeypatch.setattr(ns,'get_json',response)
    data=anon.get('/api/nuvora-search?q=браузер').json()
    assert len(data['results'])==2
    assert data['results'][1]['title']=='Browser' and data['results'][1]['text']=='Описание'
    assert data['provider']=='web'


def test_missing_or_failed_provider_is_truthful(anon,monkeypatch):
    data=anon.get('/api/nuvora-search?q=hello').json();assert data['provider']=='index' and data['notice']
    ns._cache.clear();monkeypatch.setenv('NUVORA_SEARCH_ENDPOINT','https://search.example.org/search')
    async def fail(*args):raise TimeoutError()
    monkeypatch.setattr(ns,'get_json',fail)
    assert anon.get('/api/nuvora-search?q=hello').json()['provider']=='unavailable'
    assert anon.get('/api/nuvora-search?page=bad').status_code==400


def test_rate_limit_has_retry_after(anon):
    for _ in range(25):assert anon.get('/api/nuvora-search?q=abc&mode=index').status_code==200
    r=anon.get('/api/nuvora-search?q=abc&mode=index');assert r.status_code==429 and r.headers['retry-after']=='60'


def test_crawler_cannot_resolve_private_or_mixed_addresses(monkeypatch):
    monkeypatch.setattr(crawler.socket,'getaddrinfo',lambda *a,**k:[(0,0,0,'',('8.8.8.8',443)),(0,0,0,'',('127.0.0.1',443))])
    with pytest.raises(ValueError):crawler.addresses('example.com')


def test_crawler_respects_robots_noindex_and_allowlist(monkeypatch):
    fetched=[]
    def fetch(url,hosts):
        fetched.append(url)
        if url.endswith('/robots.txt'):return url,200,{},b'User-agent: *\nDisallow: /private\n'
        if url.endswith('/noindex'):return url,200,{'content-type':'text/html'},b'<title>Hidden</title><meta name="robots" content="noindex"><p>Secret</p>'
        return url,200,{'content-type':'text/html'},b'<title>Public</title><p>Nuvora search text</p><a href="/private">no</a><a href="/noindex">hidden</a><a href="https://evil.example/x">outside</a>'
    monkeypatch.setattr(crawler,'fetch',fetch);monkeypatch.setattr(crawler.time,'sleep',lambda n:None)
    count=crawler.crawl(['https://example.com/'],{'example.com'},limit=10,report=lambda s:None)
    assert count==1 and ns.Index().count()==1
    assert not any('/private' in u or 'evil.example' in u for u in fetched)


def test_search_template_and_nav_keep_social_search(anon):
    html=anon.get('/find?q=%3Cscript%3E').text
    assert 'value="&lt;script&gt;"' in html and '<script>' not in html.split('data-initial=')[1].split('>')[0]
    assert '/find' in anon.get('/').text
    assert anon.get('/search?q=hello').status_code==200


def test_crawler_redirect_target_gets_its_own_robots_check(monkeypatch):
    fetched=[]
    def fetch(url,hosts):
        fetched.append(url)
        if url.endswith('/robots.txt'):return url,200,{},b'User-agent: *\nDisallow: /hidden\n'
        if url.endswith('/'):return url,302,{'location':'/hidden'},b''
        raise AssertionError('Disallowed redirect target was fetched')
    monkeypatch.setattr(crawler,'fetch',fetch);monkeypatch.setattr(crawler.time,'sleep',lambda n:None)
    assert crawler.crawl(['https://example.com/'],{'example.com'},limit=5,report=lambda s:None)==0
    assert fetched==['https://example.com/robots.txt','https://example.com/']


def test_malformed_provider_does_not_break_local_search(anon,monkeypatch):
    ns.Index().add('https://nvra.pro/about','Nuvora','Описание Nuvora')
    monkeypatch.setenv('NUVORA_SEARCH_ENDPOINT','http://127.0.0.1:8888/search')
    async def broken(*args):return {'results':None}
    monkeypatch.setattr(ns,'get_json',broken)
    data=anon.get('/api/nuvora-search?q=nuvora').json()
    assert data['provider']=='unavailable' and len(data['results'])==1
