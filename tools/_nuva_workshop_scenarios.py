from playwright.sync_api import sync_playwright,expect
import os
from pathlib import Path
url=os.environ['NV_FORMS_TEST_URL'];folder=Path(os.environ['NV_FORMS_ARTIFACTS']);errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844});page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url+'/login');page.locator('[name=username]').fill('preview');page.locator('[name=password]').fill('preview-password');page.locator('form[action="/login"] button.btn').first.click();page.wait_for_url(url+'/')
    page.goto(url+'/ai/workshop')
    for width in (320,390,768,1440):
        page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(folder/'nuva-workshop-mobile.png'),full_page=True)
    page.locator('#nuva-title').fill('Работа Нувы');page.locator('#nuva-content').fill('# Тема\nЭто проверка.\n\n# Вывод\nФайл создан инструментом.')
    for kind in ('docx','pptx','py'):
        page.locator('#nuva-kind').select_option(kind,force=True)
        if kind=='py':page.locator('#nuva-content').fill('print(2+2)')
        page.get_by_role('button',name='Создать файл',exact=True).click()
        link=page.get_by_role('link',name='Скачать созданный файл');expect(link).to_be_visible()
        response=page.request.get(url+link.get_attribute('href'));assert response.status==200
        assert response.body().startswith(b'PK') if kind!='py' else b'print(2+2)' in response.body()
    page.get_by_role('button',name='Запустить Python',exact=True).click()
    expect(page.locator('#nuva-result')).not_to_have_text('Выполняется…',timeout=15000)
    assert '4' in page.locator('#nuva-result').inner_text() or 'изоляц' in page.locator('#nuva-result').inner_text() or 'Изолированный' in page.locator('#nuva-result').inner_text()
    assert not errors,errors
    print('Nuva workshop: DOCX/PPTX/PY downloads, private session, four widths, Python execution or safe refusal; no JS errors.')
    browser.close()
