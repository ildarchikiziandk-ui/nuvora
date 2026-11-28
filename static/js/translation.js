/* Перевод выбранного объекта: оригинал не меняется, внешний запрос только по кнопке. */
(function () {
  'use strict';
  function node(tag, value, className) {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (className) element.className = className;
    return element;
  }
  document.addEventListener('click', function (event) {
    const trigger = event.target.closest('[data-translate-kind]');
    if (!trigger) return;
    event.preventDefault();
    const kind = trigger.dataset.translateKind;
    const objectId = Number(trigger.dataset.translateId);
    if (!Number.isSafeInteger(objectId) || objectId < 1) return;
    const dialog = node('dialog', '', 'translation-dialog');
    dialog.setAttribute('aria-label', 'Перевод');
    const title = node('h2', 'Перевод');
    const notice = node('p', 'Выбранный текст будет отправлен в Яндекс Переводчик. Весь чат не передаётся.', 'small muted');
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
    const output = node('div', '', 'translation-output');
    output.setAttribute('aria-live', 'polite');
    const row = node('div', '', 'row wrap');
    const submit = node('button', 'Перевести через Яндекс', 'btn');
    submit.type = 'button';
    const close = node('button', 'Закрыть', 'btn soft');
    close.type = 'button';
    close.addEventListener('click', function () { dialog.close(); });
    dialog.addEventListener('close', function () { dialog.remove(); });
    submit.addEventListener('click', async function () {
      submit.disabled = true;
      target.disabled = true;
      output.textContent = 'Переводим…';
      try {
        const response = await fetch('/translate/content', {
          method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
          body: JSON.stringify({kind: kind, object_id: objectId, target: target.value, external_consent: true})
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
      }
    });
    row.append(submit, close);
    dialog.append(title, notice, label, row, output, note);
    document.body.appendChild(dialog);
    dialog.showModal();
    close.focus();
  });
})();
