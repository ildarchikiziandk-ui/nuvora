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
        const response = await fetch('/translate/content', {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: JSON.stringify({kind: kind, object_id: objectId, target: target.value, source: source.value || null, external_consent: externalConsent})
        });
        const result = await response.json();
        if (!dialog.isConnected) return;
        if (!response.ok || !result.ok) throw new Error(result.error || 'Не удалось выполнить перевод. Попробуйте позже.');
        // Ответ внешнего API — обычный текст, никогда HTML.
        output.textContent = result.translation;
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
