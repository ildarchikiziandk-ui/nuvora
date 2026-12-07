/* Applies to private/group chats; native keyboards resize the visual viewport independently. */
(()=>{'use strict';
if(!document.body.classList.contains('chat-page'))return;
const convo=document.getElementById('convo')||document.querySelector('.convo'),box=document.getElementById('box');if(!convo||!box)return;
let pinned=true,frame=0;
box.addEventListener('scroll',()=>{pinned=box.scrollHeight-box.scrollTop-box.clientHeight<100},{passive:true});
function resize(){cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{const viewport=window.visualViewport;document.documentElement.style.setProperty('--nv-chat-height',(viewport?viewport.height:innerHeight)+'px');document.documentElement.style.setProperty('--nv-chat-top',(viewport?viewport.offsetTop:0)+'px');if(input&&document.activeElement===input&&input.selectionEnd===input.value.length)input.scrollTop=input.scrollHeight;if(pinned)box.scrollTop=box.scrollHeight})}
window.visualViewport?.addEventListener('resize',resize);window.visualViewport?.addEventListener('scroll',resize);addEventListener('resize',resize);resize();
const input=convo.querySelector('textarea');if(input)input.addEventListener('input',resize);
if(window.ResizeObserver){const observer=new ResizeObserver(resize);const composer=convo.querySelector('.convo-input');if(composer)observer.observe(composer)}
function localize(root){root.querySelectorAll('img.v3-sticker').forEach(image=>{const match=(image.getAttribute('src')||'').match(/^\/static\/stickers\/(?:en\/)?([^/]+)\/([^/?]+)\.webp(?:\?.*)?$/);if(!match)return;const prefix=document.documentElement.lang==='en'?'en/':'';const src='/static/stickers/'+prefix+match[1]+'/'+match[2]+'.webp';if(image.getAttribute('src')!==src)image.src=src})}
function notice(){const banner=document.querySelector('.cookie-bar');const header=convo.querySelector('.convo-head');if(banner&&header&&!convo.contains(banner))header.after(banner)}
localize(document);notice();new MutationObserver(records=>{for(const r of records)for(const child of r.addedNodes)if(child.nodeType===1){if(child.matches('img.v3-sticker'))localize(child.parentElement);else localize(child)}notice()}).observe(document.body,{childList:true,subtree:true});
})();
