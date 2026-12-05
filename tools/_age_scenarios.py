from playwright.sync_api import sync_playwright
from pathlib import Path
import json,re,os,tempfile
root=Path(os.environ.get('NV_FORMS_ARTIFACTS') or tempfile.mkdtemp(prefix='nv-age-browser-'))
BASE_URL=os.environ.get('NV_FORMS_TEST_URL','http://127.0.0.1:8077')
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    ctx=browser.new_context(viewport={'width':390,'height':844});ctx.add_init_script("localStorage.setItem('nv_cookie_ok','1')")
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE_URL+'/login');page.locator('[name=username]').fill('preview');page.locator('[name=password]').fill('preview-password')
    page.locator('form[action="/login"] button.btn').first.click();page.wait_for_url(BASE_URL+'/')
    response=page.request.post(BASE_URL+'/post/create',form={'content':'Мне 13 лет.'},headers={'Origin':BASE_URL+'','X-Requested-With':'fetch'})
    assert response.status==200
    page.goto(BASE_URL+'/admin/age-reviews?username=preview')
    subject=page.locator('.age-review-person');assert subject.count()==1
    assert '13 лет' in subject.inner_text() and 'ограниченная' in subject.inner_text()
    assert 'Возраст из даты' in subject.inner_text() and '2000-01-15' not in page.content()
    for width in [320,390,768,1440]:
        page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(root/'age-estimate-admin.png'),full_page=True)
    subject.locator('summary').click();subject.get_by_role('button',name='Предложить уточнить возраст').click()
    assert 'Уточнение уже предложено' in page.content()
    page.request.post(BASE_URL+'/post/create',form={'content':'Мне 30 лет.'},headers={'Origin':BASE_URL+'','X-Requested-With':'fetch'})
    page.goto(BASE_URL+'/admin/age-reviews?username=preview')
    assert 'Не определён' in page.locator('.age-review-person').inner_text()
    assert 'Есть противоречия' in page.locator('.age-review-person').inner_text()
    other=browser.new_context();visitor=other.new_page()
    assert visitor.goto(BASE_URL+'/admin/age-reviews?username=preview').status==403
    assert not errors,errors
    print(json.dumps({'estimate_display':'13','contradiction':'no estimate','private_date':'not exposed','anonymous_access':403,'widths':[320,390,768,1440],'errors':errors},ensure_ascii=False))
    browser.close()
