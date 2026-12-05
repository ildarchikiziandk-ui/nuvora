from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import os
root=Path(os.environ['NV_FORMS_ARTIFACTS']);url=os.environ['NV_FORMS_TEST_URL'];errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844});page.on('pageerror',lambda e:errors.append(str(e)))
    assert page.goto(url+'/yayandikbot').status==200
    form=page.locator('form[action="/yayandikbot"]')
    assert form.locator('input').count()==3
    for width in (320,390,768,1440):
        page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(root/'ai-signup-mobile.png'),full_page=True)
    form.locator('[name=name]').fill('Яндик | Nuvora');form.locator('[name=username]').fill('yandik_ai');form.locator('[name=password]').fill('synthetic-pass123')
    form.get_by_role('button',name='Создать ИИ-аккаунт').click();page.wait_for_url(url+'/')
    page.goto(url+'/profile/yandik_ai');expect(page.locator('[aria-label="ИИ"]').first).to_be_visible()
    assert page.goto(url+'/yayandikbot').status==410
    expect(page.get_by_text('Регистрация закрыта')).to_be_visible()
    assert not errors,errors
    print('AI signup browser: 3 fields, four widths, automatic login, visible AI badge, closed after success; no JS errors.')
    browser.close()
