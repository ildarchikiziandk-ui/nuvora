"""Atomic global-experience release. Private server edits require exact matching context."""
from pathlib import Path
import difflib
import re
import soft_light_update as soft
up=soft.up
BASE='5a7b4611694c6b33aa19ec9dbbdd656844124ca3'
up.BASE=BASE
up.KNOWN_RELEASES=(BASE,'9b17664c5e6975e601fe7f19a7171b849348823f')
up.installed_base=lambda:BASE
up.PACKAGE_NAME='Nuvora: плавный интерфейс, игры и глобальная подготовка'
up.SUCCESS_MESSAGE='Обновление сайта установлено. Модели перевода, поиска и Нувы подключаются отдельной проверяемой установкой; юридический запуск не объявлен.'
up.LIVE_CHECKS=[('/healthz',{200}),('/',{200}),('/login',{200}),('/register',{200}),('/play',{302,303,307}),('/static/packs/z_design/design.css',{200})]
SUPPORT_FILES=('deploy/local_translator/requirements.txt', 'deploy/search/compose.yml', 'deploy/search/settings.example.yml', 'tools/i18n_extract.py')
FILES=('deploy/local_translator/prepare_madlad.py', 'deploy/local_translator/requirements.txt', 'deploy/local_translator/server.py', 'deploy/prepare_global_services.py', 'deploy/search/compose.yml', 'deploy/search/settings.example.yml', 'deps.py', 'i18n/en.json', 'main.py', 'packs/discover/__init__.py', 'packs/discover/routes.py', 'packs/global_launch/__init__.py', 'packs/online/__init__.py', 'packs/online/engine.py', 'packs/v3/events.py', 'packs/z_design/__init__.py', 'routers/explore.py', 'routers/posts.py', 'routers/translation.py', 'services/age_assurance.py', 'services/age_cohorts.py', 'services/content_translation.py', 'services/feed.py', 'services/i18n.py', 'services/nuvora_search.py', 'services/prefs.py', 'services/recommend.py', 'services/timezones.py', 'services/translation_provider.py', 'static/discover/search.js', 'static/js/app.js', 'static/js/more.js', 'static/js/translation.js', 'static/packs/online/games.css', 'static/packs/online/games.js', 'static/packs/z_design/design.css', 'static/packs/z_design/design.js', 'static/sw.js', 'templates/admin.html', 'templates/age_reviews_v2.html', 'templates/base.html', 'templates/bookmarks.html', 'templates/discover/search.html', 'templates/global_launch/announcement.html', 'templates/global_launch/readiness.html', 'templates/home.html', 'templates/landing.html', 'templates/online/lobby.html', 'templates/online/room.html', 'templates/packs/v3/games.html', 'templates/packs/v3/slot_home.html', 'templates/partials/macros.html', 'templates/partials/mobile_menu.html', 'templates/post_stats.html', 'templates/profile.html', 'templates/shop.html', 'templates/tasks.html', 'templates/v4/home_entry.html', 'tools/complete_locales.py', 'tools/i18n_extract.py')

def contextual(current,base,target,name):
    """Apply disjoint edits even when git groups nearby private changes in one hunk.

    Every changed segment must match with its unchanged neighbours exactly once.
    Never choose the release side over a conflicting server edit.
    """
    lines=base.splitlines(keepends=True);new=target.splitlines(keepends=True)
    result=current
    for tag,a,b,c,d in reversed(difflib.SequenceMatcher(None,lines,new,autojunk=False).get_opcodes()):
        if tag=='equal':continue
        found=False
        for context in (3,2,1):
            lo=max(0,a-context);hi=min(len(lines),b+context)
            before=b''.join(lines[lo:a]);after=b''.join(lines[b:hi])
            needle=before+b''.join(lines[a:b])+after
            replacement=before+b''.join(new[c:d])+after
            if needle and result.count(needle)==1:
                result=result.replace(needle,replacement,1);found=True;break
        if not found:raise RuntimeError(f'Правка пересекается с серверной: {name}. Рабочий сайт не изменён; требуется объединить этот участок.')
    return result

def prepare_home(current,base,target):
    """Two explicit UI edits, independent of the private feed composition."""
    expected=base.replace(b'{% block content %}',b'{% block content %}\n<h1 class="nv-feed-title">'+ 'Твоя лента'.encode()+b'</h1>',1).replace(b'href="/explore"',b'href="/search"')
    if expected!=target:
        raise RuntimeError('Изменился состав обновления templates/home.html; сайт не изменён.')
    text=current.decode('utf-8')
    blocks=list(re.finditer(r'{%\s*block\s+content\s*%}',text))
    if len(blocks)!=1:
        raise RuntimeError('Не найден единственный блок ленты templates/home.html; сайт не изменён.')
    if not re.search(r'class=[\'"][^\'"]*\bnv-feed-title\b',text) and not re.search(r'<h[1-6]\b[^>]*>\s*Твоя лента\s*</h[1-6]>',text):
        at=blocks[0].end()
        text=text[:at]+'\n<h1 class="nv-feed-title">Твоя лента</h1>'+text[at:]
    text=re.sub(r"\bhref=(['\"])/explore\1",lambda m:'href='+m[1]+'/search'+m[1],text)
    return text.encode('utf-8')


def prepare(current,target,name,baseline):
    if current==target:return target
    original=up.revision_file(BASE,name)
    if current is None:
        if original is not None and name not in SUPPORT_FILES:raise RuntimeError(f'Пропал установленный файл {name}; сайт не изменён.')
        return target
    if original is None:raise RuntimeError(f'Новый файл {name} уже существует с другими правками; сайт не изменён.')
    if current==original:return target
    if name=='templates/home.html':return prepare_home(current,original,target)
    try:return up.merge(current,original,target,name)
    except RuntimeError:return contextual(current,original,target,name)

up.prepare=prepare
up.FILES=FILES
base_smoke=soft.smoke

def smoke(folder,pending):
    previous=up.check
    def checked(port,paths,*args,**kwargs):
        previous(port,paths,*args,**kwargs)
        if port!=8000 and kwargs.get('headers',{}).get('Cookie'):
            previous(port,[('/play',{200}),('/admin/global-readiness',{200}),('/find',{200}),
                           ('/explore',{404}),('/leaderboard',{404}),('/events',{404})],*args,**kwargs)
    up.check=checked
    try:base_smoke(folder,pending)
    finally:up.check=previous
up.smoke=smoke

if __name__=='__main__':soft.main()
