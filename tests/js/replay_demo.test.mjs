// Dependency-free DOM/canvas contract harness. This is not a browser screenshot.
import fs from 'node:fs';import vm from 'node:vm';import assert from 'node:assert/strict';
const page=fs.readFileSync(process.argv[2]??'results/local/demo-offline-c01-c03-scroll-r1/index.html','utf8');
const data=page.match(/<script id="replay-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const code=page.match(/<script type="module">([\s\S]*?)<\/script>/)[1].replace(/export /g,'');
let points=0,marks=0,frame;
const context2d=new Proxy({}, {get:(o,k)=>o[k]??((...args)=>{for(const x of args)if(typeof x==='number')assert(Number.isFinite(x));if(k==='arc')points++;if(k==='fillRect')marks++;}),set:(o,k,v)=>(o[k]=v,true)});
class Element{
 constructor(id=''){this.id=id;this.listeners={};this.children=[];this.value='';this.checked=false;this.classList={toggle(){}};this.lookup={};this.textContent='';}
 addEventListener(k,f){this.listeners[k]=f;}dispatchEvent(e){this.listeners[e.type]?.(e);}click(){if(this.id==='compare')this.checked=!this.checked;this.dispatchEvent({type:'click'});this.dispatchEvent({type:'change'});}
 append(...x){this.children.push(...x);}replaceChildren(...x){this.children=x;}setAttribute(){}getContext(){return context2d;}
 set innerHTML(s){this.html=s;for(const key of ['.heat','.rssi','.sigma','.sample','.count','pre','h2'])this.lookup[key]=new Element(key);this.lookup['h2'].textContent=s.match(/<h2>(.*?)<\/h2>/)[1];}
 querySelector(k){return this.lookup[k];}
}
const elements=Object.fromEntries(['session','condition','compare','play','restart','speed','time','clock','views','definitions','provenance','replay-data'].map(k=>[k,new Element(k)]));
elements.session.value='C01';elements.condition.value='E';elements.compare.checked=true;elements.speed.value='1';elements['replay-data'].textContent=data;
const document={documentElement:{dataset:{}},hidden:false,getElementById:k=>elements[k],createElement:()=>new Element(),createElementNS:()=>new Element(),addEventListener(){}};
const window={};const sandbox={document,window,console,BigInt,URL,location:undefined,requestAnimationFrame:f=>{frame=f;},fetch:()=>{throw Error('No external fetch allowed');}};
vm.createContext(sandbox);vm.runInContext(code,sandbox);
const state=()=>JSON.parse(JSON.stringify(window.replayState()));
assert.equal(document.documentElement.dataset.rendered,'true');assert.equal(elements.views.children.length,2);assert(points>500&&marks>10000);
assert.equal(state().cursor,30);const scales=state().scales;
elements.play.click();frame(0);frame(1000);assert.equal(state().cursor,1);assert(state().playing);
elements.play.click();frame(2000);assert.equal(state().cursor,1);assert(!state().playing);
elements.speed.value='4';elements.play.click();frame(3000);frame(3250);assert.equal(state().cursor,2);
elements.play.click();elements.session.value='C03';elements.session.dispatchEvent({type:'change'});elements.condition.value='S';elements.condition.dispatchEvent({type:'change'});elements.time.value='30';elements.time.dispatchEvent({type:'input'});
assert(elements.views.children[0].lookup.h2.textContent.startsWith('C03'));assert.equal(elements.views.children[0].lookup['.count'].textContent,'146 / 146');assert.equal(elements.views.children[1].lookup['.count'].textContent,'150 / 150');assert.deepEqual(state().scales,scales);
elements.compare.click();assert.equal(elements.views.children.length,1);elements.restart.click();assert.equal(state().cursor,0);assert(!state().playing);
console.log(JSON.stringify({checks:'passed',play_pause_restart:true,speed:true,selection:true,common_scales:true,drawn_points:points,drawn_marks:marks,actual_browser:false}));
