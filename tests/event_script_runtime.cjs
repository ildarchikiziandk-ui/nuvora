// Run the actual event script against deterministic browser primitives.
const vm = require('node:vm');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync(process.argv[2], 'utf8');
async function scenario({on='snow1', state={snow:true,snow_user:7,snow_tag:'2026'}, stored={}, offline=false, reduced=false, month=0}={}) {
  const nodes=[], intervals=[], frames=[], timers=[], posts=[], toasts=[], listeners={};
  const local=new Map(Object.entries(stored)), session=new Map();
  const makeNode=tag=>({tag,className:'',textContent:'',style:{},removed:false,
    classList:{values:new Set(),contains(v){return this.values.has(v)},add(v){this.values.add(v)}},
    addEventListener(type,fn){this[type]=fn},remove(){this.removed=true},getContext(){return null}});
  class Clock extends Date { constructor(...args){super(...(args.length?args:[Date.UTC(2026,month,1)]))} }
  const document={hidden:false,body:{dataset:{ev:on,me:'alice'},appendChild(n){nodes.push(n)}},
    documentElement:{dataset:{motion:reduced?'off':'full'}},getElementById(){return null},
    createElement:makeNode,addEventListener(type,fn){listeners[type]=fn}};
  const context={document,Date:Clock,Math,performance:{now:()=>1},innerWidth:390,innerHeight:844,
    APP:{prefs:{}},window:{App:{toast:t=>toasts.push(t)}},matchMedia:()=>({matches:reduced}),
    sessionStorage:{getItem:k=>session.get(k),setItem:(k,v)=>session.set(k,String(v))},
    localStorage:{getItem:k=>local.get(k),setItem:(k,v)=>local.set(k,String(v))},
    requestAnimationFrame:fn=>frames.push(fn),setInterval:fn=>intervals.push(fn),setTimeout:fn=>timers.push(fn),clearTimeout(){},
    alert:t=>toasts.push(t),URLSearchParams,
    fetch:async(url)=>{
      if(url==='/prazdniki/state.json')return {json:async()=>state};
      posts.push(url);
      if(offline)throw new Error('offline');
      return {json:async()=>({ok:true,text:'Получено'})};
    }};
  vm.runInNewContext(source,context);
  const settle=()=>new Promise(resolve=>setImmediate(resolve));await settle();await settle();
  return {nodes,intervals,frames,timers,posts,toasts,local,document,listeners,settle};
}
(async()=>{
  const game=await scenario({stored:{nv_snow1_7_2026:'9'},offline:true});
  game.intervals[0]();const flake=game.nodes.find(n=>n.className==='ev-flake');
  flake.pointerdown();flake.pointerdown();await game.settle();await game.settle();
  assert.equal(game.local.get('nv_snow1_7_2026'),'10');
  assert.equal(game.posts.filter(p=>p.endsWith('/snow1/catch')).length,1);
  assert.ok(game.toasts.some(t=>t.includes('Нет связи')));
  const other=await scenario({state:{snow:true,snow_user:8,snow_tag:'2026'},stored:{nv_snow1_7_2026:'10'}});
  assert.equal(other.posts.length,0); // another account did not inherit the collected ten
  const claim=await scenario({stored:{nv_snow1_7_2026:'10'}});
  assert.equal(claim.posts.filter(p=>p.endsWith('/snow1/catch')).length,1);
  const noFireworks=await scenario({on:'nynight',state:{fireworks:false,snow_tag:'2026'}});
  assert.equal(noFireworks.nodes.length,0); // authoritative server flag wins over a January client clock
  const yesFireworks=await scenario({on:'nynight',state:{fireworks:true,snow_tag:'2027'},month:11});
  assert.equal(yesFireworks.nodes.length,1);assert.ok(yesFireworks.nodes[0].removed); // missing canvas context is safe
  const legacy=await scenario({state:{snow:true}});legacy.intervals[0]();
  legacy.nodes[0].pointerdown();assert.equal(legacy.local.get('nv_snow1_alice_2026'),'1');
  const reduced=await scenario({reduced:true});reduced.intervals[0]();
  const pending=reduced.frames.shift();pending(2);
  assert.equal(reduced.frames.length,0);assert.equal(reduced.nodes[0].style.transform,'translateY(120px)');
  const hidden=await scenario();hidden.intervals[0]();hidden.nodes[0].pointerdown();
  hidden.document.hidden=true;hidden.frames.shift()(2);hidden.document.hidden=false;
  hidden.intervals[0]();hidden.intervals[0]();hidden.intervals[0]();
  assert.equal(hidden.nodes.filter(n=>n.className==='ev-flake'&&!n.classList.contains('caught')).length,2);
  console.log('Event script: account isolation, retries, duplicate clicks, server time, null canvas, legacy API and reduced motion OK');
})().catch(error=>{console.error(error);process.exitCode=1});
