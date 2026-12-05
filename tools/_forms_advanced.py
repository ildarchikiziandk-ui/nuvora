from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import json,re,os,tempfile
root=Path(os.environ.get('NV_FORMS_ARTIFACTS') or tempfile.mkdtemp(prefix='nv-forms-check-'))
BASE_URL=os.environ.get('NV_FORMS_TEST_URL','http://127.0.0.1:8077')
errors=[]
COUNTRY='''
const form=document.querySelector('form[action="/register"]');
if(form){
 const label=document.createElement('label');label.className='field';
 label.innerHTML='<span>Страна проживания</span><select name="country" required><option value="">Выберите страну</option><option value="RU">Россия</option><option value="KZ">Казахстан</option><option value="BY">Беларусь</option></select>';
 form.querySelector('[name=tz_key]').closest('label').before(label);
 const hidden=document.createElement('input');hidden.type='hidden';hidden.name='legal_version';hidden.value='private-server-version';form.append(hidden);
 const transfer=document.createElement('label');transfer.className='check';transfer.innerHTML='<input name="transfer" type="checkbox" value="1"><span>Отдельное согласие на передачу</span>';
 form.querySelector('.agree-list').append(transfer);
 form.country.addEventListener('change',()=>{window.countryChanges=(window.countryChanges||0)+1;form.transfer.required=form.country.value!=='RU'});
}
'''
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    ctx=browser.new_context(viewport={'width':390,'height':844})
    ctx.add_init_script("localStorage.setItem('nv_cookie_ok','1')")
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    def intercept(route):
        response=route.fetch();route.fulfill(response=response,body=COUNTRY+'\n'+response.text())
    page.route('**/packs/forms/controls.js*',intercept)
    submits=[];page.on('request',lambda r:submits.append(r.post_data) if r.method=='POST' and r.url.endswith('/register') else None)
    page.goto(BASE_URL+'/register')
    for width in [320,390,768,1440]:
        page.set_viewport_size({'width':width,'height':844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(root/'registration-step-one.png'),full_page=True)
    page.locator('[name=name]').fill('Проверка страны');page.locator('[name=username]').fill('country_person')
    page.get_by_role('button',name='Далее',exact=True).click();page.locator('[name=email]').fill('country_person@example.com')
    page.get_by_role('button',name='Далее',exact=True).click();page.locator('[name=password]').fill('Strong-password12');page.locator('[name=confirm_password]').fill('Strong-password12')
    page.get_by_role('button',name='Далее',exact=True).click()
    assert not submits
    page.get_by_role('button',name=re.compile('Страна проживания:')).click()
    dialog=page.locator('dialog.nv-picker')
    page.evaluate("document.documentElement.dataset.theme='dark'")
    for width in [320,390,768,1440]:
        page.set_viewport_size({'width':width,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
        assert dialog.bounding_box()['width']<=width
    page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(root/'country-picker-dark.png'))
    dialog.get_by_role('option',name='Казахстан',exact=True).click()
    assert page.locator('[name=country]').input_value()=='KZ' and page.evaluate('countryChanges')==1
    assert page.locator('[name=transfer]').evaluate('(n)=>n.required')
    assert page.locator('[name=country]').evaluate('(n)=>getComputedStyle(n).display')=='none'
    page.get_by_role('button',name=re.compile('Дата рождения:')).click()
    dialog=page.locator('dialog.nv-picker');dialog.get_by_role('listbox',name='Год',exact=True).get_by_role('option',name='2004',exact=True).click()
    dialog.get_by_role('button',name='Готово',exact=True).click()
    page.get_by_role('button',name='Далее',exact=True).click();page.get_by_role('button',name='Далее',exact=True).click()
    page.locator('#agree-all').check();page.get_by_role('button',name='Зарегистрироваться',exact=True).click();page.wait_for_url(lambda u:'/register' not in u)
    from urllib.parse import parse_qs
    sent=parse_qs(submits[0]);assert sent['country']==['KZ'] and sent['transfer']==['1'] and sent['legal_version']==['private-server-version']
    page.goto(BASE_URL+'/signup/finish')
    assert page.locator('form[data-nv-wizard]').count()==1
    assert page.locator('.nv-step-progress').get_attribute('aria-valuemax')=='4'
    # Proper calendar rules, cancellation, disabled options and form reset outside the wizard.
    page.evaluate('''() => {const a=document.createElement('form');a.id='extras';a.innerHTML='<label class="field"><span>Високосная дата</span><input id="leap" type="date" value="2024-02-29" min="2020-01-01" max="2025-12-31"></label><label class="field"><span>Выбор для сброса</span><select id="reset-select"><option value="a">Первый</option><option value="b">Второй</option></select></label><button type="reset">Сбросить тест</button>';document.body.append(a)}''')
    page.get_by_role('button',name=re.compile('Високосная дата:')).click();dialog=page.locator('dialog.nv-picker')
    assert dialog.get_by_role('listbox',name='День',exact=True).get_by_role('option',name='30',exact=True).is_disabled()
    dialog.get_by_role('listbox',name='Год',exact=True).get_by_role('option',name='2025',exact=True).click()
    assert dialog.get_by_role('listbox',name='День',exact=True).get_by_role('option',name='29',exact=True).is_disabled()
    dialog.get_by_role('button',name='Назад',exact=True).click();assert page.locator('#leap').input_value()=='2024-02-29'
    page.get_by_role('button',name=re.compile('Выбор для сброса:')).click();page.locator('dialog').get_by_role('option',name='Второй',exact=True).click()
    page.get_by_role('button',name='Сбросить тест',exact=True).click()
    expect(page.get_by_role('button',name=re.compile('Выбор для сброса:'))).to_contain_text('Первый')
    page.get_by_role('button',name=re.compile('Выбор для сброса:')).click();page.keyboard.press('Escape')
    assert not page.locator('dialog.nv-picker').count()
    page.emulate_media(reduced_motion='reduce')
    page.get_by_role('button',name=re.compile('Високосная дата:')).click()
    assert page.locator('.nv-picker-panel').evaluate('(n)=>getComputedStyle(n).animationName')=='none'
    assert not errors,errors
    print(json.dumps({'country_and_private_consents':'preserved','wizard_registration_posts':len(submits),'widths':[320,390,768,1440],'themes':['light','dark'],'signup_finish_steps':4,'leap_date_and_cancel':'OK','form_reset':'OK','reduced_motion':'OK','javascript_errors':errors},ensure_ascii=False))
    browser.close()
