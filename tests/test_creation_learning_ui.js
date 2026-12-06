const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes={'#creation-panel':{innerHTML:''},'#creation-memory':{innerHTML:''}},listeners={};
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const memory={niche:'Games',preferences:[],voices:[],learnings:[{stage:4,status:'attempted',problem:'<script>bad</script>',improvement:'Retirar texto extra',occurrences:2,evidence:[{project:'p1',status:'attempted',historical:true}]}]};
const context=vm.createContext({window:{},S:{creators:[{id:'c1'}]},esc,toast:()=>{},document:{querySelector:s=>nodes[s]||null,addEventListener:(e,fn)=>listeners[e]=fn},api:async url=>url.includes('/memory/')?memory:url.endsWith('/projects')?[]:{voice:{},search:{},review:{}}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
(async()=>{
 context.window.PeakCutCreation.mount('c1');await new Promise(r=>setImmediate(r));
 const html=nodes['#creation-memory'].innerHTML;
 assert.match(html,/Aprendizados da criação/);assert.match(html,/4 · Montagem e revisão · 1 aprendizado/);
 assert.match(html,/Correção tentada/);assert.match(html,/2 ocorrências/);assert.match(html,/histórico/);
 assert.match(html,/&lt;script&gt;/);assert.doesNotMatch(html,/<script>/);
 assert.match(html,/data-pid="p1"/);
 console.log('PASS stage learning, validation labels, origins and escaped content');
})().catch(e=>{console.error(e);process.exitCode=1});
