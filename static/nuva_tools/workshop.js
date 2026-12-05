(() => {
  const $=s=>document.querySelector(s),out=$('#nuva-result');
  const selected=new URLSearchParams(location.search).get('kind');if(['docx','pptx','py'].includes(selected))$('#nuva-kind').value=selected;
  async function action(button,path,body){
    button.disabled=true;out.textContent='Выполняется…';
    try{const response=await fetch('/ai/workshop/'+path,{method:'POST',credentials:'same-origin',headers:body instanceof FormData?{}:{'Content-Type':'application/json'},body:body instanceof FormData?body:JSON.stringify(body)});const result=await response.json();if(!response.ok||result.error)throw new Error(result.error||'Ошибка сервера');out.textContent='';return result}
    catch(e){out.textContent=e.message||'Нет соединения';return null}finally{button.disabled=false}
  }
  $('#nuva-draft').onclick=async e=>{const r=await action(e.currentTarget,'draft',{topic:$('#nuva-topic').value,kind:$('#nuva-kind').value});if(r){$('#nuva-content').value=r.text;out.textContent='Черновик готов. Проверь факты и отредактируй перед созданием файла.'}};
  $('#nuva-save').onclick=async e=>{const r=await action(e.currentTarget,'document',{kind:$('#nuva-kind').value,title:$('#nuva-title').value,content:$('#nuva-content').value});if(r){const a=document.createElement('a');a.href=r.url;a.textContent='Скачать созданный файл';a.className='btn';out.append(a,document.createTextNode(' Доступен 24 часа.'))}};
  $('#nuva-run').onclick=async e=>{if($('#nuva-kind').value!=='py'){out.textContent='Выбери формат Python, чтобы запускать код.';return}const r=await action(e.currentTarget,'python',{code:$('#nuva-content').value});if(r){const p=document.createElement('pre');p.style.whiteSpace='pre-wrap';p.style.overflowWrap='anywhere';p.textContent=(r.ok?'Готово':'Ошибка выполнения')+'\n'+r.output;out.append(p)}};
  if($('#nuva-search'))$('#nuva-search').onclick=async e=>{const r=await action(e.currentTarget,'research',{question:$('#nuva-search-question').value});if(r){out.textContent=r.scope;for(const source of r.sources){const p=document.createElement('p'),a=document.createElement('a');a.href=source.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=source.title;p.append(a,document.createElement('br'),document.createTextNode(source.snippet));out.append(p)}}};
  if($('#nuva-vision'))$('#nuva-vision').onclick=async e=>{const file=$('#nuva-photo').files[0];if(!file){out.textContent='Выбери фотографию.';return}const form=new FormData();form.append('photo',file);form.append('question',$('#nuva-photo-question').value);const r=await action(e.currentTarget,'vision',form);if(r)out.textContent=r.text};
})();
