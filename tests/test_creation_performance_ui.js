/* Publication drafts survive refresh and stay bound to the correct project. */
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const listeners={},sent=[],nodes={'#creation-panel':{},'#creation-project':{innerHTML:''}};
let remoteResults={observations:[],experiments:[]};
const ctx=vm.createContext({window:{},document:{addEventListener:(name,fn)=>listeners[name]=fn,querySelector:key=>nodes[key]||null},
  esc:v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
  send:async(url,body)=>{sent.push({url,body});return {};},
  api:async()=>remoteResults,toast:()=>{}});
let source=fs.readFileSync('web/creation.js','utf8');
source=source.replace('return {mount,refresh,mountNarrationSettings};','return {mount,refresh,mountNarrationSettings,C,performancePanel,savePerformance,performanceDraft,performanceReports};');
vm.runInContext(source,ctx);
const ui=ctx.window.PeakCutCreation;
ui.C.cid='channel';ui.C.pid='first';ui.C.project={id:'first',duration:60,theme:'Video',status:'done',stage:5};
const edit=(key,value,type='text')=>listeners.input({target:{dataset:{performanceDraft:key},type,value,checked:value}});
(async()=>{
  edit('group','GTA mechanics');edit('window_hours','20');edit('duration_seconds','73');edit('likes','0');
  ui.C.projectStamp='';
  assert.match(ui.performancePanel(ui.C.project),/value="73"/);
  assert.match(ui.performancePanel(ui.C.project),/value="0"/);
  ui.C.pid='second';
  assert.doesNotMatch(ui.performancePanel(ui.C.project),/value="73"/);
  ui.C.pid='first';
  await ui.savePerformance('observe');
  const body=sent.at(-1).body;
  assert.equal(body.duration_seconds,73);
  assert.equal(body.metrics.likes,0);assert.equal(body.metrics.views,null);
  edit('learning','<script>untrusted</script>');
  ui.performanceReports['channel:first']={observations:[{id:'obs1',metrics:{},ratios:{},source:'Studio',group:'GTA',window_hours:20,recorded_at:1}]};
  const html=ui.performancePanel(ui.C.project);
  assert.doesNotMatch(html,/<script>/);assert.match(html,/&lt;script>/);
  edit('confirm',true,'checkbox');
  await ui.savePerformance('confirm');
  assert.equal(sent.at(-1).body.confirm,true);
  assert.equal(sent.at(-1).body.observation_ids[0],'obs1');
  ui.C.pid='third';
  await ui.savePerformance('observe');
  assert.equal(sent.at(-1).body.duration_seconds,null,'Never substitute the planned duration');
  ui.C.pid='first';edit('notes','Rascunho não salvo');
  remoteResults={observations:[],experiments:[],caution:'Updated in another tab'};
  ui.refresh([]);await new Promise(resolve=>setImmediate(resolve));
  assert.equal(ui.performanceReports['channel:first'].caution,'Updated in another tab');
  assert.equal(ui.performanceDraft().notes,'Rascunho não salvo','Sync must preserve the pending draft');
  console.log('PASS publication drafts, project isolation, null/zero, actual duration, escaping and explicit confirmation');
})().catch(error=>{console.error(error);process.exitCode=1;});
