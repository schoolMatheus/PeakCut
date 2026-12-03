/* Run the existing style modal in both modes; only its DOM and API boundaries are replaced. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync('web/index.html','utf8');
const source=html.slice(html.indexOf('const STYLE_BASE ='),html.indexOf('function savedMotions('));
const palette={id:'warm',name:'Paleta quente',background:'#202020',ink:'#eeeeee',accent:'#dd4400',detail:'#ffbb00',seal:true,seal_name:'Canal'};
function fixture(){
  const nodes={},requests=[],saved=[],errors=[];
  const dlg={open:false,close(){this.open=false;},showModal(){this.open=true;},
    querySelector:q=>nodes[q]||null,querySelectorAll:()=>Object.values(nodes).filter(n=>n.tag==='input')};
  let markup='';
  Object.defineProperty(dlg,'innerHTML',{get:()=>markup,set:value=>{
    markup=value;for(const key of Object.keys(nodes))delete nodes[key];
    for(const match of value.matchAll(/<(\w+)\b([^>]*\bid="([^"]+)"[^>]*)>/g)){
      const [,tag,attrs,id]=match;
      nodes['#'+id]={tag,value:/\bvalue="([^"]*)"/.exec(attrs)?.[1]||'',checked:/\bchecked\b/.test(attrs),disabled:/\bdisabled\b/.test(attrs),hidden:/\bhidden\b/.test(attrs),style:{},textContent:'',listeners:{},addEventListener(event,fn){this.listeners[event]=fn;}};
    }
    const pick=nodes['#style_pick'],options=/<select[^>]*id="style_pick"[^>]*>([\s\S]*?)<\/select>/.exec(value)?.[1]||'';
    pick.value=/<option value="([^"]*)"[^>]* selected/.exec(options)?.[1]||'';
  }});
  const context=vm.createContext({S:{creators:[{id:'a',name:'Canal',interaction_styles:[palette],interaction_style:'warm'}],status:{styles:{bounce:'Bounce',hype:'Hype',clean:'Clean'},ai:{ready:true}}},
    $:q=>q==='#formdlg'?dlg:null,creatorId:()=>'',esc:String,ic:()=>'',i18n:{t:x=>x,html:x=>x},URLSearchParams,
    clearTimeout(){},setTimeout(){},toast:(message,kind)=>{if(kind==='bad')errors.push(message);},tick:async()=>{},updateStyleLabels(){},
    send:async(url,body,method)=>{requests.push({url,body,method});return {};},api:async()=>{throw Error('Unexpected API request');}});
  vm.runInContext(source,context);
  const event=async(id,type='click')=>nodes['#'+id].listeners[type]({currentTarget:nodes['#'+id],preventDefault(){}});
  return {nodes,dlg,requests,saved,errors,event,open:options=>context.openInteractionStyles('a',options)};
}
(async()=>{
  const f=fixture();
  await f.open({mode:'captions',appearance:null,preset:'bounce',onSave:async x=>f.saved.push(x)});
  assert.equal(f.nodes['#style_pick'].value,'','No override must select the preset default');
  assert.ok(f.nodes['#style_size'],'Caption mode exposes font size');
  assert.ok(f.nodes['#style_y'],'Caption mode exposes vertical position');
  assert.equal(f.nodes['#style_size'].value,132);assert.equal(f.nodes['#style_y'].value,72);
  assert.ok(f.nodes['#style_sample_text'],'Caption mode shows a static sample');
  assert.equal(f.nodes['#style_preview'],undefined,'Caption mode must not request an interaction preview');
  assert.equal(f.nodes['#style_seal'],undefined);assert.equal(f.nodes['#style_name'],undefined);assert.equal(f.nodes['#style_ai'],undefined);
  assert.match(f.dlg.innerHTML,/Amostra estática/);
  f.nodes['#style_pick'].value='warm';await f.event('style_pick','change');
  assert.equal(f.nodes['#style_ink'].value,'#eeeeee');assert.equal(f.nodes['#style_background'].value,'#202020');
  f.nodes['#style_size'].value='125';f.nodes['#style_y'].value='65';
  await f.event('style_save');
  assert.deepEqual(JSON.parse(JSON.stringify(f.saved[0])),{ink:'#eeeeee',accent:'#dd4400',outline:'#202020',size:125,y:.65});
  assert.equal(f.requests.length,0,'Applying captions never writes a global or creator style');
  assert.equal(f.dlg.open,false);
  await f.open({mode:'captions',appearance:{ink:'#eeeeee',accent:'#dd4400',outline:'#202020',size:125,y:.65},preset:'hype',onSave:async x=>f.saved.push(x)});
  assert.equal(f.nodes['#style_pick'].value,'__new');assert.equal(f.nodes['#style_size'].value,125);
  f.nodes['#style_size'].value='201';await f.event('style_save');
  assert.equal(f.saved.length,1,'Invalid font sizes cannot be applied');assert.equal(f.dlg.open,true);
  f.nodes['#style_size'].value='125';f.nodes['#style_y'].value='9';await f.event('style_save');
  assert.equal(f.saved.length,1,'Invalid vertical positions cannot be applied');
  await f.event('style_youtube');
  assert.equal(f.nodes['#style_pick'].value,'');assert.equal(f.nodes['#style_size'].value,152);
  await f.event('style_save');assert.equal(f.saved.at(-1),null,'Reset must restore the native preset, not copy another style');
  const original=fixture();await original.open();
  assert.ok(original.nodes['#style_seal']);assert.equal(original.nodes['#style_size'],undefined);
  assert.match(original.nodes['#style_preview'].src,/\/interaction-style\/preview\?/);
  await original.event('style_save');
  assert.equal(original.requests[0].url,'/api/creators/a/interaction-styles/warm');assert.equal(original.requests[0].method,'PUT');
  assert.equal(original.requests[0].body.name,'Paleta quente');assert.equal(original.requests[0].body.seal,true);
  console.log('PASS caption appearance modal, saved palettes, bounds, reset and existing interaction mode');
})().catch(error=>{console.error(error);process.exitCode=1;});
