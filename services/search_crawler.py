"""Deliberately small operator-run crawler: allowlist, robots, pinned public DNS.
No crawler is started by a search request or by importing the web application.
"""
import http.client
import ipaddress
import socket
import ssl
import time
from collections import deque
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.robotparser import RobotFileParser
from services.nuvora_search import Index,plain,safe_url

AGENT='NuvoraBot/0.1'
MAX_BYTES=2*1024*1024

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,address):super().__init__(host,443,timeout=8,context=ssl.create_default_context());self.address=address
    def connect(self):
        raw=socket.create_connection((self.address,443),timeout=self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except Exception:raw.close();raise

def addresses(host):
    found=list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)))
    if not found or len(found)>24 or any(not ipaddress.ip_address(a).is_global for a in found):raise ValueError('Непубличный адрес запрещён')
    return found

def fetch(url,hosts):
    for _ in range(5):
        safe=safe_url(url)
        if not safe:raise ValueError('Неверный URL')
        u=urlsplit(safe)
        if u.scheme!='https' or u.port not in (None,443) or u.hostname not in hosts:raise ValueError('Хост не включён в список обхода')
        conn=PinnedHTTPS(u.hostname,addresses(u.hostname)[0])
        try:
            conn.request('GET',(u.path or '/')+('?' +u.query if u.query else ''),headers={'User-Agent':AGENT,'Accept':'text/html,text/plain;q=0.8','Accept-Encoding':'identity'})
            response=conn.getresponse();headers={k.lower():v for k,v in response.getheaders()}
            if response.status in (301,302,303,307,308):
                return safe,response.status,headers,b''
            if headers.get('content-encoding','identity').lower() not in ('','identity'):raise ValueError('Сжатый ответ не принимается')
            if int(headers.get('content-length','0'))>MAX_BYTES:raise ValueError('Страница слишком большая')
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError('Страница слишком большая')
            return safe,response.status,headers,raw
        finally:conn.close()
    raise ValueError('Слишком много перенаправлений')

class Page(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.links=[];self.title=[];self.in_title=False;self.noindex=False;self.nofollow=False;self.description='';self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript','nav','footer'):self.skip+=1
        if tag=='title':self.in_title=True
        if tag=='meta':
            if a.get('name','').lower() in ('robots','nuvorabot'):
                value=a.get('content','').lower();self.noindex|='noindex' in value or 'none' in value;self.nofollow|='nofollow' in value or 'none' in value
            if a.get('name','').lower()=='description':self.description=a.get('content','')
        if tag=='a' and a.get('href') and 'nofollow' not in a.get('rel','').lower().split():self.links.append(a['href'])
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag in ('script','style','noscript','nav','footer'):self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if self.in_title:self.title.append(data)
        if not self.skip:self.parts.append(data)

def crawl(seeds,hosts,index=None,limit=30,delay=1.0,report=print):
    hosts={h.encode('idna').decode().lower().rstrip('.') for h in hosts}
    if not hosts:raise ValueError('Укажи разрешённые хосты')
    index=index or Index();queue=deque(seeds);seen=set();robots={};last={};count=0
    while queue and len(seen)<max(1,min(500,limit)):
        url=safe_url(queue.popleft())
        if not url or url in seen:continue
        seen.add(url);host=urlsplit(url).hostname
        if host not in hosts:continue
        try:
            if host not in robots:
                robot=RobotFileParser();robot_url='https://'+host+'/robots.txt'
                _,code,_,raw=fetch(robot_url,hosts)
                if code in (404,410):robot.parse([])
                elif code==200:robot.parse(raw.decode('utf-8','replace').splitlines())
                else:raise ValueError('robots.txt недоступен: обход запрещён')
                robots[host]=robot;last[host]=time.monotonic()
            robot=robots[host]
            if not robot.can_fetch(AGENT,url):report('robots: пропущено '+url);continue
            pause=max(1.0,delay,float(robot.crawl_delay(AGENT) or 0))
            if pause>30:report('слишком большой crawl-delay: '+host);continue
            remaining=pause-(time.monotonic()-last.get(host,0))
            if remaining>0:time.sleep(remaining)
            final,code,headers,raw=fetch(url,hosts);last[host]=time.monotonic()
            if code in (301,302,303,307,308):
                target=safe_url(urljoin(url,headers.get('location','')))
                if target and target not in seen:queue.append(target)
                continue
            # A redirect changes the robots authority/path; re-queue, do not index unchecked.
            if final!=url:queue.append(final);continue
            if code!=200:report(str(code)+': '+url);continue
            if 'noindex' in headers.get('x-robots-tag','').lower():index.remove(url);continue
            if 'text/html' not in headers.get('content-type',''):continue
            parser=Page();parser.feed(raw.decode('utf-8','replace'))
            if parser.noindex:index.remove(url);continue
            index.add(url,' '.join(parser.title),' '.join(parser.parts),parser.description);count+=1;report('индекс: '+url)
            if not parser.nofollow and 'nofollow' not in headers.get('x-robots-tag','').lower():
                for link in parser.links[:200]:
                    target=safe_url(urljoin(url,link))
                    if target and urlsplit(target).hostname in hosts and target not in seen and len(queue)<2000:queue.append(target)
        except (OSError,ValueError,http.client.HTTPException) as error:report('пропуск '+url+': '+str(error))
    return count
