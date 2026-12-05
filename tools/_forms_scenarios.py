from playwright.sync_api import sync_playwright
from pathlib import Path
import json,re,os,tempfile
root=Path(os.environ.get('NV_FORMS_ARTIFACTS') or tempfile.mkdtemp(prefix='nv-forms-check-'))
BASE_URL=os.environ.get('NV_FORMS_TEST_URL','http://127.0.0.1:8077')
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    ctx=browser.new_context(viewport={'width':390,'height':844})
    ctx.add_init_script("localStorage.setItem('nv_cookie_ok','1')")
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE_URL+'/register')
    assert page.locator('form[data-nv-wizard]').count()==1
    assert page.locator('[name=name]').is_visible() and not page.locator('[name=email]').is_visible()
    page.get_by_role('button',name='Далее',exact=True).click()
    assert page.locator('[name=username]').is_visible()
    assert page.locator('.nv-step-error').inner_text()
    page.locator('[name=name]').fill('Проверка')
    page.locator('[name=username]').fill('new_person')
    page.get_by_role('button',name='Далее',exact=True).click()
    page.locator('[name=email]').fill('not-an-email')
    page.get_by_role('button',name='Далее',exact=True).click()
    assert page.locator('[name=email]').is_visible()
    page.locator('[name=email]').fill('new_person@example.com')
    page.get_by_role('button',name='Далее',exact=True).click()
    page.locator('[name=password]').fill('Strong-password12')
    page.locator('[name=confirm_password]').fill('different123')
    page.get_by_role('button',name='Далее',exact=True).click()
    assert 'не совпадают' in page.locator('.nv-step-error').inner_text()
    page.locator('[name=confirm_password]').fill('Strong-password12')
    page.get_by_role('button',name='Далее',exact=True).click()
    page.get_by_role('button',name=re.compile('Дата рождения:')).click()
    dialog=page.locator('dialog.nv-picker')
    assert dialog.is_visible()
    dialog.get_by_role('listbox',name='Год',exact=True).get_by_role('option',name='2000',exact=True).click()
    dialog.get_by_role('listbox',name='Месяц',exact=True).get_by_role('option',name='янв.',exact=True).click()
    dialog.get_by_role('listbox',name='День',exact=True).get_by_role('option',name='15',exact=True).click()
    dialog.get_by_role('button',name='Готово',exact=True).click()
    assert page.locator('[name=birth_date]').input_value()=='2000-01-15'
    page.get_by_role('button',name='Далее',exact=True).click()
    page.get_by_role('button',name=re.compile('Часовой пояс:')).click()
    dialog=page.locator('dialog.nv-picker')
    dialog.get_by_role('searchbox').fill('красноярск')
    dialog.get_by_role('option',name=re.compile('Красноярск')).click()
    assert page.locator('[name=tz_key]').input_value()=='krasnoyarsk'
    page.get_by_role('button',name='Назад',exact=True).click()
    assert page.locator('[name=birth_date]').input_value()=='2000-01-15'
    page.get_by_role('button',name='Назад',exact=True).click()
    assert page.locator('[name=password]').input_value()=='Strong-password12'
    assert not page.evaluate("JSON.stringify({...localStorage,...sessionStorage}).includes('Strong-password12')")
    page.get_by_role('button',name='Далее',exact=True).click()
    page.get_by_role('button',name='Далее',exact=True).click()
    page.get_by_role('button',name='Далее',exact=True).click()
    page.locator('#agree-all').check()
    page.get_by_role('button',name='Зарегистрироваться',exact=True).click()
    page.wait_for_url(lambda url:'/register' not in url)
    assert not page.locator('form[action="/register"]').count()
    # Dynamic, multiple and grouped selectors; no page reload needed.
    page.evaluate("""() => {
      const area=document.createElement('div');area.id='test-controls';
      area.innerHTML='<label class="field"><span>Любимые темы</span><select id="multi" multiple><optgroup label="Доступно"><option value="a">Альфа</option><option value="b">Бета</option></optgroup><option value="c" disabled>Недоступно</option></select></label><label class="field"><span>Тест времени</span><input id="clock" type="time" value="09:30"></label><label class="field"><span>Цвет проверки</span><input id="tint" type="color" value="#2563eb"></label>';
      document.getElementById('main').append(area);
    }""")
    page.get_by_role('button',name=re.compile('Любимые темы:')).click()
    dialog=page.locator('dialog.nv-picker')
    assert dialog.get_by_role('option',name='Недоступно',exact=True).is_disabled()
    dialog.get_by_role('option',name='Альфа',exact=True).click()
    dialog.get_by_role('option',name='Бета',exact=True).click()
    dialog.get_by_role('button',name='Готово',exact=True).click()
    assert page.locator('#multi').evaluate('(n)=>[...n.selectedOptions].map(x=>x.value)')==['a','b']
    page.get_by_role('button',name=re.compile('Тест времени:')).click()
    dialog=page.locator('dialog.nv-picker')
    dialog.get_by_role('listbox',name='Часы',exact=True).get_by_role('option',name='17',exact=True).click()
    dialog.get_by_role('listbox',name='Минуты',exact=True).get_by_role('option',name='45',exact=True).click()
    dialog.get_by_role('button',name='Готово',exact=True).click()
    assert page.locator('#clock').input_value()=='17:45'
    page.get_by_role('button',name=re.compile('Цвет проверки:')).click()
    dialog=page.locator('dialog.nv-picker')
    dialog.get_by_role('textbox',name='Цвет HEX').fill('#a16207')
    dialog.get_by_role('button',name='Готово',exact=True).click()
    assert page.locator('#tint').input_value()=='#a16207'
    # Changing a list programmatically keeps its visible value in sync.
    page.evaluate("document.getElementById('multi').selectedIndex=0")
    assert '1' in page.get_by_role('button',name=re.compile('Любимые темы:')).inner_text()
    page.evaluate("document.getElementById('clock').value='13:25'")
    assert '13:25' in page.get_by_role('button',name=re.compile('Тест времени:')).inner_text()
    page.get_by_role('button',name=re.compile('Тест времени:')).click();page.keyboard.press('Escape')
    assert not page.locator('dialog.nv-picker').count()
    assert not errors,errors
    print(json.dumps({'registration':'complete','back_keeps_values':True,'password_storage':'none','date':'custom','time':'custom','color':'custom','dynamic_multiple_select':'OK','javascript_errors':errors},ensure_ascii=False))
    browser.close()
