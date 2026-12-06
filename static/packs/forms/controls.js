/* Nuvora controls: preserve original form fields and server validation. No dependencies. */
(() => {
  'use strict';
  const lang = document.documentElement.lang.split('-')[0];
  const words = {
    ru: {choose:'Выберите',search:'Найти вариант',empty:'Ничего не найдено',apply:'Готово',close:'Закрыть',more:'Показать ещё',selected:'Выбрано',day:'День',month:'Месяц',year:'Год',hour:'Часы',minute:'Минуты',second:'Секунды',date:'Дата',time:'Время',color:'Цвет',invalid:'Проверьте выбранное значение.',required:'Заполните это поле.',next:'Далее',back:'Назад',step:'Шаг',of:'из',mismatch:'Пароли не совпадают.',profile:'Как вас называть?',contact:'Как с вами связаться?',security:'Придумайте пароль',identity:'Немного о вас',preferences:'Настроим время',consents:'Последний шаг',profileHint:'Имя и логин можно будет изменить.',contactHint:'Email понадобится для входа и восстановления доступа.',securityHint:'Выберите надёжный пароль и повторите его.',identityHint:'Укажите страну проживания и настоящую дату рождения.',preferencesHint:'Часовой пояс можно изменить позже.',consentsHint:'Прочитайте документы и отметьте необходимые согласия.',details:'Подробнее о возрасте и безопасности',continue:'Продолжить',option:'Вариант'},
    en: {choose:'Choose',search:'Find an option',empty:'No results',apply:'Done',close:'Close',more:'Show more',selected:'Selected',day:'Day',month:'Month',year:'Year',hour:'Hours',minute:'Minutes',second:'Seconds',date:'Date',time:'Time',color:'Color',invalid:'Check the selected value.',required:'Complete this field.',next:'Next',back:'Back',step:'Step',of:'of',mismatch:'Passwords do not match.',profile:'What should we call you?',contact:'How can we reach you?',security:'Create a password',identity:'A little about you',preferences:'Set your local time',consents:'One last step',profileHint:'You can change your name and username later.',contactHint:'Your email helps you sign in and recover access.',securityHint:'Choose a strong password and enter it again.',identityHint:'Select your country and real date of birth.',preferencesHint:'You can change your time zone later.',consentsHint:'Read the documents and choose your consents.',details:'More about age and safety',continue:'Continue',option:'Option'},
    kk: {choose:'Таңдаңыз',search:'Нұсқаны іздеу',empty:'Ештеңе табылмады',apply:'Дайын',close:'Жабу',more:'Тағы көрсету',selected:'Таңдалды',day:'Күн',month:'Ай',year:'Жыл',hour:'Сағат',minute:'Минут',second:'Секунд',date:'Күні',time:'Уақыты',color:'Түс',invalid:'Таңдалған мәнді тексеріңіз.',required:'Осы өрісті толтырыңыз.',next:'Әрі қарай',back:'Артқа',step:'Қадам',of:'/',mismatch:'Құпиясөздер сәйкес емес.',profile:'Сізді қалай атаймыз?',contact:'Сізбен қалай байланысамыз?',security:'Құпиясөз ойлап табыңыз',identity:'Сіз туралы',preferences:'Уақытты баптау',consents:'Соңғы қадам',profileHint:'Атыңыз бен логиніңізді кейін өзгертуге болады.',contactHint:'Email кіру және қолжетімділікті қалпына келтіру үшін қажет.',securityHint:'Сенімді құпиясөзді таңдап, қайталаңыз.',identityHint:'Еліңізді және нақты туған күніңізді көрсетіңіз.',preferencesHint:'Уақыт белдеуін кейін өзгертуге болады.',consentsHint:'Құжаттарды оқып, қажетті келісімдерді белгілеңіз.',details:'Жас пен қауіпсіздік туралы',continue:'Жалғастыру',option:'Нұсқа'},
    be: {choose:'Выберыце',search:'Знайсці варыянт',empty:'Нічога не знойдзена',apply:'Гатова',close:'Закрыць',more:'Паказаць яшчэ',selected:'Выбрана',day:'Дзень',month:'Месяц',year:'Год',hour:'Гадзіны',minute:'Хвіліны',second:'Секунды',date:'Дата',time:'Час',color:'Колер',invalid:'Праверце выбранае значэнне.',required:'Запоўніце гэта поле.',next:'Далей',back:'Назад',step:'Крок',of:'з',mismatch:'Паролі не супадаюць.',profile:'Як вас называць?',contact:'Як з вамі звязацца?',security:'Прыдумайце пароль',identity:'Крыху пра вас',preferences:'Наладзім час',consents:'Апошні крок',profileHint:'Імя і лагін можна будзе змяніць.',contactHint:'Email патрэбны для ўваходу і аднаўлення доступу.',securityHint:'Выберыце надзейны пароль і паўтарыце яго.',identityHint:'Пазначце краіну і сапраўдную дату нараджэння.',preferencesHint:'Гадзінны пояс можна змяніць пазней.',consentsHint:'Прачытайце дакументы і адзначце патрэбныя згоды.',details:'Пра ўзрост і бяспеку',continue:'Працягнуць',option:'Варыянт'}
  };
  const T = words[lang] || words.ru;
  const enhanced = new WeakMap();
  let serial = 0, current = null;
  const el = (tag, cls, text) => { const n=document.createElement(tag); if(cls)n.className=cls; if(text!==undefined)n.textContent=text; return n; };
  const button = (text, cls='') => { const b=el('button',cls,text);b.type='button';return b; };
  const fold = text => String(text).normalize('NFD').replace(/\p{Diacritic}/gu,'').toLocaleLowerCase();
  const locale = words[lang] ? lang : 'ru';
  const titleOf = source => {
    if(enhanced.get(source)?.label)return enhanced.get(source).label;
    if(source.getAttribute('aria-label'))return source.getAttribute('aria-label');
    const label=source.closest('label')||source.labels?.[0];
    if(label){const copy=label.cloneNode(true);copy.querySelectorAll('input,select,textarea,button,small').forEach(n=>n.remove());const text=copy.textContent.trim();if(text)return text.slice(0,160)}
    return source.title||T.choose;
  };
  const changed = source => { source.dispatchEvent(new Event('input',{bubbles:true}));source.dispatchEvent(new Event('change',{bubbles:true})); };
  const roving = list => {
    list.addEventListener('keydown',event=>{
      if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
      const items=[...list.querySelectorAll('[role=option]:not(:disabled)')];if(!items.length)return;
      event.preventDefault();const i=items.indexOf(document.activeElement);
      const next=event.key==='Home'?0:event.key==='End'?items.length-1:(i+(event.key==='ArrowDown'?1:-1)+items.length)%items.length;
      items.forEach((b,j)=>b.tabIndex=j===next?0:-1);items[next].focus();
    });
  };
  function sheet(source, trigger) {
    if(current)current.close(false);
    const dialog=el('dialog','nv-picker'),panel=el('div','nv-picker-panel'),head=el('div','nv-picker-head');
    const title=el('h2','',titleOf(source));title.id='nv-picker-title-'+(++serial);
    dialog.setAttribute('aria-labelledby',title.id);dialog.setAttribute('aria-modal','true');
    const dismiss=button('×','nv-picker-close');dismiss.setAttribute('aria-label',T.close);
    head.append(title,dismiss);panel.append(head);dialog.append(panel);document.body.append(dialog);
    const previousOverflow=document.body.style.overflow;document.body.style.overflow='hidden';
    let watcher=null,closed=false;
    const close=(focus=true)=>{
      if(closed)return;closed=true;watcher?.destroy();
      if(dialog.open && dialog.close)dialog.close();dialog.remove();document.body.style.overflow=previousOverflow;
      if(current?.dialog===dialog)current=null;
      trigger.setAttribute('aria-expanded','false');trigger.removeAttribute('aria-controls');
      if(focus && trigger.isConnected)trigger.focus({preventScroll:true});
    };
    const error=el('p','nv-picker-error');error.setAttribute('role','alert');
    const body=el('div','nv-picker-body');panel.append(body,error);
    dismiss.onclick=()=>close();dialog.addEventListener('cancel',e=>{e.preventDefault();close()});
    dialog.addEventListener('click',e=>{if(e.target===dialog)close()});
    dialog.addEventListener('keydown',e=>{
      if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();}
      if(e.key!=='Tab')return;
      const items=[...dialog.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')].filter(n=>n.tabIndex>=0 && n.getClientRects().length);
      if(!items.length)return;const first=items[0],last=items[items.length-1];
      if(e.shiftKey && document.activeElement===first){e.preventDefault();last.focus()}
      else if(!e.shiftKey && document.activeElement===last){e.preventDefault();first.focus()}
    });
    dialog.id='nv-picker-'+serial;trigger.setAttribute('aria-controls',dialog.id);
    const state={dialog,body,panel,error,close,source};current=state;
    trigger.setAttribute('aria-expanded','true');
    if(dialog.showModal)dialog.showModal();else{dialog.setAttribute('open','');dialog.setAttribute('role','dialog');}
    if(window.CloseWatcher){try{watcher=new CloseWatcher();watcher.addEventListener('close',()=>close())}catch(_){}}
    return state;
  }
  function footer(view, apply) {
    const row=el('div','nv-picker-footer'),cancel=button(T.back,'btn ghost'),done=button(T.apply,'btn');
    cancel.onclick=()=>view.close();done.onclick=apply;row.append(cancel,done);view.panel.append(row);return done;
  }
  function openSelect(source, trigger) {
    const view=sheet(source,trigger), multiple=source.multiple;
    let selection=new Set([...source.options].filter(o=>o.selected)),limit=80;
    const search=el('input','nv-picker-search');search.type='search';search.placeholder=T.search;search.setAttribute('aria-label',T.search);search.autocomplete='off';
    const list=el('div','nv-picker-options');list.setAttribute('role','listbox');list.setAttribute('aria-label',titleOf(source));
    if(multiple)list.setAttribute('aria-multiselectable','true');roving(list);
    const more=button(T.more,'btn ghost nv-picker-more');view.body.append(search,list,more);
    function draw(){
      const query=fold(search.value.trim());list.replaceChildren();let shown=0,total=0,lastGroup=null;
      for(const option of source.options){
        if(source.required && !source.multiple && source.size<=1 && option.index===0 && !option.value && option.parentElement===source)continue;
        if(query && !fold(option.label).includes(query))continue;
        total++;if(shown>=limit)continue;
        const group=option.parentElement.tagName==='OPTGROUP'?option.parentElement:null;
        if(group && group!==lastGroup){list.append(el('div','nv-picker-group',group.label));lastGroup=group;}
        const choice=button('','nv-picker-option');choice.dataset.optionIndex=[...source.options].indexOf(option);choice.setAttribute('role','option');choice.setAttribute('aria-selected',String(selection.has(option)));
        choice.disabled=option.disabled || !!group?.disabled;choice.tabIndex=(shown===0 || selection.has(option))?0:-1;
        const label=el('span','',option.label),check=el('span','nv-picker-check',selection.has(option)?'✓':'');check.setAttribute('aria-hidden','true');choice.append(label,check);
        choice.onclick=()=>{
          if(!source.contains(option) || option.disabled || group?.disabled)return;
          if(multiple){selection.has(option)?selection.delete(option):selection.add(option);draw();list.querySelector('[data-option-index="'+[...source.options].indexOf(option)+'"]')?.focus();}
          else{view.close();source.selectedIndex=[...source.options].indexOf(option);enhanced.get(source)?.sync();changed(source);}
        };
        list.append(choice);shown++;
      }
      if(!shown)list.append(el('p','muted small',T.empty));more.hidden=total<=limit;
    }
    search.onkeydown=e=>{if(e.key==='ArrowDown'){e.preventDefault();list.querySelector('button:not(:disabled)')?.focus()}};
    search.oninput=()=>{limit=80;draw()};more.onclick=()=>{limit+=80;draw()};draw();
    if(source.options.length<9)search.hidden=true;
    if(multiple)footer(view,()=>{
      if(source.required && !selection.size){view.error.textContent=T.required;return}
      view.close();for(const option of source.options)option.selected=selection.has(option);enhanced.get(source)?.sync();changed(source);
    });
    requestAnimationFrame(()=>{if(!view.dialog.isConnected)return;if(!search.hidden)search.focus();else (list.querySelector('[aria-selected="true"]:not(:disabled)')||list.querySelector('button:not(:disabled)'))?.focus();});
  }
  function column(label, values, selected, onSelect) {
    const wrap=el('div','nv-picker-column'),heading=el('div','nv-picker-column-label',label),list=el('div','nv-picker-wheel');
    list.setAttribute('role','listbox');list.setAttribute('aria-label',label);roving(list);
    for(const [value,text,disabled] of values){
      const item=button(String(text),'nv-picker-number');item.dataset.value=value;item.setAttribute('role','option');item.setAttribute('aria-selected',String(value===selected));item.tabIndex=value===selected?0:-1;item.disabled=!!disabled;
      item.onclick=()=>onSelect(value);list.append(item);
    }
    wrap.append(heading,list);return wrap;
  }
  const pad=value=>String(value).padStart(2,'0');
  const iso=(y,m,d)=>`${y}-${pad(m)}-${pad(d)}`;
  function dateControl(source, container, monthOnly=false) {
    const now=new Date(), seed=(source.value || '').split('T')[0].split('-').map(Number);
    const upper=source.max?.split('T')[0] || (source.name==='birth_date'?iso(now.getFullYear(),now.getMonth()+1,now.getDate()):'');
    const lower=source.min?.split('T')[0] || '';
    const minYear=lower?+lower.slice(0,4):1900,maxYear=upper?+upper.slice(0,4):now.getFullYear()+100;
    let y=Math.max(minYear,Math.min(maxYear,seed[0] || (source.name==='birth_date'?now.getFullYear()-18:now.getFullYear()))),m=seed[1]||now.getMonth()+1,d=seed[2]||now.getDate();
    const choose=(set,index)=>{set();draw();container.querySelectorAll('[role=listbox]')[index]?.querySelector('[aria-selected="true"]')?.focus({preventScroll:true})};
    function draw(){
      const maxDay=new Date(y,m,0).getDate();d=Math.min(d,maxDay);container.replaceChildren();
      const years=Array.from({length:Math.max(0,Math.min(9999,maxYear-minYear+1))},(_,i)=>[minYear+i,String(minYear+i)]);
      const months=Array.from({length:12},(_,i)=>[i+1,new Intl.DateTimeFormat(locale,{month:'short'}).format(new Date(2020,i,1))]);
      const days=Array.from({length:31},(_,i)=>[i+1,i+1,i>=maxDay || (lower && iso(y,m,i+1)<lower) || (upper && iso(y,m,i+1)>upper)]);
      if(!monthOnly)container.append(column(T.day,days,d,v=>choose(()=>d=v,0)));
      container.append(column(T.month,months,m,v=>choose(()=>m=v,monthOnly?0:1)),column(T.year,years,y,v=>choose(()=>y=v,monthOnly?1:2)));
      requestAnimationFrame(()=>container.querySelectorAll('.nv-picker-wheel').forEach(w=>{const s=w.querySelector('[aria-selected="true"]');if(s)w.scrollTop=s.offsetTop-w.offsetTop-w.clientHeight/2+s.clientHeight/2;}));
    }
    draw();return ()=>monthOnly?`${y}-${pad(m)}`:iso(y,m,d);
  }
  function timeControl(source, container) {
    const parts=(source.value.split('T').pop()||'').split(':').map(Number);let h=parts[0]||0,m=parts[1]||0,s=parts[2]||0;
    const seconds=Number(source.step)>0 && Number(source.step)<60;
    const choose=(set,index)=>{set();draw();container.querySelectorAll('[role=listbox]')[index]?.querySelector('[aria-selected="true"]')?.focus({preventScroll:true})};
    function draw(){container.replaceChildren();
      container.append(column(T.hour,Array.from({length:24},(_,i)=>[i,pad(i)]),h,v=>choose(()=>h=v,0)),column(T.minute,Array.from({length:60},(_,i)=>[i,pad(i)]),m,v=>choose(()=>m=v,1)));
      if(seconds)container.append(column(T.second,Array.from({length:60},(_,i)=>[i,pad(i)]),s,v=>choose(()=>s=v,2)));
      requestAnimationFrame(()=>container.querySelectorAll('.nv-picker-wheel').forEach(w=>{const n=w.querySelector('[aria-selected="true"]');if(n)w.scrollTop=n.offsetTop-w.offsetTop-w.clientHeight/2+n.clientHeight/2;}));
    }
    draw();return ()=>`${pad(h)}:${pad(m)}${seconds?':'+pad(s):''}`;
  }
  function openDateTime(source, trigger) {
    const view=sheet(source,trigger);let date=null,time=null;
    if(source.type!=='time'){const grid=el('div','nv-picker-columns');grid.setAttribute('aria-label',T.date);view.body.append(grid);date=dateControl(source,grid,source.type==='month')}
    if(['time','datetime-local'].includes(source.type)){const grid=el('div','nv-picker-columns');grid.setAttribute('aria-label',T.time);view.body.append(grid);time=timeControl(source,grid)}
    footer(view,()=>{
      const previous=source.value, value=date&&time?date()+'T'+time():date?date():time();source.value=value;
      if(!source.checkValidity()){view.error.textContent=T.invalid;source.value=previous;if(source.validity.valid)trigger.removeAttribute('aria-invalid');return}
      view.close();enhanced.get(source)?.sync();changed(source);
    });
  }
  function openColor(source, trigger) {
    const view=sheet(source,trigger),preview=el('div','nv-color-preview'),hex=el('input','nv-picker-search');hex.type='text';hex.value=source.value;hex.maxLength=7;hex.setAttribute('aria-label',T.color+' HEX');hex.autocomplete='off';
    const palette=el('div','nv-color-palette');
    const colors=['#2563eb','#0d9488','#16a34a','#ca8a04','#dc2626','#9333ea','#475569','#ec4899','#f97316','#06b6d4','#8b5cf6','#84cc16','#e11d48','#0ea5e9','#a16207','#ffffff','#000000','#b5562f'];
    const sliders=[];let value=source.value;
    function sync(text){if(!/^#?[\da-f]{6}$/i.test(text))return false;value='#'+text.replace('#','').toLowerCase();preview.style.backgroundColor=value;sliders.forEach((n,i)=>n.value=parseInt(value.slice(1+i*2,3+i*2),16));return true}
    for(const color of colors){const b=button('','nv-color-swatch');b.style.backgroundColor=color;b.setAttribute('aria-label',color);b.onclick=()=>{hex.value=color;sync(color)};palette.append(b)}
    view.body.append(preview,hex,palette);
    ['R','G','B'].forEach(channel=>{const label=el('label','nv-color-channel',channel),range=el('input');range.type='range';range.min='0';range.max='255';range.setAttribute('aria-label',channel);label.append(range);view.body.append(label);sliders.push(range);range.oninput=()=>{hex.value='#'+sliders.map(n=>Number(n.value).toString(16).padStart(2,'0')).join('');sync(hex.value)}});
    sync(value);hex.oninput=()=>sync(hex.value);
    footer(view,()=>{if(!sync(hex.value)){view.error.textContent=T.invalid;return}view.close();source.value=value;enhanced.get(source)?.sync();changed(source)});
  }
  function enhance(source) {
    if(enhanced.has(source) || source.closest('.nv-picker') || source.hasAttribute('data-native-picker'))return;
    const label=titleOf(source),trigger=button('','nv-picker-trigger');trigger.dataset.nvControl='';trigger.setAttribute('aria-haspopup','dialog');trigger.setAttribute('aria-expanded','false');
    source.style.setProperty('pointer-events','none','important');source.classList.add('nv-source-control');source.tabIndex=-1;source.setAttribute('aria-hidden','true');source.insertAdjacentElement('afterend',trigger);
    function sync(){
      let text='';if(source.tagName==='SELECT'){const opts=[...source.selectedOptions];text=source.multiple?(opts.length?`${T.selected}: ${opts.length}`:T.choose):opts[0]?.label||T.choose;}
      else if(source.value && source.type!=='color'){try{const d=source.type==='time'?null:new Date(source.value+(source.type==='date'?'T12:00:00':source.type==='month'?'-01T12:00:00':''));text=source.type==='time'?source.value:new Intl.DateTimeFormat(locale,source.type==='month'?{year:'numeric',month:'long'}:source.type==='datetime-local'?{dateStyle:'medium',timeStyle:'short'}:{dateStyle:'long'}).format(d)}catch(_){text=source.value}}
      else text=source.value||T.choose;
      trigger.replaceChildren(el('span','nv-picker-value',text),el('span','nv-picker-chevron','⌄'));
      if(source.type==='color'){const swatch=el('i','nv-picker-color-dot');swatch.style.backgroundColor=source.value;trigger.prepend(swatch)}
      trigger.disabled=source.disabled || (source.matches(':disabled') || source.readOnly);trigger.hidden=source.hidden || source.classList.contains('hidden') || source.style.display==='none';trigger.setAttribute('aria-label',titleOf(source)+': '+text);
      trigger.setAttribute('aria-required',String(source.required));if(source.getAttribute('aria-describedby'))trigger.setAttribute('aria-describedby',source.getAttribute('aria-describedby'));
    }
    function open(){if(source.disabled || source.matches(':disabled') || source.readOnly)return;if(source.tagName==='SELECT')openSelect(source,trigger);else if(source.type==='color')openColor(source,trigger);else openDateTime(source,trigger)}
    source.addEventListener('pointerdown',e=>{e.preventDefault()});source.addEventListener('mousedown',e=>{e.preventDefault()});trigger.onclick=e=>{e.preventDefault();e.stopPropagation();open()};source.addEventListener('click',e=>{e.preventDefault();open()});source.addEventListener('focus',()=>trigger.focus());source.addEventListener('input',sync);source.addEventListener('change',()=>{sync();trigger.removeAttribute('aria-invalid')});
    let errorNode=null;
    const setError=message=>{
      if(message && !errorNode){errorNode=el('span','nv-control-error');errorNode.id='nv-control-error-'+(++serial);errorNode.setAttribute('role','alert');trigger.after(errorNode);trigger.setAttribute('aria-describedby',[(source.getAttribute('aria-describedby')||''),errorNode.id].filter(Boolean).join(' '))}
      if(errorNode){errorNode.textContent=message;errorNode.hidden=!message}
      if(message)trigger.setAttribute('aria-invalid','true');else trigger.removeAttribute('aria-invalid');
    };
    source.addEventListener('change',()=>setError(''));
    // Silent assignments such as timezone auto-detection must update the visible
    // control too, without inventing input/change events or patching prototypes.
    const prototype=source.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype;
    for(const property of (source.tagName==='SELECT'?['value','selectedIndex']:['value'])){
      const descriptor=Object.getOwnPropertyDescriptor(prototype,property);
      if(!descriptor?.get || !descriptor?.set || Object.getOwnPropertyDescriptor(source,property))continue;
      try{Object.defineProperty(source,property,{configurable:true,enumerable:descriptor.enumerable,
        get(){return descriptor.get.call(this)},set(value){descriptor.set.call(this,value);sync()}})}catch(_){}
    }
    enhanced.set(source,{trigger,sync,label,setError});sync();
    new MutationObserver(sync).observe(source,{attributes:true,childList:true,subtree:true});
  }
  const controls='select,input[type=date],input[type=time],input[type=datetime-local],input[type=month],input[type=color]';
  function scan(node){if(node.matches?.(controls))enhance(node);node.querySelectorAll?.(controls).forEach(enhance)}
  scan(document);
  new MutationObserver(records=>{for(const r of records){if(r.type==='attributes'){r.target.querySelectorAll(controls).forEach(n=>enhanced.get(n)?.sync());continue}for(const n of r.addedNodes)if(n.nodeType===1 && !n.closest('.nv-picker'))scan(n)}}).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled']});
  document.addEventListener('reset',e=>setTimeout(()=>e.target.querySelectorAll(controls).forEach(n=>{enhanced.get(n)?.sync();enhanced.get(n)?.setError('')}),0),true);
  document.addEventListener('invalid',e=>{const item=enhanced.get(e.target);if(item){e.preventDefault();if(current?.source===e.target)return;item.trigger.setAttribute('aria-invalid','true');if(!e.target.form?.dataset.nvWizard){item.setError(e.target.validity.valueMissing?T.required:T.invalid);item.trigger.focus()}}},true);
  // Registration is enhanced in place: private server fields and consent handlers survive.
  function wizard(form) {
    if(form.dataset.nvWizard)return;
    const groups=['profile','contact','security','identity','preferences','consents'];
    const fields={name:'profile',username:'profile',email:'contact',password:'security',confirm_password:'security',country:'identity',birth_date:'identity',tz_key:'preferences',tz:'preferences',beta_code:'preferences',agree:'consents',consent:'consents',public:'consents',adult:'consents',transfer:'consents'};
    let previous='profile';const nodes=[];
    for(const node of [...form.children]){
      if(node.matches('script,input[type=hidden]'))continue;
      if(node.matches('button[type=submit],button:not([type]),input[type=submit]'))continue;
      const names=[...(node.matches('[name]')?[node]:[]),...node.querySelectorAll('[name]')].map(n=>n.name);
      const key=names.map(n=>fields[n]).find(Boolean)||previous;previous=key;node.dataset.nvStep=key;nodes.push(node);
    }
    const steps=groups.filter(key=>nodes.some(n=>n.dataset.nvStep===key));if(steps.length<2)return;
    form.dataset.nvWizard='true';form.noValidate=true;
    const submit=form.querySelector('button:not([type]),button[type=submit],input[type=submit]');if(!submit)return;
    const card=form.closest('.auth-card')||form.parentElement,heading=card.querySelector('h1'),intro=heading?.nextElementSibling;
    const counter=el('div','nv-step-counter'),progress=el('div','nv-step-progress');progress.setAttribute('role','progressbar');progress.setAttribute('aria-label',T.step);progress.setAttribute('aria-valuemin','1');progress.setAttribute('aria-valuemax',steps.length);
    steps.forEach(()=>progress.append(el('i')));form.before(counter,progress);
    const nav=el('div','nv-step-actions'),back=button(T.back,'btn ghost'),next=button(T.next,'btn');nav.append(back,next);form.append(nav);
    const error=el('p','nv-step-error');error.setAttribute('role','alert');form.prepend(error);
    const descriptions={profile:T.profileHint,contact:T.contactHint,security:T.securityHint,identity:T.identityHint,preferences:T.preferencesHint,consents:T.consentsHint};
    let index=0;
    for(const fieldset of form.querySelectorAll('fieldset')){
      if(!fieldset.querySelector('[name=birth_date]'))continue;
      const paragraphs=[...fieldset.querySelectorAll('p')];
      if(paragraphs.length>1){const details=el('details','nv-age-details');details.append(el('summary','',T.details));paragraphs.slice(1).forEach(p=>details.append(p));fieldset.append(details)}
    }
    const show=(value,focus=true)=>{
      index=Math.max(0,Math.min(steps.length-1,value));const key=steps[index];
      nodes.forEach(n=>n.classList.toggle('nv-step-hidden',n.dataset.nvStep!==key));
      submit.classList.toggle('nv-step-hidden',index!==steps.length-1);next.hidden=index===steps.length-1;back.hidden=index===0;
      counter.textContent=`${T.step} ${index+1} ${T.of} ${steps.length}`;progress.setAttribute('aria-valuenow',index+1);[...progress.children].forEach((n,i)=>n.classList.toggle('on',i<=index));
      if(heading){heading.textContent=T[key];heading.tabIndex=-1;if(focus)heading.focus({preventScroll:true})}
      if(intro?.tagName==='P')intro.textContent=descriptions[key];error.textContent='';
      if(focus)form.closest('.auth-card')?.scrollIntoView({block:'start',behavior:'instant'});
    };
    const fieldsFor=all=>[...form.elements].filter(n=>n.willValidate && n.matches('input,select,textarea') && (all || n.closest('[data-nv-step]')?.dataset.nvStep===steps[index]));
    function validate(all=false){
      const password=form.querySelector('[name=password]'),confirm=form.querySelector('[name=confirm_password]');
      const email=form.querySelector('[name=email]');
      if(email){const bad=email.value && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value);if(bad){email.setCustomValidity(T.invalid);email.dataset.nvEmailError='1'}else if(email.dataset.nvEmailError){email.setCustomValidity('');delete email.dataset.nvEmailError}}
      if(confirm)confirm.setCustomValidity(password?.value && confirm.value && password.value!==confirm.value?T.mismatch:'');
      for(const n of fieldsFor(all)){
        if(n.checkValidity())continue;
        const key=n.closest('[data-nv-step]')?.dataset.nvStep;if(key)show(steps.indexOf(key),false);
        error.textContent=n.validity.valueMissing?T.required:n.validity.customError?n.validationMessage:T.invalid;const control=enhanced.get(n)?.trigger||n;control.setAttribute('aria-invalid','true');
        const details=n.closest('details');if(details)details.open=true;control.focus();return false;
      }
      error.textContent='';return true;
    }
    const advance=()=>{if(validate())show(index+1)};next.onclick=advance;back.onclick=()=>show(index-1);
    form.addEventListener('input',e=>{e.target.removeAttribute('aria-invalid');if(e.target.name==='password'||e.target.name==='confirm_password')form.querySelector('[name=confirm_password]')?.setCustomValidity('')});
    form.addEventListener('submit',e=>{
      if(e.defaultPrevented)return;
      if(index<steps.length-1){e.preventDefault();advance();return}
      if(!validate(true)){e.preventDefault();return}submit.disabled=true;
    });
    addEventListener('pageshow',()=>{submit.disabled=false;form.querySelectorAll(controls).forEach(n=>enhanced.get(n)?.sync())});
    show(0,false);
    const serverError=card.querySelector('.alert.error')?.textContent.toLocaleLowerCase()||'';
    if(serverError){
      const hints=[[/логин|username|лагін|login/,'profile'],[/email|почт/,'contact'],[/парол|password|құпия/,'security'],[/дат|рожден|birth|возраст|country|стран|краін/,'identity'],[/соглас|услов|consent|agree|келіс/,'consents']];
      const key=hints.find(([pattern,key])=>steps.includes(key) && pattern.test(serverError))?.[1] || fieldsFor(true).find(n=>!n.validity.valid)?.closest('[data-nv-step]')?.dataset.nvStep;
      if(key)show(steps.indexOf(key),false);
    }
  }
  document.querySelectorAll('form[action="/register"],form[action="/signup/finish"]').forEach(wizard);
  window.NVControls={refresh:scan,close:()=>current?.close()};
})();
