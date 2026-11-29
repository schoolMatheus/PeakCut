const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes=Object.fromEntries(['panel','list','memory','services','project','new-voice-controls'].map(k=>['#creation-'+k,{innerHTML:''}]));
const saved={search:{provider:'serpapi',has_key:true,providers:{serpapi:{has_key:true},tavily:{has_key:false},scrapedo:{has_key:true}}},
 voice:{provider:'gemini',model:'tts',voice:'Kore',speed:1},review:{},max_context_chars:240000};
const listeners={},requests=[];
const context=vm.createContext({window:{},S:{creators:[{id:'channel'}],status:{styles:{}}},esc:String,toast:(message,kind)=>{if(kind==='bad')throw Error(message)},
 document:{querySelector:k=>nodes[k]||null,addEventListener:(key,fn)=>listeners[key]=fn},
 api:async url=>url==='/api/creation/projects'?[]:url.includes('/memory/')?{voices:[],preferences:[]}:structuredClone(saved),
 send:async(url,body)=>{requests.push({url,body});return {...structuredClone(saved),search:{...saved.search,provider:body.search?.provider||'serpapi'}};}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
(async()=>{
 context.window.PeakCutCreation.mount('channel');await new Promise(resolve=>setImmediate(resolve));
 assert.match(nodes['#creation-services'].innerHTML,/id="creation-search-provider"/);
 for(const provider of ['serpapi','tavily','scrapedo'])assert.match(nodes['#creation-services'].innerHTML,new RegExp('value="'+provider+'"'));
 const select=nodes['#creation-search-provider']={id:'creation-search-provider',value:'tavily'};
 const key=nodes['#creation-search-key']={value:'unsaved-serp-key'};
 nodes['#creation-search-key-label']={textContent:''};nodes['#creation-search-key-status']={textContent:''};
 await listeners.change({target:select});assert.equal(key.value,'');assert.match(nodes['#creation-search-key-label'].textContent,/Tavily/);
 assert.match(key.placeholder,/Configure/);assert.equal(requests.length,0);
 key.value='must-not-reach-scrapedo';select.value='scrapedo';await listeners.change({target:select});
 assert.equal(key.value,'');assert.match(key.placeholder,/mantém/);
 select.value='tavily';await listeners.change({target:select});key.value='tavily-key';
 for(const [id,value] of Object.entries({'voice-provider':'gemini','voice-model':'tts','voice-id':'Kore','voice-speed':'1',context:'240000'}))nodes['#creation-'+id]={value};
 await listeners.submit({target:{id:'creation-settings',querySelector:()=>({disabled:false})},preventDefault(){}});
 assert.equal(requests[0].body.search.provider,'tavily');assert.equal(requests[0].body.search.key,'tavily-key');
 saved.search={has_key:true};context.window.PeakCutCreation.mount('channel');await new Promise(resolve=>setImmediate(resolve));
 select.value='scrapedo';await listeners.change({target:select});assert.match(key.placeholder,/Configure/);
 assert.match(fs.readFileSync('web/index.html','utf8'),/\.creation-workspace input\[type="checkbox"\]\{accent-color:var\(--brand\)\}/);
 console.log('PASS search selector, separate saved-key status, clearing entered keys and theme accents');
})().catch(error=>{console.error(error);process.exitCode=1;});
