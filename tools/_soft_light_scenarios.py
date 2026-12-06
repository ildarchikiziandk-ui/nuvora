"""Touch, saved glass settings, dark theme and Pro composer hand-off on a synthetic app."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os
base=os.environ['NV_SOFT_URL'];out=Path(os.environ['NV_SOFT_ARTIFACTS']);out.mkdir(exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox']);ctx=b.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
 ctx.add_init_script("localStorage.setItem('nv_cookie_ok','1');sessionStorage.setItem('nv_splash','1');sessionStorage.setItem('nv_season','1')")
 page=ctx.new_page();page.set_default_timeout(10000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(base+'/login');page.locator('input[name=username]').fill('preview');page.locator('input[name=password]').fill('preview-password');page.locator('form[action="/login"] button[type=submit],form[action="/login"] .btn').last.click();page.wait_for_url(base+'/');page.goto(base+'/?tab=foryou')
 page.screenshot(path=str(out/'feed.png'),full_page=False)
 assert page.locator('.mobile-top .logo img').get_attribute('src')=='/static/brand/nuvora.svg'
 assert page.locator('article.post').first.evaluate('(n)=>getComputedStyle(n).borderRadius')=='24px'
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.locator('article.post [data-menu]').first.tap();menu=page.locator('article.post .menu.open').first;menu.wait_for(state='visible');menu.locator('a,button').last.click(trial=True);page.keyboard.press('Escape')
 page.goto(base+'/settings?section=appearance');page.locator('#nv-glass-range').fill('0');assert not page.locator('html').evaluate('(n)=>n.classList.contains("nv-glass-on")')
 page.locator('#nv-glass-range').fill('35');page.locator('form[action="/design/glass"] button').click();assert page.locator('#nv-glass-range').input_value()=='35'
 page.locator('.nv-glass-settings').screenshot(path=str(out/'glass.png'))
 page.goto(base+'/ai/workshop');page.screenshot(path=str(out/'workshop.png'))
 selects=page.locator('select');assert selects.count()>0
 for i in range(selects.count()):assert not selects.nth(i).is_visible()
 # Real touch on the custom trigger, not select_option(force=True).
 trigger=page.locator('#nuva-kind + .nv-picker-trigger');trigger.tap();dialog=page.locator('dialog.nv-picker');assert dialog.is_visible();dialog.screenshot(path=str(out/'picker.png'));dialog.get_by_role('option').last.tap();assert not dialog.count()
 page.goto(base+'/pro/workspace');page.get_by_text('Создать материал',exact=True).click();page.locator('input[name=title]').fill('Мой материал');page.locator('textarea[name=content]').fill('Проверяем мастерскую.');page.locator('form[action="/pro/items"] button[type=submit],form[action="/pro/items"] button.btn').last.click();page.wait_for_url('**/pro/items/*');assert page.locator('#pro-editor').is_visible();page.locator('#pro-text').fill('Новая версия текста.');page.get_by_role('button',name='Сохранить версию',exact=True).click();page.get_by_role('button',name='Начать',exact=True).click();assert ':' in page.locator('#pro-clock').inner_text();page.screenshot(path=str(out/'editor.png'))
 page.goto(base+'/create?pro_draft='+page.url.rsplit('/',1)[-1]);page.wait_for_function("() => document.querySelector('textarea[name=content]')?.value==='Новая версия текста.'")
 page.goto(base+'/settings?section=appearance');page.evaluate("document.documentElement.dataset.theme='dark'");page.locator('.nv-glass-settings').screenshot(path=str(out/'dark.png'))
 # The first HTML response already contains the approved look, before JS runs.
 plain=b.new_context(viewport={'width':390,'height':844},java_script_enabled=False,storage_state=ctx.storage_state())
 raw=plain.new_page();raw.goto(base+'/');assert raw.locator('html').get_attribute('style').startswith('--nv-glass:')
 assert raw.locator('.mobile-top .logo img').get_attribute('src')=='/static/brand/nuvora.svg';plain.close()
 page.goto(base+'/?tab=foryou');active=page.locator('.mobile-nav a.active').first
 if active.count():assert active.evaluate('(n)=>getComputedStyle(n).backgroundColor')=='rgba(0, 0, 0, 0)'
 assert page.locator('article.post').first.evaluate('(n)=>getComputedStyle(n).backdropFilter')=='none'
 assert page.locator('.greet,#today-card').count()==0
 if active.count():assert active.evaluate('(n)=>getComputedStyle(n,"::before").content')=='none'
 page.goto(base+'/play');page.locator('form[action="/play/create"]').first.locator('button').click();page.wait_for_url('**/play/*');page.locator('#online-board button').first.wait_for();assert 'Ожидаем' in page.locator('#online-status').inner_text()
 page.goto(base+'/admin/global-readiness');assert page.get_by_role('heading',name='Глобальный запуск',exact=True).count()>0
 assert not errors,errors
 print(json.dumps({'mobile':'OK','touch_picker':'OK','glass_saved':'35%','dark':'OK','private_draft_to_composer':'OK','errors':errors},ensure_ascii=False));b.close()
