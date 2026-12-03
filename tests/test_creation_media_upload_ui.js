// A missing media warning must provide the upload control where the user needs it.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes=Object.fromEntries(['panel','project','list','memory','services','progress','pane-new','pane-projects'].map(id=>['#creation-'+id,{innerHTML:''}]));
const listeners={},requests=[],errors=[];
const project={id:'pa',creator:'channel',theme:'Vídeo',status:'pending',stage:4,message:'Não foi possível obter uma mídia adequada para: Trilha instrumental. Envie uma mídia ao projeto ou refine a pesquisa.'};
const other={...project,id:'pb',theme:'Outro vídeo'};
const settings={search:{},voice:{provider:'gemini'},review:{provider:'global'},max_context_chars:240000};
class UploadData { constructor(){this.parts=[];} append(...args){this.parts.push(args);} }
const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const context=vm.createContext({window:{},esc:escape,FormData:UploadData,S:{creators:[{id:'channel'}]},toast:(message,kind)=>{if(kind==='bad')errors.push(message);},
 document:{querySelector:s=>nodes[s]||null,addEventListener:(name,fn)=>listeners[name]=fn},
 api:async(url,options)=>{if(options){requests.push({url,options});return {id:'MID-1',description:'trilha.wav',kind:'audio'};}return url==='/api/creation/projects'?[project,other]:url==='/api/creation/settings'?settings:url.includes('/memory/')?{preferences:[],voices:[]}:url.endsWith('/pb')?other:project;}});
vm.runInContext(fs.readFileSync('web/creation.js','utf8'),context);
const click=(action,extra={})=>listeners.click({target:{closest:()=>({dataset:{create:action,...extra}})},preventDefault(){}});
(async()=>{
 context.window.PeakCutCreation.mount('channel');await new Promise(resolve=>setImmediate(resolve));
 await click('select',{cid:'channel',pid:'pa'});
 let html=nodes['#creation-project'].innerHTML;
 const notice=html.match(/<section class="creation-pause"[^]*?<\/section>/)?.[0]||'';
 assert.match(notice,/id="creation-asset"[^>]*type="file"|type="file"[^>]*id="creation-asset"/,'The file picker must be inside the pause notice');
 assert.match(notice,/data-create="upload"/);
 assert.equal((html.match(/id="creation-asset"/g)||[]).length,1,'Only one picker may own the upload action');
 await click('upload');assert.match(errors.pop(),/Escolha um arquivo/);assert.equal(requests.length,0);
 const selected={name:'minha <trilha>.wav'};
 nodes['#creation-asset']={files:[selected]};
 await click('upload');
 assert.equal(requests[0].url,'/api/creation/projects/channel/pa/assets');
 assert.equal(requests[0].options.method,'POST');
 assert.deepEqual(requests[0].options.body.parts,[['file',selected]]);
 assert.match(nodes['#creation-project'].innerHTML,/minha &lt;trilha&gt;.wav/);
 assert.match(nodes['#creation-project'].innerHTML,/Retomar etapa/);
 let finishUpload;
 const api=context.api;
 context.api=(url,options)=>options?new Promise(resolve=>finishUpload=resolve):api(url,options);
 const pending=click('upload');
 await click('select',{cid:'channel',pid:'pb'});
 finishUpload({id:'MID-2'});await pending;
 assert.doesNotMatch(nodes['#creation-project'].innerHTML,/minha &lt;trilha&gt;.wav/,'A late upload must not appear in another project');
 assert.deepEqual(errors,[]);
 console.log('PASS upload at pause notice, one file picker, successful filename and late response ownership');
})().catch(error=>{console.error(error);process.exitCode=1;});
