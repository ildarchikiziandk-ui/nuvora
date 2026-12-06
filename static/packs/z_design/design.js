/* Small progressive enhancements; no continuous animation or scroll observers. */
(()=>{'use strict';const root=document.documentElement,p=window.APP?.prefs||{};
let intensity=Number.isFinite(p._glass_intensity)?p._glass_intensity:({off:0,soft:25,medium:50,full:80}[p.glass_level]??25);
function glass(value){const conserve=p.glass_auto!==false&&(p.data_saver||navigator.connection?.saveData||(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<4)||matchMedia('(prefers-reduced-transparency: reduce)').matches);value=Math.max(0,Math.min(100,value));root.classList.toggle('nv-glass-on',value>0);root.style.setProperty('--nv-glass',String(value/100));root.style.setProperty('--nv-rim',String(.18+value/100*.65));root.style.setProperty('--nv-blur',(conserve?0:Math.round(value/8))+'px');}
glass(intensity);
const range=document.getElementById('nv-glass-range'),label=document.getElementById('nv-glass-label');if(range){range.value=intensity;const update=()=>{glass(+range.value);label.textContent=range.value+'%'};range.addEventListener('input',update);update()}
const known=new Set(['/static/brand/logo-180.png','/static/brand/logo-mark-warm.png','/static/brand/logo-warm.png','/static/brand/logo-1024.png']);
function logos(scope){scope.querySelectorAll('.logo img,.mobile-top img,.mobile-head img,.splash img').forEach(img=>{if(known.has(img.getAttribute('src'))&&!root.classList.contains('nv-accent'))img.src='/static/brand/nuvora.svg';});}
logos(document);if(!root.classList.contains('nv-accent'))document.querySelectorAll('link[rel=icon],link[rel=apple-touch-icon]').forEach(n=>n.href='/static/brand/nuvora.svg');document.addEventListener('app:content',()=>logos(document));
// Hand off a private Pro draft to the existing composer; never publish automatically.
if(location.pathname==='/create'){const match=location.search.match(/[?&]pro_draft=(\d+)/);if(match)fetch('/pro/api/items/'+match[1],{credentials:'same-origin'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(data=>{const box=document.querySelector('textarea[name=content]');if(box&&!box.value){box.value=data.content;box.dispatchEvent(new Event('input',{bubbles:true}));}}).catch(()=>window.App?.toast?.('Не удалось загрузить черновик. Откройте его в Pro.'));}
})();

/* Older Android WebViews: a short entry fade without intercepting links or delaying navigation. */
(()=>{if('onpagereveal' in window)return;addEventListener('pageshow',()=>{if(matchMedia('(prefers-reduced-motion: reduce)').matches||window.APP?.prefs?.reduce_motion)return;document.querySelector('main,.main')?.animate?.([{opacity:.85},{opacity:1}],{duration:120,easing:'ease-out'})})})();
