/* The creation workspace uses the app's existing controls and authenticated API. */
window.PeakCutCreation = (() => {
  const C = {cid:"", pid:"", project:null, projects:[], memory:null, settings:null, voiceDrafts:{},
    projectStamp:"", listStamp:"", theme:"", duration:60, references:"", brief:"", feedback:"", questions:"", drafts:{}, uploadedMedia:{}, uploadingMedia:{}, uploadErrors:{}, loadEpoch:0, section:"new",
    newVoiceJSON:"",newFavorite:"",captionStyle:"bounce",newCaptionAppearance:null,reviewNarration:true,reviewCaptions:true,newTouched:{},setupOpenedFor:'',reviewDrafts:{},captionDrafts:{},captionReviewKey:"",captionReviewStyle:""};
  const sections={new:"Novo vídeo",projects:"Projetos",setup:"Configurações de criação",memory:"Memória do canal",services:"Pesquisa, voz e revisão"};
  const performanceDrafts={}, performanceReports={};
  const resultLabels={views:'Visualizações',engaged_views:'Visualizações intencionais',feed_shown:'Exibições no feed',likes:'Gostei',comments:'Comentários',shares:'Compartilhamentos',stayed_pct:'Continuaram assistindo (%)',avg_view_seconds:'Duração média assistida (s)',avg_view_pct:'Percentual médio assistido (%)'};
  const performanceKey=()=>`${C.cid}:${C.pid}`;
  const performanceDraft=()=>performanceDrafts[performanceKey()] ||= {};
  function performancePanel(p) {
    const data=performanceReports[performanceKey()]||{}, draft=performanceDraft();
    const observations=data.observations||[], experiment=(data.experiments||[]).at(-1)||{};
    const field=(key,label,type='text',fallback='')=>`<label class="f">${esc(label)}<input data-performance-draft="${key}" type="${type}" ${type==='number'?'min="0" step="any"':''} value="${esc(draft[key]??fallback)}"></label>`;
    const fmt=value=>value==null?'Não informado':String(Math.round(value*100)/100);
    const card=p.opening_card;
    return `<details data-performance-panel><summary>Abertura e resultados da publicação</summary>
      ${card?`<h3>Abertura planejada</h3><ol>${(card.alternatives||[]).map((v,i)=>`<li>${i===card.selected?'<b>Escolhida</b> · ':''}${esc(v.speech)}<p class="help">Imagem: ${esc(v.visual)} · ${esc(v.reason)}</p></li>`).join('')}</ol><p>${esc(card.selection_reason)} · Entrega: ${esc(card.payoff_scene_id)}</p>`:'<p class="help">A ficha da abertura aparecerá nos novos roteiros. Projetos anteriores continuam válidos.</p>'}
      <h3>Experiência deste vídeo</h3><p class="help">Registre antes da publicação o que está sendo testado. Alterar a experiência cria uma versão; resultados anteriores mantêm a versão original. Comparações entre vídeos não isolam causas.</p>
      <div class="row"><label class="f">Variável<select data-performance-draft="variable">${[['opening','Abertura'],['duration','Duração'],['cta','Pergunta para interação']].map(([v,label])=>`<option value="${v}" ${(draft.variable||experiment.variable||'opening')===v?'selected':''}>${label}</option>`).join('')}</select></label>${field('variant','Versão testada','text',experiment.variant||'')}</div>
      <label class="f">Hipótese<textarea data-performance-draft="hypothesis">${esc(draft.hypothesis??experiment.hypothesis??'')}</textarea></label>${button('performance-experiment','Salvar versão da experiência')}
      <h3>Registrar resultados</h3><p class="help">Copie os dados do Studio. Campos vazios significam informação ausente. A janela é a idade do vídeo no momento da medição, em horas desde a publicação.</p>
      <div class="row">${field('window_hours','Horas desde a publicação','number')}${field('duration_seconds','Duração real do vídeo (s)','number')}${field('source','Origem dos dados','text','YouTube Studio')}${field('group','Grupo de comparação (mesmo tema e formato)')}</div>
      <div class="row">${Object.entries(resultLabels).map(([k,label])=>field(k,label,'number')).join('')}</div>
      <label class="f">Contexto e limitações (tráfego, público, horário)<textarea data-performance-draft="notes">${esc(draft.notes||'')}</textarea></label>${button('performance-observe','Adicionar observação')}
      <h3>Histórico</h3>${observations.length?`<ul>${observations.slice().reverse().map(row=>`<li><b>${esc(row.window_hours)}h desde a publicação</b> · registrado ${esc(new Date(row.recorded_at*1000).toLocaleString('pt-BR'))} · ${esc(row.source)} · ${esc(row.group)}<p>${Object.entries(resultLabels).map(([k,label])=>`${esc(label)}: ${esc(fmt(row.metrics[k]))}`).join(' · ')}</p><p class="help">Experiência: ${esc(row.experiment?.variant||'Não registrada')} · Gostei/intencionais: ${esc(fmt(row.ratios.likes_per_engaged_views_pct))}% · ${esc(row.notes||'')}</p></li>`).join('')}</ul>`:'<p>Nenhuma observação registrada.</p>'}
      <h3>Comparação na mesma janela</h3><p class="help">${esc(data.caution||'São necessários resultados de outros vídeos com a mesma janela, plataforma e grupo.')}</p>
      ${(data.comparisons||[]).map(c=>`<p><b>${esc(c.theme)}</b> · duração ${esc(c.observation.duration_seconds)}s · ${esc(c.observation.window_hours)}h<br>${['views','stayed_pct','avg_view_seconds','avg_view_pct'].map(k=>`${esc(resultLabels[k])}: atual − anterior = ${esc(fmt(c.delta[k]))}${k.endsWith('_pct')?' p.p.':''}`).join(' · ')}</p>`).join('')}
      ${data.trend?.stayed_pct?.n?`<p>Mediana de “Continuaram assistindo” dos outros vídeos: ${esc(fmt(data.trend.stayed_pct.median))}% (${esc(data.trend.stayed_pct.n)} vídeos com esse dado). Uma diferença gera hipótese, não prova.</p>`:''}
      ${observations.length?`<h3>Aprendizado para o canal</h3>${data.suggestion?button('performance-suggest','Usar hipótese como rascunho'):''}<p class="help">Registre uma preferência que você decidiu testar. A confirmação vincula o texto à observação mais recente; nada é salvo automaticamente nas preferências.</p><textarea data-performance-draft="learning" aria-label="Aprendizado para o canal">${esc(draft.learning||'')}</textarea><label><input type="checkbox" data-performance-draft="confirm" ${draft.confirm?'checked':''}> Confirmo salvar esta preferência na memória do canal</label>${button('performance-confirm','Confirmar aprendizado')}`:''}
      ${(data.learnings||[]).map(v=>`<p class="help">Preferência confirmada: ${esc(v.text)}</p>`).join('')}
      </details>`;
  }

  async function savePerformance(operation) {
    const key=performanceKey(),url=base()+'/performance',draft={...performanceDraft()},cid=C.cid,pid=C.pid;
    let body;
    if(operation==='experiment')body={variable:draft.variable||(performanceReports[key]?.experiments||[]).at(-1)?.variable||'opening',hypothesis:draft.hypothesis??(performanceReports[key]?.experiments||[]).at(-1)?.hypothesis??'',variant:draft.variant??(performanceReports[key]?.experiments||[]).at(-1)?.variant??''};
    if(operation==='observe'){
      const numeric=k=>draft[k]==null||draft[k]===''?null:Number(draft[k]);
      body={window_hours:numeric('window_hours'),duration_seconds:numeric('duration_seconds'),source:draft.source??'YouTube Studio',group:draft.group||'',notes:draft.notes||'',metrics:Object.fromEntries(Object.keys(resultLabels).map(k=>[k,numeric(k)]))};
    }
    if(operation==='confirm')body={text:draft.learning||'',confirm:draft.confirm===true,observation_ids:[performanceReports[key]?.observations?.at(-1)?.id]};
    await send(url+'/'+operation,body);
    performanceReports[key]=await api(url);
    if(operation==='confirm'){delete performanceDrafts[key].learning;delete performanceDrafts[key].confirm;}
    if(cid===C.cid&&pid===C.pid){C.projectStamp='';drawProject();toast('Registro salvo.','ok');}
  }
  const voiceFields=['provider','model','voice','speed','direction','stability','similarity_boost','style','use_speaker_boost','request_config'];
  const captionStyles=['bounce','hype','clean'];
  const creationStages=['Pesquisa','Roteiro','Narração','Montagem e revisão','Exportação'];
  const base = () => `/api/creation/projects/${encodeURIComponent(C.cid)}/${encodeURIComponent(C.pid)}`;
  const file = (name, download=false) => base() + "/files/" + name.split("/").map(encodeURIComponent).join("/") + (download ? "?download=1" : "");
  const button = (action, text, extra="", primary=false) => `<button type="button" class="btn ${primary ? "primary" : ""}" data-create="${action}" ${extra}>${esc(text)}</button>`;
  const projectBusy = p => ['queued','running','cancelling'].includes(p.status);
  const deleteButton = p => `<button type="button" class="btn sm danger creation-delete" data-create="delete-project" data-cid="${esc(p.creator)}" data-pid="${esc(p.id)}" ${projectBusy(p)?'disabled title="Interrompa a produção antes de excluir"':''} aria-label="Excluir projeto ${esc(p.theme)}">Excluir projeto</button>`;
  const labels = {waiting_niche:"Confirmação do nicho", ready:"Pronto para continuar", queued:"Na fila", running:"Em produção", waiting_references:"Revisão automática da pesquisa", waiting_narration:"Revisão da narração", waiting_captions:"Revisão das legendas",waiting_feedback:"Revisão do piloto", waiting_clarification:"Esclarecimento necessário", pending:"Pausado · precisa de atenção", error:"Execução interrompida", cancelled:"Interrompido", cancelling:"Interrompendo", interrupted:"Pronto para retomar", done:"Concluído"};

  function reviewSetupPause(p) {
    return p.status==='pending'&&/Configure a chave e um modelo Gemini|Configure .*revisão|Configure .*IA global/.test(p.message||'');
  }

  function missingReviewSettings() {
    const review=C.settings?.review||{};
    if((review.provider||'global')==='global')return review.global_ai?.ready===false?['IA global do PeakCut']:[];
    return [!review.has_key&&'Chave do serviço de revisão',!review.model&&'Modelo de revisão',review.provider==='custom'&&!review.base_url&&'Endereço da API de revisão'].filter(Boolean);
  }

  function mediaPause(p) {
    return p.status==='pending'&&/Envie uma mídia ao projeto|Envie uma alternativa e retome a montagem/.test(p.message||'');
  }

  function mediaUpload(purpose='') {
    const key=`${C.cid}:${C.pid}`,uploaded=C.uploadedMedia[key],sending=C.uploadingMedia[key],error=C.uploadErrors[key];
    const status=sending?`Enviando ${esc(sending)}…`:error?esc(error):uploaded?`Arquivo recebido: <b>${esc(uploaded)}</b>. Clique em <b>Retomar etapa</b> para continuar com a mídia disponível.`:'';
    return `<div class="creation-upload"><input type="file" id="creation-asset" data-cid="${esc(C.cid)}" data-pid="${esc(C.pid)}" data-purpose="${purpose}" accept="${purpose==='meme'?'.mp4,.webm,.mov':'.jpg,.jpeg,.png,.webp,.mp4,.webm,.mov,.mp3,.wav,.ogg,.flac'}" hidden>
      ${button('upload',sending?'Enviando mídia…':purpose==='meme'?'Enviar meme solicitado':'Adicionar mídia ao projeto',sending?'disabled':'')}
      <p class="help">${purpose==='meme'?'Envie o vídeo do meme em MP4, WEBM ou MOV, até 100 MB ou o limite do servidor. O PeakCut usará um recorte curto na cena indicada.':'Imagens, vídeos e áudios, até 100 MB ou o limite do servidor. Para adicionar uma trilha, escolha um áudio MP3, WAV, OGG ou FLAC.'}</p>
      <p id="creation-upload-status" class="help" role="status">${status}</p></div>`;
  }

  async function uploadMedia(input) {
    if(!input.files?.length)return;
    if(input.dataset?.cid&&(input.dataset.cid!==C.cid||input.dataset.pid!==C.pid))return;
    const cid=C.cid,pid=C.pid,key=`${cid}:${pid}`,selected=input.files[0];
    if(C.uploadingMedia[key])return;
    const url=base()+'/assets',data=new FormData();data.append('file',selected);if(input.dataset?.purpose)data.append('purpose',input.dataset.purpose);
    C.uploadingMedia[key]=selected.name;delete C.uploadErrors[key];
    C.projectStamp='';drawProject();
    try {
      await api(url,{method:'POST',body:data});
      C.uploadedMedia[key]=selected.name;
      if(C.cid===cid&&C.pid===pid)toast('Mídia recebida. Clique em Retomar etapa para continuar.','ok');
    } catch(error) {
      C.uploadErrors[key]=error.message||'Não foi possível enviar o arquivo. Tente novamente pelo botão Adicionar mídia ao projeto.';
      if(C.cid===cid&&C.pid===pid)throw error;
    } finally {
      delete C.uploadingMedia[key];
      if(C.cid===cid&&C.pid===pid){C.projectStamp='';drawProject();}
    }
  }

  function pauseNotice(p) {
    if(p.status!=='pending')return '';
    let reason=esc(p.message||'A etapa precisa de um ajuste para continuar.');
    let solution='<p>Resolva o motivo indicado acima e clique em <b>Retomar etapa</b> para continuar a produção.</p>';
    if(p.pilot_review?.issues?.length){
      solution=`<ul>${p.pilot_review.issues.map(issue=>`<li>${esc(issue)}</li>`).join('')}</ul><p><b>Retomar etapa</b> aplica as correções do relatório salvo antes de renderizar novamente. A narração será preservada.</p>`;
    } else if(p.meme_request&&!p.meme_asset){
      const meme=p.meme_request;reason='O roteiro está pronto. Envie um meme para a transição abaixo.';
      solution=`<p><b>Fala:</b> ${esc(meme.excerpt)}</p><p><b>Emoção:</b> ${esc(meme.emotion)}</p><p><b>Contexto:</b> ${esc(meme.context)}</p><p>Envie um vídeo curto em MP4, WEBM ou MOV que combine com esse contexto. Depois, clique em <b>Retomar etapa</b>.</p>${mediaUpload('meme')}`;
    } else if(mediaPause(p)){
      solution=`<ol><li>Clique em <b>Adicionar mídia ao projeto</b> e selecione o arquivo.</li><li>O envio começa após a seleção. Aguarde a confirmação.</li><li>Clique em <b>Retomar etapa</b> para continuar a montagem.</li></ol>${mediaUpload()}`;
    } else if(reviewSetupPause(p)){
      const review=C.settings?.review||{},missing=missingReviewSettings(),global=(review.provider||'global')==='global';
      reason=global?'A revisão está configurada para usar a IA global do PeakCut, por assinatura ou chave API. Não é necessário cadastrar uma chave Gemini. A produção aguarda a retomada com essa escolha.':'A revisão usa um serviço separado da IA global. Preencha a configuração desse serviço ou escolha Usar IA global do PeakCut.';
      solution=missing.length?`<p>Falta configurar:</p><ul>${missing.map(name=>`<li>${esc(name)}</li>`).join('')}</ul>
        <ol><li>Abra <b>Pesquisa, voz e revisão</b> pelo botão abaixo.</li><li>Preencha os campos indicados e clique em <b>Salvar serviços</b>.</li><li>Volte a este projeto e clique em <b>Retomar etapa</b>.</li></ol>
        ${global?'<p><a href="/app/settings/ai" data-act="go" data-v="settings" data-tab="ai">Abrir configurações da IA global</a></p>':''}${button('configure-review','Configurar revisão','',true)}`:
        `<p>Clique em <b>Retomar etapa</b> para executar a revisão com ${global?'a IA global':'o serviço escolhido'} e continuar a produção.</p>${button('configure-review','Alterar IA da revisão')}`;
    }
    return `<section class="creation-pause" role="status" aria-label="Produção pausada"><h3>Por que está pausado</h3><p>${reason}</p><h3>Como resolver</h3>${solution}<p class="help">A produção só continua quando você retomar a etapa.</p></section>`;
  }

  const recipeOnly=value=>Object.fromEntries(voiceFields.filter(k=>value?.[k]!==undefined).map(k=>[k,value[k]]));
  const favoriteRecipe=value=>recipeOnly(value?.voice_config||value);
  const recipeText=value=>JSON.stringify(recipeOnly(value),null,2);
  function parseRecipe(text,allowEmpty=false) {
    if(!text?.trim()&&allowEmpty)return null;
    let value;try{value=JSON.parse(text);}catch{throw Error('A configuração da voz precisa ser um JSON válido.');}
    if(!value||typeof value!=='object'||Array.isArray(value))throw Error('O JSON da voz precisa ser um objeto.');
    const inspect=(item)=>{if(!item||typeof item!=='object')return;for(const [key,v] of Object.entries(item)){if(/^(key|password|authorization|credentials?)$|api.?key|access.?token|secret|private.?key/i.test(key))throw Error('Não inclua chaves ou credenciais no JSON da voz.');inspect(v);}};
    inspect(value);
    const unknown=Object.keys(value).filter(k=>!voiceFields.includes(k));
    if(unknown.length)throw Error('Campo de voz desconhecido: '+unknown[0]);
    if(!value.provider||!value.model||!value.voice)throw Error('Informe serviço, modelo e voz no JSON.');
    return value;
  }
  function sameRecipe(a,b) {
    const sort=v=>v&&typeof v==='object'?(Array.isArray(v)?v.map(sort):Object.fromEntries(Object.keys(v).sort().map(k=>[k,sort(v[k])]))):v;
    return JSON.stringify(sort(recipeOnly(a)))===JSON.stringify(sort(recipeOnly(b)));
  }
  function favoriteOptions(selected='',placeholder='Usar a configuração atual') {
    return `<option value="">${esc(placeholder)}</option>${(C.memory?.voices||[]).map((v,i)=>`<option value="${i}" ${String(i)===String(selected)?'selected':''}>${esc(v.name||`${v.provider} · ${v.voice}`)}</option>`).join('')}`;
  }
  function captionChoices(style,scope) {
    return `<div class="tiles3 creation-caption-options" role="group" aria-label="Estilo de legenda">${captionStyles.map(key=>`<button type="button" class="btn tile-o" data-create="caption-style" data-style="${key}" data-scope="${scope}" aria-pressed="${key===style}">${typeof capPrev==='function'?capPrev(key):''}${esc(S.status?.styles?.[key]||({bounce:'Bounce',hype:'Hype',clean:'Clean'}[key]))}</button>`).join('')}</div>`;
  }
  function drawCreationChoices() {
    const target=document.querySelector('#creation-new-voice-controls');
    if(C.memory){
      let index=-1;try{const recipe=parseRecipe(C.newVoiceJSON,true);if(recipe)index=(C.memory.voices||[]).findIndex(v=>sameRecipe(favoriteRecipe(v),recipe));}catch{}
      C.newFavorite=index>=0?String(index):'';
    }
    if(target)target.innerHTML=`<label class="f">Usar voz favorita<select id="creation-new-favorite">${favoriteOptions(C.newFavorite,C.memory?.creation_profile?.completed?'Usar o perfil de voz do canal':'Usar a configuração atual')}</select></label>
      <details><summary>Configuração avançada da voz em JSON (opcional)</summary><p class="help">Preencha somente para ajustar os parâmetros deste vídeo, sem chaves API. Vazio usa o perfil do canal, uma voz favorita selecionada ou o serviço configurado.</p><label class="f">JSON da voz (opcional)<textarea id="creation-new-voice-json" data-creation-draft="newVoiceJSON" rows="7" spellcheck="false">${esc(C.newVoiceJSON)}</textarea></label></details>`;
    const captions=document.querySelector('#creation-new-captions');if(captions)captions.innerHTML=captionChoices(C.captionStyle,'new');
  }

  function mount(cid) {
    const panel = document.querySelector("#creation-panel");
    if (!panel) return;
    C.loadEpoch++;
    if(!S.creators.some(c=>c.id===cid)){panel.innerHTML='<p class="help">Abra um canal existente para criar vídeos.</p>';return;}
    if(C.cid!==cid){
      if(C.cid)C.drafts[C.cid]={pid:C.pid,theme:C.theme,duration:C.duration,references:C.references,brief:C.brief,feedback:C.feedback,section:C.section,newVoiceJSON:C.newVoiceJSON,newFavorite:C.newFavorite,captionStyle:C.captionStyle,newCaptionAppearance:C.newCaptionAppearance,reviewNarration:C.reviewNarration,reviewCaptions:C.reviewCaptions,newTouched:C.newTouched};
      const style=S.creators.find(c=>c.id===cid)?.style;
      Object.assign(C,{cid,pid:"",project:null,projects:[],memory:null,theme:"",duration:60,references:"",brief:"",feedback:"",section:"new",newVoiceJSON:'',newFavorite:'',captionStyle:captionStyles.includes(style)?style:'bounce',newCaptionAppearance:null,reviewNarration:true,reviewCaptions:true,newTouched:{}},C.drafts[cid]||{});
    }
    panel.innerHTML = `<div class="creation-workspace">
      <nav class="creation-submenu" aria-label="Opções de criação do vídeo">${Object.entries(sections).map(([key,label])=>button('section',label,`data-section="${key}" aria-controls="creation-pane-${key}" aria-pressed="false"`)).join('')}</nav>
      <div id="creation-progress" class="creation-progress" aria-live="polite"></div>
      <section id="creation-pane-new" class="creation-pane" aria-label="Novo vídeo">
      <form id="creation-new" class="creation-form">
      <label class="f">Tema do vídeo<input id="creation-theme" data-creation-draft="theme" maxlength="2000" required value="${esc(C.theme)}" placeholder="Qual assunto você quer explicar?"></label>
      <div class="row"><label class="f">Duração desejada (segundos)<input type="number" id="creation-duration" data-creation-draft="duration" min="5" max="3600" value="${esc(C.duration)}"><span class="hint">A narração define os tempos finais.</span></label></div>
      <label class="f">Referências opcionais<textarea id="creation-references" data-creation-draft="references" rows="3" placeholder="Um link por linha. A pesquisa também buscará outras fontes.">${esc(C.references)}</textarea></label>
      <label class="f">Orientações para este vídeo<textarea id="creation-brief" data-creation-draft="brief" rows="2" placeholder="Público, abordagem ou uma preferência específica.">${esc(C.brief)}</textarea></label>
      <div id="creation-new-voice-controls" class="creation-voice-controls"></div>
      <label><input type="checkbox" id="creation-review-narration" data-creation-draft="reviewNarration" ${C.reviewNarration?'checked':''}> Ouvir e aprovar a narração antes da montagem</label>
      <div><p id="creation-caption-label">Estilo e cores da legenda</p><div id="creation-new-captions"></div><div class="row creation-caption-custom-style">${button('new-caption-custom-style','Escolher cores e estilo')}</div></div>
      <label><input type="checkbox" id="creation-review-captions" data-creation-draft="reviewCaptions" ${C.reviewCaptions?'checked':''}> Validar uma prévia das legendas antes do piloto</label>
      <button class="btn primary" type="submit">Criar vídeo</button></form>
      </section>
      <section id="creation-pane-projects" class="creation-pane" aria-label="Projetos" hidden><div id="creation-list"></div><div id="creation-project"></div></section>
      <section id="creation-pane-setup" class="creation-pane" aria-label="Configurações de criação" hidden><div id="creation-profile"></div></section>
      <section id="creation-pane-memory" class="creation-pane" aria-label="Memória do canal" hidden><h2>Memória do canal</h2><div id="creation-memory"></div></section>
      <section id="creation-pane-services" class="creation-pane" aria-label="Pesquisa, voz e revisão" hidden><h2>Pesquisa, voz e revisão</h2>
      <p class="help">A pesquisa e o roteiro usam a IA já selecionada no PeakCut, por assinatura ou chave API. <a href="/app/settings/ai" data-act="go" data-v="settings" data-tab="ai">Abrir configurações de IA</a>.</p>
      <div id="creation-services"></div><p class="help">Cada etapa relê as instruções da pasta criacao_de_videos e consulta os documentos do projeto. As vozes são sintetizadas por IA.</p></section></div>`;
    C.projectStamp = ""; C.listStamp = "";
    drawCreationChoices();
    setSection(C.section);
    load().catch(error=>toast(error.message,"bad"));
  }

  function setSection(section) {
    if(!sections[section])return;
    if(section==='new'&&C.memory?.creation_profile?.completed===false)section='setup';
    C.section=section;
    for(const key of Object.keys(sections)){
      const pane=document.querySelector('#creation-pane-'+key), nav=document.querySelector(`[data-create="section"][data-section="${key}"]`);
      if(pane)pane.hidden=key!==section;
      if(nav){nav.classList.toggle('on',key===section);nav.setAttribute('aria-pressed',String(key===section));}
    }
    if(section==='services')loadVoiceCatalog();
    drawProgress();
  }

  function mediaProgressText(p) {
    const m=p?.media_progress;if(!m||p.stage!==4)return '';
    const phases={selecting:'Escolhendo o clipe',searching:'Buscando fontes alternativas',downloading:'Baixando o arquivo atual',preparing:'Preparando o arquivo baixado',retrying:'A fonte falhou; tentando outra',complete:'Seleção de mídias concluída'};
    let text=`${m.ready||0} de ${m.total||0} cenas com mídia disponível.`;
    if(projectBusy(p)&&m.phase!=='complete'&&!/revisão|compondo|verificando|alinhando|prévia|mixando/i.test(p.message||'')){
      text+=` Cena ${m.current||1}/${m.total||0}: ${phases[m.phase]||'Preparando mídia'}.`;
      if(m.attempt)text+=` Tentativa ${m.attempt}${m.attempt_limit?` de ${m.attempt_limit}`:''}.`;
      if(m.phase==='downloading'&&m.media_title)text+=` Arquivo: ${m.media_title.slice(0,120)}.`;
      if(m.phase==='downloading'&&m.downloaded_bytes){
        text+=` ${(m.downloaded_bytes/1048576).toFixed(1)} MB recebidos`;
        if(m.total_bytes)text+=` de ${(m.total_bytes/1048576).toFixed(1)} MB (${Math.min(100,Math.round(m.downloaded_bytes/m.total_bytes*100))}%)`;
        text+='.';
      }
    }
    return text;
  }

  function mediaProgressPanel(p) {
    const m=p?.media_progress;if(!m||p.stage!==4||!m.total)return '';
    const ready=Math.max(0,Math.min(m.total,m.ready||0));
    const active=projectBusy(p)&&!/revisão|compondo|verificando|alinhando|prévia|mixando/i.test(p.message||'');
    const phase=active?m.phase:ready===m.total?'complete':'waiting';
    const label={searching:'Buscando fontes',selecting:'Escolhendo clipe',downloading:'Baixando vídeo',preparing:'Preparando arquivo',retrying:'Tentando outra fonte',complete:'Clipes disponíveis',waiting:'Clipes já disponíveis'}[phase]||'Preparando clipes';
    const download=phase==='downloading'?`<div class="creation-download-progress"><div class="row"><span>Download do arquivo atual</span><strong>${m.total_bytes?Math.min(100,Math.round((m.downloaded_bytes||0)/m.total_bytes*100))+'%':'Recebendo dados'}</strong></div><progress aria-label="Download do arquivo atual" ${m.total_bytes?`max="${m.total_bytes}" value="${Math.min(m.total_bytes,m.downloaded_bytes||0)}"`:''}></progress></div>`:'';
    return `<section class="creation-media-status" aria-label="Progresso dos clipes"><div class="creation-media-status-heading"><div><strong>Clipes do vídeo</strong><p class="help">Cenas com mídia disponível</p></div><strong class="creation-media-count">${ready}<span> / ${m.total}</span></strong></div><progress aria-label="Cenas com mídia disponível" max="${m.total}" value="${ready}"></progress><div class="creation-media-status-heading"><span class="creation-media-phase">${esc(label)}</span>${active&&phase!=='complete'?`<strong>Cena ${m.current||1} de ${m.total}</strong>`:''}</div>${download}<p class="help" role="status" aria-live="polite">${esc(mediaProgressText(p))}</p></section>`;
  }

  function researchProgressPanel(p) {
    if(!p||p.stage!==1||p.status==='waiting_niche')return '';
    const r=p.research_activity||{}, active=p.status==='running';
    const message=p.message||'', phase=!active?(labels[p.status]||'Pesquisa aguardando'):
      /Revisando automaticamente/i.test(message)?'Revisando evidências':
      /Consultando evidências/i.test(message)?'Lendo e avaliando fontes':
      /Pesquisando evidências/i.test(message)?'Buscando evidências':'Preparando a pesquisa';
    const counters=p.research_activity?`<div class="creation-research-counts"><span><strong>${r.queries_done||0} de ${r.queries_total||0}</strong> consultas concluídas</span><span><strong>${r.sources_checked||0} fontes analisadas</strong></span><span><strong>${r.sources_kept||0} fontes preservadas</strong></span></div>`:
      `<p class="help">${p.source_count||0} fontes preservadas. Os contadores detalhados ficam disponíveis após reiniciar o PeakCut.</p>`;
    return `<section class="creation-media-status creation-research-status" aria-label="Acompanhamento da pesquisa"><div class="creation-media-status-heading"><strong>Acompanhamento da pesquisa</strong><span class="creation-media-phase">${esc(phase)}</span></div>${active?'<progress aria-label="Pesquisa em andamento"></progress>':''}${counters}${r.round>1?`<p class="help">Rodada complementar ${r.round-1} de até 2 · buscando confirmar as informações.</p>`:''}<p class="help" role="status">${esc(message||'Aguardando o início da pesquisa.')}</p><p class="help">As fontes preservadas são as que trouxeram informações úteis. O total de consultas pode aumentar se for preciso confirmar alguma informação.</p></section>`;
  }

  function drawProgress() {
    const target=document.querySelector('#creation-progress');if(!target)return;
    target.hidden=C.section==='setup'||(C.section==='projects'&&!C.pid);
    const p=C.section==='new'?null:C.project;
    const fallback=p?(p.status==='done'?100:['waiting_feedback','waiting_clarification'].includes(p.status)?80:Math.max(0,Math.min(80,((p.stage||1)-1)*20))):0;
    const percent=Math.max(0,Math.min(100,Math.round(Number(p?.progress?.percent??fallback)||0)));
    const currentStage=p?Math.max(1,Math.min(creationStages.length,Number(p.stage)||1)):0;
    const stage=p?.progress?.label||creationStages[Math.max(0,currentStage-1)];
    const detail=p?`${stage} · ${labels[p.status]||p.status}`:'Informe um tema para iniciar a criação.';
    const timeline=creationStages.map((name,index)=>{
      const number=index+1, complete=!!p&&(p.status==='done'||number<currentStage);
      const current=!!p&&p.status!=='done'&&number===currentStage;
      const state=complete?'Concluída':current?(labels[p.status]||'Etapa atual'):!p&&number===1?'Não iniciada':'A seguir';
      return `<li class="creation-step ${complete?'is-complete':current?'is-current':'is-upcoming'}"${current?' aria-current="step"':''}><span class="creation-step-marker" aria-hidden="true">${complete?'✓':number}</span><span class="creation-step-copy"><span class="creation-step-name">${esc(name)}</span><span class="creation-step-state">${esc(state)}</span></span></li>`;
    }).join('');
    target.innerHTML=`<div class="creation-progress-heading"><span>${p?esc(p.theme):'Progresso da criação'}</span><strong>${percent}%</strong></div>
      <div class="creation-meter" role="progressbar" aria-label="Progresso da criação do vídeo" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-valuetext="${esc(percent+'% · '+detail)}"><span style="width:${percent}%"></span></div>
      <ol class="creation-timeline" aria-label="Etapas da criação do vídeo">${timeline}</ol>
      <p class="help">${esc(detail)}</p>${researchProgressPanel(p)}${p&&p.stage!==1&&projectBusy(p)?`<p class="help" role="status">${esc(p.message||'Produção em andamento.')} ${p.status==='cancelling'?'Aguarde a interrupção.':'Aguarde; nenhuma ação é necessária agora.'}</p>`:''}`;
  }

  async function load() {
    const cid=C.cid, pid=C.pid, epoch=++C.loadEpoch;
    const [projects, settings, memory, project] = await Promise.all([api("/api/creation/projects"),api("/api/creation/settings"),api("/api/creation/memory/"+encodeURIComponent(cid)),pid?api(base()):null]);
    if(epoch!==C.loadEpoch||cid!==C.cid||!document.querySelector("#creation-panel"))return;
    C.projects = projects.filter(p=>p.creator===cid); C.settings = settings; C.memory=memory;
    drawMemory(); drawServices(); drawList(); applyProfileDefaults(); drawCreationChoices(); drawProfile();
    if(C.setupOpenedFor!==cid){C.setupOpenedFor=cid;if(C.memory?.creation_profile?.completed===false)setSection('setup');}
    if (pid) {
      const results=await api(base()+'/performance');
      if(epoch!==C.loadEpoch||cid!==C.cid||pid!==C.pid)return;
      performanceReports[performanceKey()]=results;
      C.project=project; drawProject();
    }
    else document.querySelector("#creation-project").innerHTML = "";
    drawProgress();
  }

  function showProjects() {
    C.loadEpoch++;
    C.pid="";C.project=null;C.projectStamp="";C.listStamp="";
    document.querySelector('#creation-project').innerHTML="";
    setSection('projects');drawList();
    return load();
  }

  function drawList() {
    const target=document.querySelector("#creation-list"); if(!target)return;
    const options=C.projects.filter(p=>p.id!==C.pid);
    const stamp=JSON.stringify([C.pid,options]); if(stamp===C.listStamp)return; C.listStamp=stamp;
    target.hidden=!!C.pid&&!options.length;
    if(target.hidden){target.innerHTML="";return;}
    const heading=C.pid?'Outros projetos':'Seus projetos';
    target.innerHTML=`<h2>${heading}</h2>`+(options.length ? `<ul class="creation-projects">${options.map(p=>`<li><button type="button" data-create="select" data-cid="${esc(p.creator)}" data-pid="${esc(p.id)}"><b>${esc(p.theme)}</b><span>${esc(labels[p.status]||p.status)} · etapa ${p.stage}/5</span></button>${deleteButton(p)}</li>`).join("")}</ul>` : `<p class="help">Seus vídeos em produção aparecerão aqui.</p>`);
  }

  function applyProfileDefaults(){
    const profile=C.memory?.creation_profile;if(!profile?.completed)return;
    for(const [key,value] of Object.entries({duration:profile.default_duration,captionStyle:profile.caption_style,reviewNarration:profile.review_narration,reviewCaptions:profile.review_captions})){
      if(value!==undefined&&!C.newTouched[key])C[key]=value;
    }
    const duration=document.querySelector('#creation-duration');if(duration)duration.value=C.duration;
    for(const [id,key] of [['creation-review-narration','reviewNarration'],['creation-review-captions','reviewCaptions']]){const field=document.querySelector('#'+id);if(field)field.checked=C[key];}
  }

  function drawProfile(){
    const target=document.querySelector('#creation-profile');if(!target)return;
    if(!window.PeakCutCreationProfile){target.innerHTML='<p class="help">Atualize a página para carregar as configurações de criação.</p>';return;}
    window.PeakCutCreationProfile.mount(target,{cid:C.cid,memory:C.memory,settings:C.settings,onSection:setSection,onSaved:(memory,cid)=>{
      if(C.cid!==cid)return;C.memory=memory;applyProfileDefaults();drawCreationChoices();drawMemory();
    }});
  }

  function learningPanel(m) {
    const rows=m?.learnings||[], states={observed:'Problema observado',attempted:'Correção tentada',validated:'Validado automaticamente',approved:'Aprovado pelo usuário',superseded:'Tentativa substituída'};
    return `<h3>Aprendizados da criação</h3><p class="help">Cada etapa consulta os registros atuais do canal. Tentativas não são soluções comprovadas; aprovação técnica não comprova resultado de público.</p>${rows.length?creationStages.map((name,index)=>{
      const lessons=rows.filter(r=>r.stage===index+1);
      return `<details${lessons.length?' open':''}><summary>${index+1} · ${esc(name)} · ${lessons.length} ${lessons.length===1?'aprendizado':'aprendizados'}</summary>${lessons.slice(0,50).map(r=>`<article class="creation-lesson"><strong>${esc(states[r.status]||r.status)}</strong><p><b>Problema:</b> ${esc(r.problem)}</p><p><b>Ajuste:</b> ${esc(r.improvement)}</p>${r.result?`<p><b>Resultado:</b> ${esc(r.result)}</p>`:''}<p class="help">${r.occurrences||1} ${(r.occurrences||1)===1?'ocorrência':'ocorrências'}${r.historical?' · recuperado do histórico':''}</p><details><summary>Origem e versões</summary>${(r.evidence||[]).slice(-20).map(e=>`<p>${button('select','Abrir projeto de origem',`data-cid="${esc(C.cid)}" data-pid="${esc(e.project)}"`)} · ${esc(states[e.status]||e.status)}${e.historical?' · histórico':''}</p>`).join('')}</details></article>`).join('')}${lessons.length>50?'<p class="help">Mostrando os 50 registros mais recentes desta etapa.</p>':''}</details>`;
    }).join(''):'<p class="help">Nenhum aprendizado registrado ainda. Problemas, correções e validações serão registrados durante a criação.</p>'}`;
  }

  function drawMemory() {
    const target=document.querySelector("#creation-memory"); if(!target)return;
    const m=C.memory;
    if(!C.cid||!m){target.innerHTML='<p class="help">Escolha um canal para consultar suas preferências.</p>';return;}
    target.innerHTML=`<p class="help">Nicho: ${esc(m.niche||"Ainda não definido")}${m.confirmed?" · confirmado":""}</p>
      <label class="f">Nicho para os próximos projetos<input id="creation-memory-niche" value="${esc(m.niche||"")}" maxlength="300"></label>
      ${button("save-niche","Confirmar ou alterar nicho")}
      <label class="f">Preferências (uma por linha)<textarea id="creation-preferences" rows="7">${esc((m.preferences||[]).map(p=>`${p.key}: ${p.value}`).join("\n"))}</textarea></label>
      ${button("save-memory","Salvar preferências")}
      <p class="help">As preferências são suas orientações explícitas. Problemas, melhorias e validações são registrados automaticamente nos aprendizados abaixo.</p>
      <section id="creation-learnings" aria-label="Aprendizados por etapa">${learningPanel(m)}</section>
      <h4>Vozes favoritas</h4>${(m.voices||[]).map((v,i)=>'<div class="row">'+button("use-new-favorite",v.name||`${v.provider} · ${v.voice}`,`data-index="${i}"`)+button("favorite","Usar no serviço de voz",`data-index="${i}"`)+button("remove-favorite","Remover",`data-index="${i}" aria-label="Remover voz ${esc(v.name||v.voice)}"`)+'</div><details><summary>Configuração salva</summary><pre>'+esc(recipeText(favoriteRecipe(v)))+'</pre></details>').join(" ")||'<p class="help">Salve uma voz após ouvir a narração ou em Pesquisa, voz e revisão.</p>'}`;
  }

  function voiceOptions(rows, selected, placeholder) {
    const labels=new Map(rows.map(row=>[row.id,row.name]));
    if(selected&&!labels.has(selected))labels.set(selected,selected+' · seleção atual');
    const options=[['',placeholder],...labels];
    return options.map(([id,name])=>`<option value="${esc(id)}"${id===selected?' selected':''}>${esc(name)}</option>`).join('');
  }

  let activeVoiceCatalog;

  function showCatalogVoices(catalog, keepSelection) {
    const model=document.querySelector('#creation-voice-model').value;
    const select=document.querySelector('#creation-voice-id');
    const allowed=catalog.models.find(row=>row.id===model)?.voices;
    const voices=allowed?catalog.voices.filter(row=>allowed.includes(row.id)):catalog.voices;
    const selected=keepSelection||!allowed||allowed.includes(select.value)?select.value:'';
    select.innerHTML=voiceOptions(voices,selected,voices.length?'Escolha uma voz':'Nenhuma voz encontrada');
    select.value=selected;
  }

  async function loadVoiceCatalog(force=false) {
    const service=document.querySelector('#creation-voice-provider');
    if(!service)return;
    const provider=service.value;
    if(!force&&activeVoiceCatalog?.service===service&&activeVoiceCatalog.provider===provider)return;
    const request={service,provider};
    activeVoiceCatalog=request;
    const status=document.querySelector('#creation-catalog-status');
    if(status)status.textContent='Carregando modelos e vozes…';
    try {
      const catalog=await api('/api/creation/voice-catalog/'+encodeURIComponent(provider));
      if(request!==activeVoiceCatalog||document.querySelector('#creation-voice-provider')!==service)return;
      const select=document.querySelector('#creation-voice-model'), selected=select.value;
      select.innerHTML=voiceOptions(catalog.models,selected,catalog.models.length?'Escolha um modelo':'Nenhum modelo encontrado');
      select.value=selected;
      request.catalog=catalog;
      showCatalogVoices(catalog,true);
      if(status)status.textContent=catalog.notice||'';
      const keyStatus=document.querySelector('#creation-voice-key-status');
      if(keyStatus)keyStatus.textContent='Chave de narração: '+(catalog.has_key?'configurada.':'ainda não configurada.');
    }catch(error){
      if(request!==activeVoiceCatalog||document.querySelector('#creation-voice-provider')!==service)return;
      activeVoiceCatalog=null;
      if(status)status.textContent='Não foi possível carregar as listas. Use “Atualizar listas” para tentar novamente.';
    }
  }

  function reviewFields(provider) {
    if(provider==='global')return '<p class="help">A revisão segue o serviço e o modelo das configurações gerais, incluindo assinaturas do Codex e do Claude. Não precisa de uma chave de revisão separada.</p>';
    const saved=C.settings.review,review=saved.provider===provider?saved:{};
    return `${provider==='custom'?`<label class="f">Endereço da API de revisão<input id="creation-review-base-url" type="url" value="${esc(review.base_url||'')}" placeholder="https://seu-servico/v1"></label>`:''}
      <label class="f">Chave ${provider==='gemini'?'Gemini':provider==='openai'?'OpenAI':'do serviço'} para revisão<input id="creation-review-key" type="password" autocomplete="new-password" placeholder="${review.has_key?'Configurada; vazio mantém a chave':'Configure sua chave'}"></label>
      <label class="f">Modelo de revisão<input id="creation-review-model" value="${esc(review.model||(provider==='openai'?'gpt-4o-mini':''))}" placeholder="Modelo do serviço escolhido"></label>`;
  }

  function drawServices() {
    const target=document.querySelector("#creation-services"), s=C.settings; if(!target||!s)return;
    const providers={serpapi:'SerpAPI',tavily:'Tavily',scrapedo:'Scrape.do'}, selected=s.search.provider||'serpapi';
    target.innerHTML=`<form id="creation-settings" class="creation-form">
      <label class="f">Serviço de busca<select id="creation-search-provider">${Object.entries(providers).map(([key,label])=>`<option value="${key}" ${key===selected?'selected':''}>${label}</option>`).join('')}</select></label>
      <label class="f"><span id="creation-search-key-label">Chave API do ${providers[selected]}</span><input id="creation-search-key" type="password" autocomplete="new-password" placeholder="${s.search.has_key?'Configurada; vazio mantém a chave':'Configure sua chave'}"></label>
      <p id="creation-search-key-status" class="help">${s.search.has_key?'Chave configurada para este serviço.':'Nenhuma chave configurada para este serviço.'} As chaves são salvas separadamente para cada serviço de busca.</p>
      <label class="f">Serviço de voz<select id="creation-voice-provider" data-provider="${esc(s.voice.provider)}"><option value="elevenlabs" ${s.voice.provider==="elevenlabs"?"selected":""}>ElevenLabs</option><option value="openai" ${s.voice.provider==="openai"?"selected":""}>OpenAI</option><option value="gemini" ${s.voice.provider==="gemini"?"selected":""}>Gemini / Google AI Studio</option></select></label>
      <p class="help"><span id="creation-voice-key-status">Chave de narração: ${s.voice.has_key?"configurada":"ainda não configurada"}.</span> <a href="/app/settings/ai" data-act="go" data-v="settings" data-tab="ai">Configurar em Configurações → IA</a>.</p>
      <label class="f">Modelo de voz<select id="creation-voice-model">${voiceOptions([],s.voice.model||'','Escolha um modelo')}</select></label>
      <label class="f">Voz<select id="creation-voice-id">${voiceOptions([],s.voice.voice||'','Escolha uma voz')}</select></label>
      <div class="row">${button('voices','Atualizar listas')}<span id="creation-catalog-status" class="help" role="status"></span></div>
      <label class="f">Velocidade<input id="creation-voice-speed" type="number" step="0.05" min="0.25" max="4" value="${esc(s.voice.speed||1)}"></label>
      <label class="f">Estilo de interpretação<textarea id="creation-voice-direction" rows="2">${esc(s.voice.direction||"")}</textarea></label>
      <p class="help">Gemini e modelos compatíveis de OpenAI Speech aceitam direção textual. No Gemini, a velocidade é uma orientação de fala. ElevenLabs usa os controles do modelo; instruções textuais separadas não são aplicadas automaticamente.</p>
      <p id="creation-openai-speech-note" class="help" ${s.voice.provider==='openai'?'':'hidden'}>Os modelos legados da API Speech têm encerramento anunciado para 6 de janeiro de 2027. Use um modelo atualmente compatível com esse endpoint.</p>
      <label class="f">IA para revisar a narração e o vídeo<select id="creation-review-provider">${Object.entries({global:'Usar IA global do PeakCut (padrão)',gemini:'Gemini · chave separada',openai:'OpenAI · chave separada',custom:'Outro serviço · API compatível com OpenAI'}).map(([key,label])=>`<option value="${key}" ${(s.review.provider||'global')===key?'selected':''}>${label}</option>`).join('')}</select></label>
      <p class="help">IA global: ${esc(s.review.global_ai?.label||S.status?.ai?.label||'serviço escolhido em Configurações → IA')}${s.review.global_ai?.model?' · '+esc(s.review.global_ai.model):''}.</p>
      <div id="creation-review-fields" class="creation-review-fields">${reviewFields(s.review.provider||'global')}</div>
      <p class="help">Gemini analisa o áudio e o vídeo diretamente. Os demais serviços revisam a transcrição real, pausas e medições do áudio; no vídeo, recebem imagens amostradas quando o modelo aceita imagens. Essa revisão não avalia timbre ou entonação. Você pode ouvir e aprovar a prévia da narração.</p>
      <details><summary>Contexto do modelo de texto</summary><label class="f">Limite em caracteres<input id="creation-context" type="number" min="20000" max="2000000" value="${s.max_context_chars}"></label><p class="help">Use um limite compatível com o modelo. Documentos não são cortados silenciosamente.</p></details>
      <button type="submit" class="btn primary">Salvar serviços</button>
      <div class="row">${button("sample","Ouvir amostra")}${button("save-favorite","Salvar voz favorita")}</div><div id="creation-sample"></div>
      <p class="help">As chaves ficam no servidor, separadas dos prompts e documentos. Os serviços podem cobrar pelo uso. A IA de texto é escolhida nas configurações gerais do PeakCut.</p></form>
      ${C.pid?`<p class="help">Depois de salvar, volte ao projeto e clique em <b>Retomar etapa</b>.</p>${button('select','Voltar ao projeto',`data-cid="${esc(C.cid)}" data-pid="${esc(C.pid)}"`)}`:''}`;
    if(C.section==='services')loadVoiceCatalog();
  }

  async function mountNarrationSettings(target) {
    if(!target)return;
    try {
      const settings=await api("/api/creation/settings");
      if(!target.isConnected)return;
      C.settings=settings;
      const voice=settings.voice;
      target.innerHTML=`<h2>Narração do vídeo</h2>
        <p class="help">Configure uma chave API específica para sintetizar a voz dos vídeos. A assinatura ou chave escolhida acima continua sendo usada para pesquisa e roteiro.</p>
        <form id="creation-narration-settings" class="ai-form">
          <label class="f">Serviço de narração<select id="narration-api-provider" data-provider="${esc(voice.provider)}"><option value="elevenlabs" ${voice.provider==="elevenlabs"?"selected":""}>ElevenLabs</option><option value="openai" ${voice.provider==="openai"?"selected":""}>OpenAI</option><option value="gemini" ${voice.provider==="gemini"?"selected":""}>Gemini / Google AI Studio</option></select></label>
          <label class="f">Chave API para criar narração<input id="narration-api-key" type="password" autocomplete="new-password" spellcheck="false" placeholder="${voice.has_key?"Chave salva. Deixe vazio para manter.":"Cole a chave do serviço de narração"}"><span class="hint">Essa chave fica no servidor e não é enviada aos prompts. Ela é independente da conexão de IA de texto.</span></label>
          <label class="f">Modelo de narração<input id="narration-api-model" value="${esc(voice.model||"")}" spellcheck="false"></label>
          <label class="f">Voz<input id="narration-api-voice" value="${esc(voice.voice||"")}" spellcheck="false"><span class="hint">Você também pode consultar vozes, ouvir amostras e salvar favoritas na aba Criar vídeo.</span></label>
          <p id="narration-api-key-status" class="help" role="status">${voice.has_key?"Chave de narração configurada.":"Nenhuma chave de narração configurada."}</p>
          <div class="row"><button type="submit" class="btn primary">Salvar narração</button></div>
          <p class="help">Para criar um vídeo, abra um canal e selecione a aba Criar vídeo.</p>
        </form>`;
    }catch(error){
      if(target.isConnected)target.innerHTML=`<h2>Narração do vídeo</h2><p class="help" role="alert">${esc(error.message)}</p>`;
    }
  }

  async function saveNarrationSettings() {
    const value=name=>document.querySelector("#narration-api-"+name).value.trim();
    const voice={provider:value("provider"),model:value("model"),voice:value("voice")};
    if(value("key"))voice.key=value("key");
    C.settings=await send("/api/creation/settings",{voice},"PUT");
    const input=document.querySelector("#narration-api-key");
    if(input)input.value="";
  }

  function changeVoiceProvider(element) {
    const defaults={elevenlabs:{model:"eleven_multilingual_v2",voice:""},openai:{model:"gpt-4o-mini-tts",voice:"coral"},gemini:{model:"gemini-2.5-flash-preview-tts",voice:"Kore"}};
    const previous=element.dataset.provider||C.settings?.voice.provider;
    if(!defaults[element.value])return;
    const narration=element.id==="narration-api-provider";
    const fields={};
    for(const field of ["model","voice"]) {
      const id=narration?"#narration-api-"+field:"#creation-voice-"+(field==="voice"?"id":field);
      fields[field]=document.querySelector(id);
    }
    if(defaults[previous])C.voiceDrafts[previous]={model:fields.model?.value||"",voice:fields.voice?.value||""};
    const next=C.voiceDrafts[element.value]||defaults[element.value];
    for(const field of ["model","voice"])if(fields[field]){
      if(!narration)fields[field].innerHTML=voiceOptions([],next[field],field==='model'?'Escolha um modelo':'Escolha uma voz');
      fields[field].value=next[field];
    }
    const key=document.querySelector("#narration-api-key");
    if(key){key.value="";key.placeholder="Cole a chave do serviço de narração selecionado";}
    const status=document.querySelector(narration?"#narration-api-key-status":"#creation-voice-key-status");
    if(status)status.textContent="Salve a seleção e confira a chave do serviço de narração.";
    element.dataset.provider=element.value;
    if(!narration){
      const note=document.querySelector('#creation-openai-speech-note');
      if(note)note.hidden=element.value!=='openai';
      return loadVoiceCatalog(true);
    }
  }

  function narrationKey() {return `${C.cid}:${C.pid}:${C.project?.narration_preview?.sha256||'draft'}`;}
  function narrationReview(p) {
    const preview=p.narration_preview;if(!preview?.audio)return '';
    const audio=`<audio controls aria-label="Prévia da narração" preload="metadata" src="${file(preview.audio)}"></audio>`;
    if(p.status!=='waiting_narration')return `<details><summary>Ouvir narração</summary>${audio}</details>`;
    const key=narrationKey();
    if(C.reviewDrafts[key]===undefined)C.reviewDrafts[key]=recipeText(preview.voice_config||p.voice_config||{});
    return `<section class="creation-review-preview"><h3>Revise a narração antes da montagem</h3><p class="help">Ouça a narração inteira e confira a voz, o ritmo e a pronúncia. A montagem aguarda sua aprovação.</p>${audio}
      ${p.narration_review?.methods?.includes('transcript_and_measurements')?'<p class="help">A revisão automática usou a transcrição e medições do áudio. Timbre e entonação precisam ser conferidos ao ouvir esta prévia.</p>':''}
      <label class="f">Voz favorita<select id="creation-review-favorite">${favoriteOptions('','Configuração desta prévia')}</select></label>
      <details><summary>Configuração desta voz em JSON</summary><label class="f">JSON usado para gerar a voz<textarea id="creation-review-voice-json" rows="8" spellcheck="false">${esc(C.reviewDrafts[key])}</textarea></label><p class="help">A prévia acima foi gerada com a configuração registrada. Depois de alterar a voz ou o JSON, gere uma nova prévia para ouvi-la.</p></details>
      <p class="help" id="creation-voice-review-status" role="status"></p>
      <label><input type="checkbox" id="creation-save-approved-voice"> Salvar esta voz e suas configurações nas favoritas do canal</label>
      <label class="f">Nome da voz favorita<input id="creation-approved-voice-name" maxlength="160" placeholder="Por exemplo: narração calma de ciência"></label>
      <div class="row creation-narration-actions">${button('retry-narration','Gerar nova prévia da narração')}${button('approve-narration','Aprovar narração e continuar','',true)}</div></section>`;
  }
  function updateNarrationApproval() {
    const p=C.project;if(p?.status!=='waiting_narration')return;
    const text=document.querySelector('#creation-review-voice-json')?.value??C.reviewDrafts[narrationKey()];
    const approve=document.querySelector('[data-create="approve-narration"]'),status=document.querySelector('#creation-voice-review-status');
    let issue='';try{if(!sameRecipe(parseRecipe(text),p.narration_preview.voice_config||p.voice_config))issue='Configuração alterada. Gere uma nova prévia antes de aprovar.';}catch(error){issue=error.message;}
    if(approve)approve.disabled=!!issue;
    if(status)status.textContent=issue;
  }
  const captionKey = () => `${C.cid}:${C.pid}:${C.project?.captions_preview?.sha256||'draft'}`;
  function captionDraft() {
    const p=C.project,key=captionKey();
    if(!C.captionDrafts[key])C.captionDrafts[key]={text:'',style:p?.captions_preview?.style||p?.caption_style||'bounce',appearance:p?.caption_appearance||null,previewAppearance:p?.captions_preview?.appearance??p?.caption_appearance??null};
    return C.captionDrafts[key];
  }
  const sameAppearance = (a,b) => ['ink','accent','outline','size','y'].every(k=>(a?.[k]??null)===(b?.[k]??null));
  function captionReview(p) {
    if(p.status!=='waiting_captions')return '';
    const preview=p.captions_preview;
    const draft=captionDraft();
    C.captionReviewKey=captionKey();C.captionReviewStyle=draft.style;
    return `<section class="creation-review-preview"><h3>Revise as legendas antes do piloto</h3><p class="help">Confira o estilo, o tamanho e a posição das legendas no trecho e na imagem abaixo.</p>
      <div id="creation-review-caption-options">${captionChoices(C.captionReviewStyle,'review')}</div>
      <div class="row creation-caption-custom-style">${button('caption-custom-style','Estilo personalizado')}</div>
      <div class="creation-caption-review-grid"><div class="creation-caption-media">
      ${preview?.video?`<video class="creation-preview" controls playsinline preload="metadata" src="${file(preview.video)}"></video>`:''}
      ${preview?.image?`<details><summary>Ver imagem da prévia</summary><img class="creation-caption-still" src="${file(preview.image)}" alt="Prévia do estilo de legenda em um quadro do vídeo"></details>`:''}
      </div><div class="creation-caption-corrections">
      <label class="f">Correções nesta prévia<textarea id="creation-caption-corrections" rows="3" maxlength="4000" placeholder="Ex.: corrija a grafia de um nome, remova a caixa preta ou mova o texto da cena que cobre a legenda.">${esc(draft.text)}</textarea></label>
      <p class="help">Peça à IA correções no texto ou nas sobreposições. Ajuste a aparência em Estilo personalizado.</p>
      <div class="row">${button('correct-captions','Pedir correção e gerar prévia',!preview?.sha256?'disabled':'')}</div>
      <p class="help" id="creation-caption-review-status" role="status"></p><div class="row">${button('preview-captions','Gerar prévia com este estilo')}${preview?.sha256?button('approve-captions','Aprovar legendas e montar o piloto','',true):''}</div></div></div></section>`;
  }
  function updateCaptionApproval() {
    const p=C.project;if(p?.status!=='waiting_captions')return;
    const draft=captionDraft(),textPending=!!draft.text.trim();
    const changed=p.captions_preview?.style!==draft.style||!sameAppearance(draft.appearance,draft.previewAppearance);
    const approve=document.querySelector('[data-create="approve-captions"]'),status=document.querySelector('#creation-caption-review-status');
    if(approve)approve.disabled=changed||textPending;
    if(status)status.textContent=textPending?'Envie ou apague o pedido de correção antes de aprovar.':changed?'Gere uma nova prévia com o estilo escolhido antes de aprovar.':'';
  }

  function drawProject() {
    const target=document.querySelector("#creation-project"), p=C.project; if(!target||!p)return;
    drawProgress();
    const message=target.querySelector?.('.creation-message');if(message)message.textContent=p.message||'';
    const mediaPanel=document.querySelector('#creation-media-live');if(mediaPanel)mediaPanel.innerHTML=mediaProgressPanel(p);
    const stamp=JSON.stringify({...p,progress:undefined,research_activity:undefined,render_progress:undefined,media_progress:undefined,updated:undefined,message:p.status==='pending'?p.message:undefined,metrics:undefined,publicationResults:performanceReports[performanceKey()],reviewSettings:p.status==='pending'?C.settings?.review:undefined}); if(stamp===C.projectStamp)return; C.projectStamp=stamp;
    const active=["queued","running","cancelling"].includes(p.status);
    const docs=Object.entries(p.documents||{}).map(([name,item])=>{
      const previous=Array.from({length:Math.max(0,item.revision-1)},(_,i)=>i+1).map(r=>`<a href="${file(item.path.replace(/r\d+\.md$/,`r${String(r).padStart(4,"0")}.md`))}" target="_blank" rel="noopener">r${r}</a>`).join(" · ");
      return `<li><a href="${file(item.path)}" target="_blank" rel="noopener">${esc(name)}</a> <span class="help">r${item.revision}</span>${previous?`<details><summary>Versões anteriores</summary>${previous}</details>`:""}</li>`;
    }).join("");
    const reviewing=['waiting_narration','waiting_captions'].includes(p.status);
    const video=p.artifacts?.final||(!reviewing&&p.stage>=4?p.artifacts?.pilot:null);
    let actions="";
    if(p.status==="waiting_niche") actions=`<label class="f">Nicho do canal<input id="creation-niche" value="${esc(p.niche_proposal?.niche||C.memory?.niche||"")}" placeholder="Informe ou corrija o nicho"></label><p class="help">${esc(p.niche_proposal?.reason||p.niche_proposal?.evidence?.message||"Confirme o nicho para iniciar a pesquisa.")}</p>${button("confirm-niche","Confirmar nicho e continuar","",true)} ${button("infer-niche","Analisar canal novamente")}`;
    else if(p.status==="waiting_references") actions=`<p>A pesquisa será revisada automaticamente ao retomar.</p><div class="row">${button("run","Retomar produção","",true)}</div>`;
    else if(p.status==='waiting_narration'||p.status==='waiting_captions')actions='';
    else if(active) actions=button("cancel","Interromper execução");
    else if(p.status!=="done") actions=button("run","Retomar etapa",C.uploadingMedia[`${C.cid}:${C.pid}`]?'disabled title="Aguarde o envio da mídia terminar"':reviewSetupPause(p)&&missingReviewSettings().length?'disabled title="Confira a IA escolhida para a revisão antes de retomar"':'',true);
    const feedback=video&&!active&&p.status!=="done"?`<section class="creation-feedback"><h3>Revisão</h3>${p.questions?.length?`<ul>${p.questions.map(q=>`<li>${esc(q)}</li>`).join("")}</ul>`:""}<label class="f">Ajustes ou respostas<textarea id="creation-feedback" data-creation-draft="feedback" rows="4" placeholder="Indique o trecho, o que incomoda e como gostaria que ficasse.">${esc(C.feedback)}</textarea></label><label><input type="checkbox" id="creation-remember"> Salvar este pedido também nas preferências do canal</label><div class="row">${button("feedback","Enviar ajustes")}${p.status==="waiting_feedback"?button("approve",`Aprovar piloto r${p.revision} e finalizar`,"",true):""}</div></section>`:"";
    const resultsOpen=target.querySelector?.("[data-performance-panel]")?.open;
    const previousStage=Number(p.stage)-1;
    const previousDisabled=active||previousStage<1||!!C.uploadingMedia[`${C.cid}:${C.pid}`];
    const previousHelp=active?'Interrompa a execução antes de voltar.':previousStage<1?'Você já está na primeira etapa.':C.uploadingMedia[`${C.cid}:${C.pid}`]?'Aguarde o envio da mídia terminar.':`Refazer ${creationStages[previousStage-1]}. As aprovações posteriores precisarão ser feitas novamente.`;
    target.innerHTML=`<section class="creation-current"><div class="row">${button('back-projects','← Voltar para projetos')}${button('previous-stage','← Voltar etapa',`${previousDisabled?'disabled ':''}title="${esc(previousHelp)}"`)}${deleteButton(p)}</div>${!previousDisabled?`<p class="help">Voltar etapa gera uma nova versão de ${esc(creationStages[previousStage-1])}. As aprovações posteriores precisarão ser feitas novamente.</p>`:''}<h2>${esc(p.theme)}</h2><p class="help">${esc(labels[p.status]||p.status)} · etapa ${p.stage}/5 · 9:16</p>${p.status==='pending'?pauseNotice(p):active?'':`<p class="creation-message">${esc(p.message||"")}</p>`}
      <div id="creation-media-live">${mediaProgressPanel(p)}</div>
      ${narrationReview(p)}${captionReview(p)}
      ${video?`<video class="creation-preview" controls playsinline preload="metadata" src="${file(video)}"></video><p class="help">${p.artifacts?.final?"Exportação final · 1080×1920":"Último piloto gerado · 540×960"} · narração sintetizada por IA</p>`:""}
      <div class="creation-controls">${actions}</div>${feedback}
      ${performancePanel(p)}
      ${!active&&!mediaPause(p)?`<section class="creation-media"><h3>Adicionar mídia ao projeto</h3>${mediaUpload()}</section>`:''}
      ${p.artifacts?.final?`<div class="row"><a class="btn primary" href="${file(p.artifacts.final,true)}">Baixar vídeo final</a>${p.artifacts.subtitles?`<a class="btn" href="${file(p.artifacts.subtitles,true)}">Baixar legendas</a>`:""}</div>`:""}
      ${p.artifacts?.timeline?`<p><a href="${file(p.artifacts.timeline,true)}">Baixar timeline</a> · <a href="${base()}/bundle">Baixar projeto e materiais</a></p>`:""}
      <details ${docs?"open":""}><summary>Documentos e referências</summary><ul class="creation-documents">${docs||"<li>Os documentos aparecerão conforme as etapas forem concluídas.</li>"}</ul></details>
      ${!active?`<details><summary>Refazer uma etapa</summary><div class="row"><label class="f">Etapa<select id="creation-restart"><option value="1">1 · Pesquisa</option><option value="2">2 · Roteiro</option><option value="3">3 · Narração</option><option value="4" selected>4 · Montagem</option></select></label>${button("restart","Refazer a partir desta etapa")}</div><p class="help">As versões anteriores são preservadas. Refazer invalida a aprovação da versão atual.</p></details>`:""}</section>`;
    const resultsPanel=target.querySelector?.("[data-performance-panel]");if(resultsPanel&&resultsOpen)resultsPanel.open=true;
    updateNarrationApproval();updateCaptionApproval();
  }

  async function saveServices() {
    const value=id=>document.querySelector(id)?.value||"";
    const provider=value('#creation-review-provider')||C.settings.review.provider||'global';
    const body={search:{provider:value('#creation-search-provider')||C.settings.search.provider||'serpapi'},voice:{provider:value("#creation-voice-provider"),model:value("#creation-voice-model"),voice:value("#creation-voice-id"),speed:Number(value("#creation-voice-speed")),direction:value("#creation-voice-direction")},review:{provider},max_context_chars:Number(value("#creation-context"))};
    if(provider!=='global'){
      body.review.model=value('#creation-review-model');
      if(provider==='custom')body.review.base_url=value('#creation-review-base-url');
      if(value('#creation-review-key'))body.review.key=value('#creation-review-key');
    }
    if(value('#creation-search-key'))body.search.key=value('#creation-search-key');
    C.settings=await send("/api/creation/settings",body,"PUT");
  }

  async function decision(action, extra={}) {
    const cid=C.cid,pid=C.pid;
    await send(base()+"/decision",{action,...extra});
    if(C.cid!==cid||C.pid!==pid)return false;
    await load();
    return C.cid===cid&&C.pid===pid;
  }

  async function saveChannelMemory(value) {
    const cid=C.cid;
    const memory=await send("/api/creation/memory/"+cid,value,"PUT");
    if(C.cid!==cid)return;
    C.memory=memory;drawMemory();
  }

  async function act(action, element) {
    if(action==='performance-suggest'){
      performanceDraft().learning=performanceReports[performanceKey()]?.suggestion?.text||'';
      performanceDraft().confirm=false;C.projectStamp='';drawProject();return;
    }
    if(action.startsWith('performance-'))return savePerformance(action.slice('performance-'.length));
    if(action==='delete-project'){
      const cid=C.cid,pid=element.dataset.pid;
      const project=element.dataset.cid===cid&&C.projects.find(p=>p.id===pid&&p.creator===cid);
      if(!project)throw Error('Este projeto não pertence ao canal aberto.');
      if(projectBusy(project))throw Error('Interrompa a produção antes de excluir o projeto.');
      if(!await ask('Excluir projeto permanentemente?',`Excluir “${project.theme}”? A exclusão é permanente: vídeos, áudios, documentos, referências e demais arquivos deste projeto serão apagados. Esta ação não pode ser desfeita.`, 'Excluir permanentemente',true))return;
      if(C.cid!==cid)return;
      await send(`/api/creation/projects/${encodeURIComponent(cid)}/${encodeURIComponent(pid)}`,{confirm:pid},'DELETE');
      if(C.drafts[cid]?.pid===pid){C.drafts[cid].pid='';C.drafts[cid].section='projects';}
      if(C.cid!==cid)return;
      C.projects=C.projects.filter(p=>p.id!==pid);C.listStamp='';
      if(C.pid===pid)await showProjects();else {drawList();await load();}
      toast('Projeto excluído permanentemente.','ok');return;
    }
    if(action==='back-projects'||(action==='section'&&element.dataset.section==='projects'))return showProjects();
    if(action==='configure-review'){
      drawServices();setSection('services');
      const review=C.settings?.review||{},field=document.querySelector((review.provider||'global')==='global'?'#creation-review-provider':!review.has_key?'#creation-review-key':'#creation-review-model');
      field?.scrollIntoView({block:'center'});field?.focus({preventScroll:true});return;
    }
    if(action==="section")return setSection(element.dataset.section);
    if(action==='caption-style'){
      if(!captionStyles.includes(element.dataset.style))throw Error('Estilo de legenda inválido.');
      const review=element.dataset.scope==='review';
      if(review){C.captionReviewStyle=element.dataset.style;captionDraft().style=C.captionReviewStyle;const target=document.querySelector('#creation-review-caption-options');if(target)target.innerHTML=captionChoices(C.captionReviewStyle,'review');updateCaptionApproval();}
      else {C.captionStyle=element.dataset.style;C.newTouched.captionStyle=true;const target=document.querySelector('#creation-new-captions');if(target)target.innerHTML=captionChoices(C.captionStyle,'new');}
      return;
    }
    if(action==='approve-narration'){
      const preview=C.project?.narration_preview;if(C.project?.status!=='waiting_narration'||!preview?.sha256)throw Error('Aguarde uma prévia da narração para aprovar.');
      const text=document.querySelector('#creation-review-voice-json')?.value??C.reviewDrafts[narrationKey()];
      if(!sameRecipe(parseRecipe(text),preview.voice_config||C.project.voice_config))throw Error('Gere uma nova prévia da voz alterada antes de aprovar.');
      return decision('approve_narration',{sha256:preview.sha256,save_favorite:document.querySelector('#creation-save-approved-voice')?.checked===true,name:document.querySelector('#creation-approved-voice-name')?.value.trim()||''});
    }
    if(action==='retry-narration')return decision('retry_narration',{voice_config:parseRecipe(document.querySelector('#creation-review-voice-json')?.value??C.reviewDrafts[narrationKey()])});
    if(action==='new-caption-custom-style'){
      const cid=C.cid;
      return openInteractionStyles(cid,{mode:'captions',appearance:C.newCaptionAppearance,preset:C.captionStyle,onSave:async appearance=>{
        if(C.cid!==cid)return;
        C.newCaptionAppearance=appearance;C.newTouched.newCaptionAppearance=true;
        toast('Cores e estilo definidos para este vídeo.','ok');
      }});
    }
    if(action==='caption-custom-style'){
      if(C.project?.status!=='waiting_captions')return;
      const cid=C.cid,pid=C.pid,key=captionKey(),draft=captionDraft();
      return openInteractionStyles(cid,{mode:'captions',appearance:draft.appearance,preset:draft.style,onSave:async appearance=>{
        if(C.cid!==cid||C.pid!==pid||captionKey()!==key||C.project?.status!=='waiting_captions')return;
        draft.appearance=appearance;updateCaptionApproval();
        await decision('preview_captions',{style:draft.style,appearance});
      }});
    }
    if(action==='preview-captions'){const draft=captionDraft();return decision('preview_captions',{style:draft.style,appearance:draft.appearance});}
    if(action==='correct-captions'){
      const preview=C.project?.captions_preview,draft=captionDraft(),text=draft.text.trim();
      if(C.project?.status!=='waiting_captions'||!preview?.sha256)throw Error('Aguarde uma prévia das legendas para pedir a correção.');
      if(!text)throw Error('Descreva o que deseja corrigir nesta prévia.');
      const submitted=draft.text;
      if(await decision('correct_captions',{sha256:preview.sha256,style:draft.style,text})){
        if(draft.text===submitted)draft.text='';
        C.projectStamp='';drawProject();
      }
      return;
    }
    if(action==='approve-captions'){
      const preview=C.project?.captions_preview;if(C.project?.status!=='waiting_captions'||!preview?.sha256)throw Error('Aguarde uma prévia das legendas para aprovar.');
      const draft=captionDraft();
      if(draft.text.trim())throw Error('Envie ou apague o pedido de correção antes de aprovar.');
      if(preview.style!==draft.style||!sameAppearance(draft.appearance,draft.previewAppearance))throw Error('Gere uma prévia com o estilo escolhido antes de aprovar.');
      return decision('approve_captions',{sha256:preview.sha256});
    }
    if(action==='use-new-favorite'){
      const index=Number(element.dataset.index),voice=C.memory?.voices?.[index];if(!voice)throw Error('Voz favorita não encontrada.');
      C.newFavorite=String(index);C.newVoiceJSON=recipeText(favoriteRecipe(voice));drawCreationChoices();setSection('new');return;
    }
    if(action==="select") {if(element.dataset.cid!==C.cid||!C.projects.some(p=>p.id===element.dataset.pid&&p.creator===C.cid))throw Error("Este projeto não pertence ao canal aberto.");C.pid=element.dataset.pid;C.projectStamp="";setSection('projects');return load();}
    if(action==="confirm-niche")return decision("confirm_niche",{niche:document.querySelector("#creation-niche").value});
    if(action==="infer-niche")return decision("niche");
    if(action==="run"||action==="cancel")return decision(action);
    if(action==="advance")return decision("advance_references");
    if(action==="deepen")return decision("deepen_research");
    if(action==="approve")return decision("approve",{revision:C.project.revision});
    if(action==="feedback") {if(await decision("feedback",{text:C.feedback,remember:document.querySelector("#creation-remember").checked}))C.feedback="";return;}
    if(action==='previous-stage'){
      const p=C.project,stage=Number(p?.stage)-1;
      if(!p||stage<1||stage>4||['running','queued','cancelling'].includes(p.status)||C.uploadingMedia[`${C.cid}:${C.pid}`])return;
      return decision('restart',{stage});
    }
    if(action==="restart")return decision("restart",{stage:Number(document.querySelector("#creation-restart").value)});
    if(action==="save-niche") {const niche=document.querySelector("#creation-memory-niche").value.trim();if(!niche)throw Error("Informe o nicho do canal.");await saveChannelMemory({niche,confirmed:true});return toast("Nicho salvo para os próximos projetos.","ok");}
    if(action==="save-memory") {
      const preferences=document.querySelector("#creation-preferences").value.split("\n").filter(v=>v.trim()).map(v=>{const colon=v.indexOf(":");return {key:colon>0?v.slice(0,colon).trim():"preferência",value:colon>0?v.slice(colon+1).trim():v.trim(),status:"declared",source:"user"};});
      await saveChannelMemory({preferences});return toast("Preferências salvas.","ok");
    }
    if(action==="voices")return loadVoiceCatalog(true);
    if(action==="sample") {await saveServices();const result=await send("/api/creation/voice-sample",{});document.querySelector("#creation-sample").innerHTML=`<audio controls src="${esc(result.url)}"></audio>`;return;}
    if(action==="save-favorite") {const cid=C.cid;if(!cid)throw Error("Escolha um canal primeiro.");await saveServices();if(C.cid!==cid)return;const v=C.settings.voice;if(!v.voice||!v.model)throw Error("Escolha uma voz e um modelo.");await saveChannelMemory({voices:[...(C.memory?.voices||[]),{...recipeOnly(v),name:`${v.provider} · ${v.voice}`}].slice(-100)});return toast("Voz favorita salva.","ok");}
    if(action==="favorite") {const v=C.memory.voices[Number(element.dataset.index)];C.settings=await send("/api/creation/settings",{voice:favoriteRecipe(v),replace_voice:true},"PUT");drawServices();return toast("Voz selecionada. Confira a chave do provedor.","ok");}
    if(action==="remove-favorite") {const voices=C.memory.voices.filter((_,index)=>index!==Number(element.dataset.index));await saveChannelMemory({voices});return toast("Voz removida dos favoritos.","ok");}
    if(action==="upload") {
      const input=document.querySelector('#creation-asset');if(!input)return;
      input.value='';input.click();return;
    }
  }

  document.addEventListener("click",async event=>{const element=event.target.closest("[data-create]");if(!element)return;event.preventDefault();element.disabled=true;try{await act(element.dataset.create,element);}catch(error){toast(error.message,"bad");}finally{element.disabled=false;updateCaptionApproval();}});
  document.addEventListener("input",event=>{const pf=event.target.dataset?.performanceDraft;if(pf)performanceDraft()[pf]=event.target.type==='checkbox'?event.target.checked:event.target.value;const key=event.target.dataset?.creationDraft;if(key){C[key]=event.target.type==='checkbox'?event.target.checked:event.target.value;C.newTouched[key]=true;}if(event.target.id==='creation-review-voice-json'){C.reviewDrafts[narrationKey()]=event.target.value;updateNarrationApproval();}if(event.target.id==='creation-caption-corrections'){captionDraft().text=event.target.value;updateCaptionApproval();}});
  document.addEventListener("change",async event=>{
    const performanceField=event.target.dataset?.performanceDraft;if(performanceField)performanceDraft()[performanceField]=event.target.type==='checkbox'?event.target.checked:event.target.value;
    if(event.target.id==='creation-asset'){
      try{await uploadMedia(event.target);}catch(error){toast(error.message,'bad');}return;
    }
    if(event.target.id==='creation-review-provider'){
      const fields=document.querySelector('#creation-review-fields');if(fields)fields.innerHTML=reviewFields(event.target.value);return;
    }
    if(event.target.id==='creation-search-provider'){
      const provider=event.target.value, names={serpapi:'SerpAPI',tavily:'Tavily',scrapedo:'Scrape.do'};
      if(!names[provider])return;
      const search=C.settings.search, configured=search.providers?.[provider]?.has_key??(provider===(search.provider||'serpapi')&&search.has_key);
      const key=document.querySelector('#creation-search-key');if(key){key.value='';key.placeholder=configured?'Configurada; vazio mantém a chave':'Configure sua chave';}
      const label=document.querySelector('#creation-search-key-label');if(label)label.textContent='Chave API do '+names[provider];
      const status=document.querySelector('#creation-search-key-status');if(status)status.textContent=(configured?'Chave configurada para este serviço.':'Nenhuma chave configurada para este serviço.')+' As chaves são salvas separadamente para cada serviço de busca.';
      return;
    }
    const target=event.target;
    if(["narration-api-provider","creation-voice-provider"].includes(target.id))return changeVoiceProvider(target);
    if(target.id==='creation-voice-model'&&activeVoiceCatalog?.catalog)return showCatalogVoices(activeVoiceCatalog.catalog,false);
    if(['creation-review-narration','creation-review-captions'].includes(target.id)){const key=target.id==='creation-review-narration'?'reviewNarration':'reviewCaptions';C[key]=target.checked;C.newTouched[key]=true;return;}
    if(['creation-new-favorite','creation-review-favorite'].includes(target.id)){
      const review=target.id==='creation-review-favorite';
      const favorite=target.value===''?null:C.memory?.voices?.[Number(target.value)];
      if(target.value!==''&&!favorite)return;
      const value=favorite?recipeText(favoriteRecipe(favorite)):review?recipeText(C.project?.narration_preview?.voice_config||C.project?.voice_config||{}):'';
      const editor=document.querySelector(review?'#creation-review-voice-json':'#creation-new-voice-json');if(editor)editor.value=value;
      if(review){C.reviewDrafts[narrationKey()]=value;updateNarrationApproval();}else{C.newVoiceJSON=value;C.newFavorite=target.value;}
    }
  });
  document.addEventListener("submit",async event=>{
    if(!["creation-new","creation-settings","creation-narration-settings"].includes(event.target.id))return;
    event.preventDefault();const button=event.target.querySelector('button[type="submit"]');button.disabled=true;
    try {
      if(event.target.id==="creation-narration-settings"){await saveNarrationSettings();await mountNarrationSettings(document.querySelector("#narration-settings"));toast("Configuração de narração salva.","ok");}
      else if(event.target.id==="creation-settings"){await saveServices();drawServices();drawProject();toast("Serviços salvos.","ok");}
      else {const cid=C.cid;if(!cid)throw Error("Escolha um canal primeiro.");if(C.memory?.creation_profile?.completed===false){setSection('setup');throw Error('Conclua as Configurações de criação deste canal antes de produzir um vídeo.');}const voice_config=parseRecipe(document.querySelector('#creation-new-voice-json')?.value??C.newVoiceJSON,true);const p=await send("/api/creation/projects",{creator:cid,theme:C.theme,duration:Number(C.duration),references:C.references,brief:C.brief,voice_config,caption_style:C.captionStyle,caption_appearance:C.newCaptionAppearance,review_narration:C.reviewNarration,review_captions:C.reviewCaptions});if(C.cid!==cid){C.drafts[cid]={...(C.drafts[cid]||{}),pid:p.id,section:'projects'};return;}C.pid=p.id;setSection('projects');await load();}
    }catch(error){toast(error.message,"bad");}finally{button.disabled=false;}
  });

  function refresh(projects) {
    if(!document.querySelector("#creation-panel"))return;
    if(C.section==='memory'&&!C.learningLoading&&Date.now()-(C.learningLoadedAt||0)>10000){
      const cid=C.cid;C.learningLoading=true;C.learningLoadedAt=Date.now();
      api('/api/creation/memory/'+encodeURIComponent(cid)).then(m=>{
        if(C.cid!==cid)return;
        C.memory={...C.memory,learnings:m.learnings||[]};
        const panel=document.querySelector('#creation-learnings');if(panel)panel.innerHTML=learningPanel(C.memory);
      }).catch(()=>{}).finally(()=>{C.learningLoading=false;});
    }
    if(C.pid&&!C.performanceLoading){
      const key=performanceKey(),cid=C.cid,pid=C.pid;C.performanceLoading=true;
      api(base()+'/performance').then(data=>{if(cid===C.cid&&pid===C.pid){performanceReports[key]=data;drawProject();}}).catch(()=>{}).finally(()=>{C.performanceLoading=false;});
    }
    if(Array.isArray(projects)){C.projects=projects.filter(p=>p.creator===C.cid);drawList();const current=C.projects.find(p=>p.id===C.pid);if(current){C.project=current;drawProject();}}
  }
  return {mount,refresh,mountNarrationSettings};
})();
