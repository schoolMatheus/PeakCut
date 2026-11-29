const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const nodes=Object.fromEntries(['panel','project','list','memory','services','progress','profile','duration','pane-new','pane-projects','pane-setup','pane-memory','pane-services'].map(id=>['#creation-'+id,{innerHTML:''}]));
const memories={a:{niche:'',preferences:[],voices:[],creation_profile:{version:1,completed:false,step:1}},b:{niche:'',preferences:[],voices:[],creation_profile:{version:1,completed:false,step:1}}};
const settings={search:{},voice:{provider:'gemini'},review:{},max_context_chars:240000};
const listeners={},sent=[],errors=[];let profileOptions;
const context=vm.createContext({window:{PeakCutCreationProfile:{mount:(target,options)=>{profileOptions=options;target.innerHTML='Profile '+options.cid;}}},S:{creators:[{id:'a'},{id:'b'}]},esc:String,toast:(text,kind)=>{if(kind==='bad')errors.push(text);},
 document:{querySelector:s=>nodes[s]||null,addEventListener:(event,fn)=>listeners[event]=fn},
 api:async url=>url==='/api/creation/projects'?[]:url==='/api/creation/settings'?settings:url.includes('/memory/')?memories[url.split('/').pop()]:{id:'p',creator:'a',stage:1,status:'ready',theme:'Science'},
 send:async(url,body)=>{sent.push({url,body});return {id:'p',creator:'a',stage:1,status:'ready',theme:'Science'};}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const submit=()=>listeners.submit({target:{id:'creation-new',querySelector:()=>({disabled:false})},preventDefault(){}});
(async()=>{
 context.window.PeakCutCreation.mount('a');await settle();
 assert.equal(nodes['#creation-pane-setup'].hidden,false);
 assert.equal(nodes['#creation-progress'].hidden,true);
 await submit();assert.equal(sent.length,0);assert.match(errors.at(-1),/Conclua/);
 memories.a={...memories.a,creation_profile:{completed:true,version:1,step:3,default_duration:45,caption_style:'clean',review_narration:true,review_captions:false}};
 profileOptions.onSaved(memories.a,'a');profileOptions.onSection('new');
 assert.equal(nodes['#creation-pane-new'].hidden,false);assert.equal(nodes['#creation-progress'].hidden,false);
 assert.equal(nodes['#creation-duration'].value,45);
 listeners.input({target:{dataset:{creationDraft:'duration'},value:'90'}});
 profileOptions.onSaved({...memories.a,creation_profile:{...memories.a.creation_profile,default_duration:30}},'a');
 await submit();assert.equal(sent.at(-1).body.duration,90,'Saved defaults must not replace per-video edits');
 assert.equal(sent.at(-1).body.voice_config,null,'Manual voice JSON stays optional');
 assert.equal(sent.at(-1).body.caption_style,'clean');assert.equal(sent.at(-1).body.review_captions,false);
 context.window.PeakCutCreation.mount('b');await settle();
 assert.equal(nodes['#creation-pane-setup'].hidden,false);assert.equal(profileOptions.cid,'b');
 console.log('PASS first access gate, optional JSON, channel defaults and per-video overrides');
})().catch(error=>{console.error(error);process.exitCode=1;});
