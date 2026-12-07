/* Перевод выбранного объекта: оригинал не меняется, внешний запрос только по кнопке. */
(function () {
  'use strict';
  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (className) element.className = className;
    return element;
  }
  document.addEventListener('click', async function (event) {
    const trigger = event.target.closest('[data-translate-kind]');
    if (!trigger) return;
    event.preventDefault();
    const kind = trigger.dataset.translateKind;
    const objectId = Number(trigger.dataset.translateId);
    if (!Number.isSafeInteger(objectId) || objectId < 1) return;
    const dialog = node('dialog', '', 'translation-dialog');
    dialog.setAttribute('aria-label', 'Перевод');
    const title = node('h2', 'Перевод');
    const notice = node('p', 'Проверяем переводчик…', 'small muted');
    let externalConsent = false;
    const note = node('p', 'Оригинал остаётся без изменений.', 'tiny muted');
    const label = node('label', 'Язык перевода', 'field');
    const target = node('select');
    [['ru', 'Русский'], ['en', 'English'], ['kk', 'Қазақша'], ['be', 'Беларуская']].forEach(function (entry) {
      const option = node('option', entry[1]);
      option.value = entry[0];
      target.appendChild(option);
    });
    target.value = ['ru', 'en', 'kk', 'be'].includes(document.documentElement.lang) ? document.documentElement.lang : 'ru';
    label.appendChild(target);
    const sourceLabel = node('label', 'Исходный язык', 'field');
    const source = node('select');
    [['', 'Определить автоматически'], ['ru', 'Русский'], ['en', 'English'], ['kk', 'Қазақша'], ['be', 'Беларуская']].forEach(function (entry) {
      const option = node('option', entry[1]); option.value = entry[0]; source.appendChild(option);
    });
    sourceLabel.appendChild(source);
    const output = node('div', '', 'translation-output');
    output.setAttribute('aria-live', 'polite');
    const row = node('div', '', 'row wrap');
    const submit = node('button', 'Перевести', 'btn');
    submit.disabled = true;
    submit.type = 'button';
    const close = node('button', 'Закрыть', 'btn soft');
    close.type = 'button';
    close.addEventListener('click', function () { dialog.close(); });
    dialog.addEventListener('close', function () { dialog.remove(); });
    submit.addEventListener('click', async function () {
      submit.disabled = true;
      target.disabled = true;
      source.disabled = true;
      output.textContent = 'Переводим…';
      try {
        let result;
        for (let attempt = 0; attempt < 18; attempt++) {
          if (!dialog.isConnected) return;
          const response = await fetch('/translate/content', {
            method: 'POST', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
            body: JSON.stringify({kind: kind, object_id: objectId, target: target.value, source: source.value || null, external_consent: externalConsent})
          });
          result = await response.json();
          if (!dialog.isConnected) return;
          if (!response.ok || !result.ok) throw new Error(result.error || 'Не удалось выполнить перевод. Попробуйте позже.');
          if (!result.pending) break;
          output.textContent = 'Перевод готовится в фоне. Оригинал доступен.';
          await new Promise(resolve => setTimeout(resolve, 10000));
        }
        if (!dialog.isConnected || result.pending) return;
        // Only HTML escaped and formatted by Nuvora; provider text is never inserted as HTML.
        if (typeof result.translation_html === "string") output.innerHTML = result.translation_html;
        else output.textContent = result.translation;
        output.lang = result.target;
        note.textContent = 'Машинный перевод может содержать ошибки.';
      } catch (error) {
        if (dialog.isConnected) output.textContent = error.message || 'Не удалось выполнить перевод. Попробуйте позже.';
      } finally {
        submit.disabled = false;
        target.disabled = false;
        source.disabled = false;
      }
    });
    row.append(submit, close);
    dialog.append(title, notice, sourceLabel, label, row, output, note);
    document.body.appendChild(dialog);
    dialog.showModal();
    close.focus();
    try {
      const response = await fetch('/translate/info', {credentials: 'same-origin', cache: 'no-store'});
      if (!response.ok) throw new Error();
      const info = await response.json();
      if (!dialog.isConnected) return;
      if (!info.configured) { notice.textContent = 'Переводчик ещё не подключён.'; return; }
      externalConsent = !info.local;
      notice.textContent = info.local ? 'Текст переводится на сервере Nuvora.' : 'Выбранный текст будет отправлен в Яндекс Переводчик. Весь чат не передаётся.';
      submit.textContent = info.local ? 'Перевести' : 'Перевести через Яндекс';
      submit.disabled = false;
    } catch (_) {
      if (dialog.isConnected) notice.textContent = 'Не удалось подключиться к переводчику.';
    }
  });
})();

/* Automatic translation is local-only, lazy and single-flight; never blocks the feed. */
(()=>{'use strict';if(!window.APP?.user||window.APP.prefs?.auto_translate===false)return;
const lang=document.documentElement.lang;if(!['ru','en','kk','be','de','fr','es','it','pt','pl','nl','sv','fi','da'].includes(lang))return;
const observed=new WeakSet(),queue=new Set(),memo=new Map();let busy=false,ready=false;
const observer=new IntersectionObserver(entries=>{for(const entry of entries){if(entry.isIntersecting){queue.add(entry.target);pump()}else queue.delete(entry.target)}},{rootMargin:'80px'});
function scan(scope){scope.querySelectorAll('[data-auto-post-id]').forEach(node=>{if(!observed.has(node)){observed.add(node);observer.observe(node)}})}
async function pump(){if(busy||!ready||document.hidden)return;const node=queue.values().next().value;if(!node)return;queue.delete(node);if(!node.isConnected)return pump();busy=true;
const id=Number(node.dataset.autoPostId),key=id+':'+lang+':'+node.textContent;try{let result=memo.get(key);if(!result){const r=await fetch('/translate/content',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind:'post',object_id:id,target:lang})});if(!r.ok)throw Error();const data=await r.json();if(!data.ok)throw Error();if(data.pending){node._nvTranslationRetries=(node._nvTranslationRetries||0)+1;if(node._nvTranslationRetries<=18)setTimeout(()=>{if(node.isConnected){queue.add(node);pump()}},10000);return}result=data;memo.set(key,result);while(memo.size>150)memo.delete(memo.keys().next().value)}
if(node.isConnected&&!result.skipped&&result.translation.trim()!==node.textContent.trim()){const box=document.createElement('div');box.className='auto-translation';const text=document.createElement('div');text.className='post-text';if(typeof result.translation_html==='string')text.innerHTML=result.translation_html;else text.textContent=result.translation;const toggle=document.createElement('button');toggle.type='button';toggle.className='btn ghost sm';toggle.textContent=lang==='ru'?'Показать оригинал':'Show original';toggle.onclick=()=>{node.hidden=!node.hidden;text.hidden=!text.hidden};box.append(text,toggle);node.after(box);node.hidden=true}observer.unobserve(node);
}catch(_){/* Original stays readable. Explicit translation remains available. */}finally{busy=false;pump()}}
fetch('/translate/info',{credentials:'same-origin'}).then(r=>r.json()).then(data=>{ready=!!(data.local&&data.configured);if(ready){scan(document);document.addEventListener('app:content',()=>scan(document));document.addEventListener('visibilitychange',pump)}}).catch(()=>{});
})();
