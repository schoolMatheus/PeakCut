const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const nodes=Object.fromEntries(['panel','project','list','memory','services','progress','pane-new','pane-projects','pane-memory','pane-services'].map(id=>['#creation-'+id,{innerHTML:''}]));
const listeners={},calls=[],questions=[];
let projects=[{id:'p1',creator:'a',theme:'A private project',stage:2,status:'pending'},
              {id:'p2',creator:'a',theme:'Keep this project',stage:3,status:'running'}];
let approved=false,finishAsk;
const context=vm.createContext({window:{},S:{creators:[{id:'a'},{id:'b'}]},esc:String,toast:()=>{},
 document:{querySelector:s=>nodes[s]||null,addEventListener:(name,fn)=>listeners[name]=fn},
 ask:async(...args)=>{questions.push(args);return approved;},
 api:async url=>url==='/api/creation/projects'?projects:url==='/api/creation/settings'?{search:{},voice:{},review:{}}:url.includes('/memory/')?{niche:'Science',voices:[],preferences:[]}:projects.find(p=>url.endsWith('/'+p.id)),
 send:async(url,body,method)=>{calls.push({url,body,method});projects=projects.filter(p=>!url.endsWith('/'+p.id));return {ok:true};}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
const settle=()=>new Promise(r=>setImmediate(r));
const click=(create,data={})=>listeners.click({target:{closest:()=>({dataset:{create,...data}})},preventDefault(){}});
(async()=>{
 context.window.PeakCutCreation.mount('a');await settle();
 await click('section',{section:'projects'});
 assert.match(nodes['#creation-list'].innerHTML,/data-create="delete-project"/);
 assert.match(nodes['#creation-list'].innerHTML,/data-pid="p2"[^>]*disabled/,'Busy projects must not offer an enabled delete action');
 await click('delete-project',{cid:'a',pid:'p1'});
 assert.equal(calls.length,0,'Cancel must never submit deletion');
 assert.match(questions[0][1],/A private project/);
 assert.match(questions[0][1],/permanente|definitiv/);
 assert.match(questions[0][1],/desfeit|recuper/);
 assert.equal(questions[0][3],true,'Confirmation must use the danger style');
 approved=true;
 await click('select',{cid:'a',pid:'p1'});
 assert.match(nodes['#creation-project'].innerHTML,/data-create="delete-project"/);
 await click('delete-project',{cid:'a',pid:'p1'});
 assert.equal(calls.length,1);
 assert.equal(calls[0].method,'DELETE');
 assert.equal(calls[0].url,'/api/creation/projects/a/p1');
 assert.equal(calls[0].body.confirm,'p1');
 assert.doesNotMatch(nodes['#creation-list'].innerHTML,/A private project/);
 assert.match(nodes['#creation-list'].innerHTML,/Keep this project/);
 assert.equal(nodes['#creation-project'].innerHTML,'');
 // A pending confirmation must not follow the user to another channel.
 projects.push({id:'p3',creator:'a',theme:'Another project',stage:1,status:'ready'});
 context.window.PeakCutCreation.refresh(projects);
 context.ask=()=>new Promise(resolve=>finishAsk=resolve);
 const pending=click('delete-project',{cid:'a',pid:'p3'});
 context.window.PeakCutCreation.mount('b');await settle();
 finishAsk(true);await pending;
 assert.equal(calls.length,1);
 console.log('PASS permanent deletion confirmation, cancel, busy projects, correct ownership and late responses');
})().catch(e=>{console.error(e);process.exitCode=1;});
