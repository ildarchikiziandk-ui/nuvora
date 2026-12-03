'use strict';

if (typeof HTMLDialogElement !== 'undefined' && HTMLDialogElement.prototype.showModal) {
  const dialog = document.createElement('dialog');
  dialog.className = 'choice-sheet';
  dialog.setAttribute('aria-labelledby', 'lanka-choice-heading');

  const heading = document.createElement('h2');
  heading.id = 'lanka-choice-heading';
  const options = document.createElement('div');
  options.className = 'choice-options';
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'button secondary';
  close.textContent = 'Закрыть';
  close.addEventListener('click', () => dialog.close());
  dialog.append(heading, options, close);
  document.body.append(dialog);

  let opener;
  dialog.addEventListener('close', () => opener?.focus());
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right ||
        event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });

  function makeButton(text, handler, className = 'choice-option') {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = text;
    button.addEventListener('click', handler);
    return button;
  }

  const dateFormat = new Intl.DateTimeFormat('ru', {day: 'numeric', month: 'long', year: 'numeric'});
  const monthFormat = new Intl.DateTimeFormat('ru', {month: 'long', year: 'numeric'});
  function dateValue(date) {
    return [date.getFullYear(), date.getMonth() + 1, date.getDate()]
      .map((part, index) => String(part).padStart(index === 0 ? 4 : 2, '0')).join('-');
  }

  function storeValue(field, value) {
    field.value = value;
    field.dispatchEvent(new Event('input', {bubbles: true}));
    field.dispatchEvent(new Event('change', {bubbles: true}));
    dialog.close();
  }

  function optionsFor(field) {
    for (const option of field.options) {
      if (option.hidden) continue;
      const button = makeButton(option.textContent.trim(), () => storeValue(field, option.value));
      button.setAttribute('aria-pressed', String(option.selected));
      button.disabled = option.disabled || Boolean(option.closest('optgroup')?.disabled);
      options.append(button);
    }
    options.querySelector('[aria-pressed=true]:enabled')?.focus();
  }

  function calendarFor(field) {
    const selected = field.value;
    const today = new Date();
    const base = selected ? new Date(selected + 'T12:00:00') : today;
    let month = new Date(base.getFullYear(), base.getMonth(), 1);
    const toolbar = document.createElement('div');
    toolbar.className = 'calendar-header';
    const title = document.createElement('strong');
    title.setAttribute('aria-live', 'polite');
    const days = document.createElement('div');
    days.className = 'calendar-days';
    const changeMonth = delta => {
      month = new Date(month.getFullYear(), month.getMonth() + delta, 1);
      draw();
    };
    const previous = makeButton('‹', () => changeMonth(-1), 'calendar-step');
    const next = makeButton('›', () => changeMonth(1), 'calendar-step');
    previous.setAttribute('aria-label', 'Предыдущий месяц');
    next.setAttribute('aria-label', 'Следующий месяц');
    toolbar.append(previous, title, next);
    options.append(toolbar, days);
    if (!field.required) {
      options.append(makeButton('Очистить дату', () => storeValue(field, ''), 'button secondary'));
    }

    function draw() {
      title.textContent = monthFormat.format(month);
      days.replaceChildren();
      for (const label of ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']) {
        const node = document.createElement('span');
        node.textContent = label;
        days.append(node);
      }
      const offset = (month.getDay() + 6) % 7;
      for (let i = 0; i < offset; i++) days.append(document.createElement('span'));
      const count = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
      for (let day = 1; day <= count; day++) {
        const date = new Date(month.getFullYear(), month.getMonth(), day);
        const value = dateValue(date);
        const button = makeButton(day, () => storeValue(field, value), 'calendar-day');
        button.setAttribute('aria-label', dateFormat.format(date));
        button.setAttribute('aria-pressed', String(value === selected));
        if (value === dateValue(today)) button.setAttribute('aria-current', 'date');
        button.disabled = Boolean((field.min && value < field.min) || (field.max && value > field.max));
        days.append(button);
      }
    }

    draw();
    (days.querySelector('[aria-pressed=true]:enabled') || next).focus();
  }

  for (const field of document.querySelectorAll('select:not([multiple]), input[type=date]')) {
    if (field.tagName === 'SELECT' && field.size > 1) continue;
    const label = field.labels?.[0];
    const labelText = field.getAttribute('aria-label') ||
      [...(label?.childNodes || [])].filter(node => node.nodeType === Node.TEXT_NODE)
        .map(node => node.textContent.trim()).filter(Boolean).join(' ') || 'Выбрать';
    const isDate = field.type === 'date';
    const trigger = makeButton('', () => {
      if (dialog.open) return;
      opener = trigger;
      heading.textContent = labelText;
      options.replaceChildren();
      dialog.showModal();
      if (isDate) calendarFor(field);
      else optionsFor(field);
    }, 'choice-trigger');
    trigger.setAttribute('aria-haspopup', 'dialog');
    field.after(trigger);
    field.hidden = true;

    function sync() {
      const current = isDate
        ? (field.value ? dateFormat.format(new Date(field.value + 'T12:00:00')) : 'Выбрать дату')
        : (field.selectedOptions[0]?.textContent.trim() || 'Выбрать');
      trigger.textContent = current;
      trigger.setAttribute('aria-label', labelText + ' · ' + current);
      trigger.disabled = field.disabled;
      if (field.validity.valid) trigger.removeAttribute('aria-invalid');
    }

    field.addEventListener('change', sync);
    field.addEventListener('invalid', event => {
      event.preventDefault();
      trigger.setAttribute('aria-invalid', 'true');
      if (!dialog.open) trigger.click();
    });
    field.form?.addEventListener('reset', () => setTimeout(sync, 0));
    sync();
  }
}
