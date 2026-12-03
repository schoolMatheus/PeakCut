// Run the real workspace: a connected global AI must not require a Gemini key.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes=Object.fromEntries(['panel','project','list','memory','services','progress','pane-new','pane-projects','pane-services'].map(id=>['#creation-'+id,{innerHTML:''}]));
const listeners={},sent=[],errors=[];
const project={id:'pa',creator:'channel',theme:'Vídeo',status:'pending',stage:3,message:'Configure a chave e um modelo Gemini para ouvir e analisar a mídia antes de avançar.'};
const settings={search:{provider:'serpapi'},voice:{provider:'gemini',model:'voice-model',voice:'Kore',speed:1},review:{provider:'global',has_key:false,model:'',global_ai:{label:'Codex (assinatura do ChatGPT)',model:'subscription-model',ready:true}},max_context_chars:240000};
const context=vm.createContext({window:{},esc:String,S:{creators:[{id:'channel'}]},toast:(message,kind)=>{if(kind==='bad')errors.push(message);},
 document:{querySelector:s=>nodes[s]||null,addEventListener:(name,fn)=>listeners[name]=fn},
 api:async url=>url==='/api/creation/projects'?[project]:url==='/api/creation/settings'?structuredClone(settings):url.includes('/memory/')?{preferences:[],voices:[]}:project,
 send:async(url,body)=>{sent.push({url,body});if(url==='/api/creation/settings'){Object.assign(settings.review,body.review);return structuredClone(settings);}return project;}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
const click=(action,extra={})=>listeners.click({target:{closest:()=>({dataset:{create:action,...extra}})},preventDefault(){}});
(async()=>{
 context.window.PeakCutCreation.mount('channel');await new Promise(resolve=>setImmediate(resolve));
 await click('select',{cid:'channel',pid:'pa'});
 let html=nodes['#creation-project'].innerHTML;
 assert.match(html,/IA global/);
 assert.doesNotMatch(html,/data-create="run"[^>]*disabled/,'The connected subscription must allow resuming without Gemini');
 assert.doesNotMatch(html,/Falta configurar:[^]*Chave Gemini/);
 html=nodes['#creation-services'].innerHTML;
 assert.match(html,/<option value="global"[^>]*selected/);
 assert.match(html,/Codex/);
 for(const [id,value] of Object.entries({'review-provider':'global','review-model':'','review-base-url':'','review-key':'must-not-be-sent','voice-provider':'gemini','voice-model':'voice-model','voice-id':'Kore','voice-speed':'1','voice-direction':'','context':'240000'}))nodes['#creation-'+id]={value};
 await listeners.submit({target:{id:'creation-settings',querySelector:()=>({disabled:false})},preventDefault(){}});
 assert.equal(sent.at(-1).body.review.provider,'global');
 assert.equal('key' in sent.at(-1).body.review,false,'Global review must never submit a dedicated service key');
 assert.deepEqual(errors,[]);
 console.log('PASS global review selection, subscription resume and private override fields');
})().catch(error=>{console.error(error);process.exitCode=1;});
