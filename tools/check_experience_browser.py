"""Optional Playwright integration check with its own synthetic localhost server.

Run: python tools/check_experience_browser.py
Requires Playwright and its Chromium browser, outside the server runtime requirements.
"""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json, tempfile, subprocess, sys, time, urllib.request
root=Path(tempfile.mkdtemp(prefix='nv-interface-check-'))
server=subprocess.Popen([sys.executable,str(Path(__file__).with_name('_experience_fixture.py'))],
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(40):
        if server.poll() is not None:raise RuntimeError('Preview server stopped')
        try:
            urllib.request.urlopen('http://127.0.0.1:8077/healthz',timeout=1).close();break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('Preview server did not start')
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
        context=browser.new_context(viewport={'width':390,'height':844},device_scale_factor=1)
        page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto('http://127.0.0.1:8077/login');page.locator('input[name=username]').fill('preview');page.locator('input[name=password]').fill('preview-password')
        page.locator('form[action="/login"] button[type=submit], form[action="/login"] button.btn').first.click();page.wait_for_url('http://127.0.0.1:8077/')
        page.evaluate("localStorage.setItem('nv_cookie_ok','1')")
        page.goto('http://127.0.0.1:8077/perspectives')
        overflow=[]
        for width in [320,390,768,1440]:
            page.set_viewport_size({'width':width,'height':900});page.wait_for_timeout(250)
            size=page.evaluate('({width:innerWidth, scroll:document.documentElement.scrollWidth})')
            if size['scroll']>size['width']+1:overflow.append(size)
        page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(root/'perspectives-mobile.png'),full_page=True)
        page.goto('http://127.0.0.1:8077/perspectives/1')
        assert 'Я бы сделал больше тихих' not in page.content()
        page.locator('textarea[name=text]').fill('Мне кажется, стоит начать с удобных переходов рядом со школами и парками.')
        page.get_by_role('button',name='Сохранить и открыть взгляды').click();page.wait_for_url('**/perspectives/1#views')
        assert 'Я бы сделал больше тихих' in page.content()
        page.screenshot(path=str(root/'perspective-open.png'),full_page=True)
        page.wait_for_timeout(500)
        mode=page.evaluate('NVMotion.mode')
        page.evaluate("""() => {const target=document.getElementById('main');for(let i=0;i<100;i++){const e=document.createElement('article');e.className='rk-answer card';e.textContent='Новый взгляд '+i;target.prepend(e)}}""")
        page.wait_for_timeout(50)
        assert page.evaluate('NVMotion.active')<=8
        page.wait_for_timeout(400);assert page.evaluate('NVMotion.active')==0
        page.emulate_media(reduced_motion='reduce');page.wait_for_timeout(80)
        assert page.evaluate('NVMotion.mode')=='off' and page.evaluate('NVMotion.active')==0
        page.evaluate("App.toast('Проверка без движения')");page.wait_for_timeout(40)
        assert page.evaluate("getComputedStyle(document.querySelector('.toast')).animationName")=='none'
        page.emulate_media(reduced_motion='no-preference');page.wait_for_timeout(80)
        assert page.evaluate('NVMotion.mode') in ('full','light')
        page.goto('http://127.0.0.1:8077/settings?section=accessibility')
        assert page.locator('#pref-motion_level').count()==1
        for choice in ['off','light','auto']:
            page.locator('#pref-motion_level').select_option(choice)
            page.locator('form[action="/settings/prefs/accessibility"] button').click()
            page.wait_for_timeout(150)
            assert page.evaluate('NVMotion.mode') == ('full' if choice=='auto' else choice)
        weak=browser.new_context(viewport={'width':390,'height':844})
        weak.add_cookies(context.cookies())
        weak.add_init_script("Object.defineProperty(navigator,'hardwareConcurrency',{get:()=>2})")
        weak_page=weak.new_page();weak_page.goto('http://127.0.0.1:8077/perspectives')
        assert weak_page.evaluate('NVMotion.mode')=='light'
        weak.close()
        slow=browser.new_context(viewport={'width':390,'height':844})
        slow.add_cookies(context.cookies())
        slow.add_init_script("const originalRAF=window.requestAnimationFrame.bind(window);window.requestAnimationFrame=callback=>originalRAF(()=>setTimeout(()=>callback(performance.now()),50))")
        slow_page=slow.new_page();slow_page.goto('http://127.0.0.1:8077/perspectives')
        slow_page.wait_for_timeout(600)
        assert slow_page.evaluate('NVMotion.mode')=='light'
        slow.close()
        page.goto('http://127.0.0.1:8077/?tab=foryou');page.wait_for_timeout(500)
        session=context.new_cdp_session(page);session.send('Emulation.setCPUThrottlingRate',{'rate':4})
        timings=page.evaluate("""() => new Promise(resolve=>{let last=0,start=0;const frames=[];function run(t){if(!start)start=t;if(last)frames.push(t-last);last=t;scrollBy(0,8);if(t-start<1800)requestAnimationFrame(run);else resolve(frames)}requestAnimationFrame(run)})""")
        timings.sort();stats={'frames':len(timings),'median_ms':round(timings[len(timings)//2],1),'p95_ms':round(timings[int(len(timings)*.95)],1)}
        assert not overflow,overflow
        assert not errors,errors
        print(json.dumps({'widths':[320,390,768,1440],'overflow':overflow,'motion':mode,'max_simultaneous':8,'reduced_motion':'OK','reveal_gate':'OK','errors':errors,'desktop_chromium_4x_cpu_scroll':stats},ensure_ascii=False))
        browser.close()
finally:
    server.terminate()
    try:server.wait(timeout=10)
    except subprocess.TimeoutExpired:server.kill();server.wait()
