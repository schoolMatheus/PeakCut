/* Channel setup has its own drafts, separate from an individual video's settings. */
window.PeakCutCreationProfile=(()=>{
  const fields=['step','niche','niche_confirmed','audience','reference_channels','reference_notes','voice_direction','voice_config','script_style','editing_style','caption_style','default_duration','review_narration','review_captions'];
  const steps=['Canal e público','Referências e voz','Edição e padrões'];
  const cache={};let current=null;
  const stable=value=>value&&typeof value==='object'?(Array.isArray(value)?value.map(stable):Object.fromEntries(Object.keys(value).sort().map(k=>[k,stable(value[k])]))):value;
  const pick=value=>Object.fromEntries(fields.filter(k=>value[k]!==undefined).map(k=>[k,value[k]]));
  const btn=(action,label,primary=false)=>`<button type="button" class="btn ${primary?'primary':''}" data-profile-action="${action}">${esc(label)}</button>`;
  const input=(key,label,value,options='')=>`<label class="f">${label}<input data-profile-field="${key}" value="${esc(value??'')}" ${options}></label>`;
  const area=(key,label,value,placeholder='')=>`<label class="f">${label}<textarea data-profile-field="${key}" rows="3" placeholder="${esc(placeholder)}">${esc(value??'')}</textarea></label>`;

  function mount(target,options){
    if(!target||!options.memory?.creation_profile)return;
    const cid=options.cid,server=options.memory.creation_profile,signature=JSON.stringify(server);
    let state=cache[cid];
    if(!state||(!state.dirty&&!state.busy&&state.signature!==signature)){
      state=cache[cid]={draft:JSON.parse(signature),savedRecipe:server.voice_config,signature,dirty:false,busy:false,proposal:null,nicheProposal:null,message:''};
    }
    current={...options,target,state};draw();
  }
  function draw(){
    const c=current;if(!c?.target.isConnected&&c?.target.isConnected!==undefined)return;
    if(!c)return;
    const s=c.state,p=s.draft,step=Math.max(1,Math.min(3,Number(p.step)||1));
    const favorites=c.memory.voices||[];
    const favorite=favorites.findIndex(v=>JSON.stringify(stable(v.voice_config||v))===JSON.stringify(stable(p.voice_config)));
    let body='';
    if(step===1)body=`<h3>Defina o canal e para quem ele fala</h3>
      ${input('niche','Nicho do canal',p.niche,'maxlength="300" placeholder="Por exemplo: divulgação científica"')}
      <div>${btn('suggest-niche','Sugerir nicho a partir do canal')}</div>
      ${s.nicheProposal?`<div class="creation-profile-proposal"><p>${esc(s.nicheProposal.reason||'Confira a sugestão antes de confirmar o nicho.')}</p>${s.nicheProposal.niche?`<p>${esc(s.nicheProposal.niche)}</p>${btn('use-niche','Usar este nicho')}`:'<p>Informe o nicho no campo acima.</p>'}</div>`:''}
      <label><input type="checkbox" data-profile-field="niche_confirmed" ${p.niche_confirmed?'checked':''}> Confirmo que este é o nicho do canal</label>
      ${area('audience','Público e objetivo do canal',p.audience,'Quem você quer alcançar e o que essa pessoa deve aprender ou sentir?')}`;
    if(step===2)body=`<h3>Referências do nicho e perfil de voz</h3>
      ${area('reference_channels','Canais ou vídeos de referência',p.reference_channels?.join('\n'),'Um link público por linha. Inclua referências que representem o estilo que você gosta.')}
      ${area('reference_notes','O que você gosta nessas referências?',p.reference_notes,'Descreva a voz, o ritmo, a forma de explicar e os detalhes que deseja aproveitar ou evitar.')}
      <div>${btn('suggest-voice','Analisar referências e sugerir perfil de voz')}</div>
      <p class="help">A análise de áudio usa até 30 segundos da primeira referência. Descreva também o que gosta nas demais.</p>
      ${s.proposal?`<div class="creation-profile-proposal"><p>${esc(s.proposal.heard_audio?'Sugestão com análise de uma amostra real de áudio.':'Sugestão baseada na sua descrição e no texto público disponível; esta sugestão não se baseia em análise de voz.')}</p>${s.proposal.heard_audio&&s.proposal.evidence?.url?`<p class="help">Referência ouvida: <a href="${esc(s.proposal.evidence.url)}" target="_blank" rel="noopener noreferrer">${esc(s.proposal.evidence.url)}</a> · ${esc(s.proposal.evidence.start)}–${esc(s.proposal.evidence.end)} s</p>`:''}<p>${esc(s.proposal.direction)}</p>${s.proposal.reason?`<p class="help">${esc(s.proposal.reason)}</p>`:''}${s.proposal.limitations?.length?`<p class="help">${esc(s.proposal.limitations.join(' '))}</p>`:''}${btn('use-voice','Usar esta sugestão')}</div>`:''}
      ${area('voice_direction','Como deve soar a narração?',p.voice_direction,'Por exemplo: voz clara, tom curioso e acolhedor, ritmo ágil e pausas breves entre ideias.')}
      <label class="f">Voz para este canal (opcional)<select data-profile-field="favorite"><option value="">Automática</option>${s.savedRecipe?`<option value="saved" ${p.voice_config&&favorite<0?'selected':''}>Voz salva no perfil · ${esc(s.savedRecipe.voice)}</option>`:''}${favorites.map((v,i)=>`<option value="${i}" ${favorite===i?'selected':''}>${esc(v.name||v.voice)}</option>`).join('')}</select></label>
      <p class="help">Sem uma voz favorita ou uma voz definida no serviço, a IA escolhe uma voz do catálogo para narrar com este perfil.</p>
      <div class="row">${btn('sample','Ouvir amostra com este perfil')}${btn('services','Configurar serviço de voz')}</div>
      <div data-profile-sample>${s.sample?`<p class="help" role="status">${esc(s.sample.message)}</p>`:''}
      ${s.sample?.url?`<audio controls preload="metadata" aria-label="Amostra do perfil de voz" src="${esc(s.sample.url)}"></audio>`:''}</div>`;
    if(step===3)body=`<h3>Escolha os padrões dos próximos vídeos</h3>
      ${area('script_style','Como você gosta dos roteiros?',p.script_style,'Abertura, tipo de explicação, linguagem e chamadas para ação.')}
      ${area('editing_style','Como você gosta da edição?',p.editing_style,'Ritmo dos cortes, trechos de outros criadores, imagens, transições, trilha e efeitos.')}
      ${input('default_duration','Duração padrão (segundos)',p.default_duration,'type="number" min="5" max="3600"')}
      <div><p>Estilo de legenda</p><div class="creation-profile-captions" role="group" aria-label="Estilo de legenda do canal">${['bounce','hype','clean'].map(style=>`<button type="button" class="btn tile-o" data-profile-action="caption" data-profile-style="${style}" aria-pressed="${p.caption_style===style}">${typeof capPrev==='function'?capPrev(style):''}${esc({bounce:'Bounce',hype:'Hype',clean:'Clean'}[style])}</button>`).join('')}</div></div>
      <label><input type="checkbox" data-profile-field="review_narration" ${p.review_narration?'checked':''}> Ouvir e aprovar a narração antes da montagem</label>
      <label><input type="checkbox" data-profile-field="review_captions" ${p.review_captions?'checked':''}> Validar uma prévia das legendas antes do piloto</label>
      <p class="help">Formato dos vídeos: vertical 9:16. Estes padrões serão usados nos novos projetos; cada vídeo poderá ter seus próprios ajustes.</p>`;
    c.target.innerHTML=`<div class="creation-profile"><h2>${p.completed?'Configurações de criação':'Primeiro acesso · Prepare a criação de vídeos'}</h2>
      <p class="help">Defina o perfil deste canal antes de produzir vídeos. Suas referências orientam o estilo; cada tema terá uma pesquisa própria.</p>
      <ol class="creation-timeline creation-profile-steps" aria-label="Etapas da configuração do canal">${steps.map((name,i)=>`<li class="creation-step ${i+1===step?'is-current':i+1<step?'is-complete':'is-upcoming'}" ${i+1===step?'aria-current="step"':''}><span class="creation-step-marker" aria-hidden="true">${i+1<step?'✓':i+1}</span><span class="creation-step-copy"><span class="creation-step-name">${name}</span></span></li>`).join('')}</ol>
      <p class="help" role="status">${esc(s.message)}</p>
      <form id="creation-profile-form"><fieldset ${s.busy?'disabled':''}>${body}
      <div class="row creation-profile-actions">${step>1?btn('back','Voltar'):''}${btn('draft','Salvar rascunho')}${step<3?btn('next','Salvar e continuar',true):btn('complete',p.completed?'Salvar configurações':'Concluir configuração',true)}${p.completed?btn('new','Criar vídeo'):''}</div></fieldset></form></div>`;
  }
  async function generateSample(c){
    const s=c.state;
    s.busy=true;s.message='';s.sample={message:'Gerando uma amostra com este perfil…'};draw();
    try{
      const result=await send(`/api/creation/profile/${encodeURIComponent(c.cid)}/sample`,{profile:pick(s.draft)});
      if(!result?.url)throw Error('O serviço não devolveu o áudio. Tente novamente.');
      s.sample={url:result.url,message:`Amostra pronta${result.voice?' · '+result.voice:''}. Use o player para ouvir novamente ou iniciar a reprodução.`};
    }catch(error){
      const reason=error.message==='Method Not Allowed'?'O servidor recusou a solicitação. Atualize a página e tente novamente.':error.message;
      s.sample=null;
      if(current?.state===s&&current.target.isConnected)toast('Não foi possível gerar a amostra. '+(reason||'Tente novamente.'),'bad');
    }finally{
      s.busy=false;
      if(current?.state===s){
        draw();
        const audio=current.target.querySelector('[data-profile-sample] audio');
        if(audio?.isConnected&&!audio.closest('[hidden]'))audio.play().catch(()=>{});
      }
    }
  }
  function validateStep(p){
    const step=Number(p.step)||1;
    if(step===1&&(!p.niche?.trim()||!p.niche_confirmed||!p.audience?.trim()))throw Error('Informe o nicho, confirme-o e descreva o público do canal.');
    if(step===2&&(!p.reference_channels?.length||!p.reference_notes?.trim()||!p.voice_direction?.trim()))throw Error('Informe referências, o que gosta nelas e a direção de voz desejada.');
  }
  async function action(name,element){
    const c=current;if(!c||c.state.busy)return;
    const s=c.state,p=s.draft,cid=c.cid;
    if(name==='sample')return generateSample(c);
    if(name==='back'){p.step=Math.max(1,p.step-1);s.dirty=true;s.message='';draw();return;}
    if(name==='caption'){p.caption_style=element.dataset.profileStyle;s.dirty=true;draw();return;}
    if(name==='services'){c.onSection('services');return;}
    if(name==='new'){if(s.dirty){s.message='Salve as alterações do perfil antes de criar um vídeo.';draw();return;}c.onSection('new');return;}
    if(name==='use-niche'&&s.nicheProposal){p.niche=s.nicheProposal.niche;p.niche_confirmed=false;s.dirty=true;draw();return;}
    if(name==='use-voice'&&s.proposal){p.voice_direction=s.proposal.direction;s.sample=null;s.dirty=true;draw();return;}
    if(!['next','draft','complete','suggest-niche','suggest-voice'].includes(name))return;
    try{
      if(name==='next'||name==='complete')validateStep(p);
      if(name==='suggest-voice'&&(!p.reference_channels?.length||!p.reference_notes?.trim()))throw Error('Informe os links e descreva o que gosta nas referências antes de pedir uma sugestão.');
      const payload=pick(p);
      if(name==='next')payload.step=Math.min(3,(Number(p.step)||1)+1);
      s.busy=true;s.message=name==='suggest-voice'?'Consultando referências e preparando uma sugestão de voz…':name==='suggest-niche'?'Consultando as informações do canal…':'Salvando o perfil deste canal…';draw();
      if(name==='suggest-niche')s.nicheProposal=await send(`/api/creation/profile/${encodeURIComponent(cid)}/suggest-niche`,{});
      else if(name==='suggest-voice')s.proposal=await send(`/api/creation/profile/${encodeURIComponent(cid)}/suggest-voice`,{profile:payload});
      else{
        const memory=await send(`/api/creation/profile/${encodeURIComponent(cid)}`,{profile:payload,complete:name==='complete'},'PUT');
        s.draft=JSON.parse(JSON.stringify(memory.creation_profile));s.savedRecipe=memory.creation_profile.voice_config;s.signature=JSON.stringify(memory.creation_profile);s.dirty=false;
        if(current?.cid===cid){c.memory=memory;c.onSaved(memory,cid);}
      }
      s.message=name==='complete'?'Perfil salvo. O canal está pronto para criar vídeos.':name==='draft'?'Rascunho salvo. Você pode continuar depois.':'';
    }catch(error){s.message=error.message;}
    finally{s.busy=false;if(current?.cid===cid)draw();}
  }
  document.addEventListener('input',event=>{
    const field=event.target.dataset?.profileField,c=current;if(!field||!c||c.state.busy)return;
    const p=c.state.draft;
    if(field==='favorite')return;
    p[field]=field==='reference_channels'?event.target.value.split('\n').map(v=>v.trim()).filter(Boolean):event.target.type==='checkbox'?event.target.checked:field==='default_duration'?Number(event.target.value):event.target.value;
    if(field==='niche'){p.niche_confirmed=false;const confirmation=c.target.querySelector('[data-profile-field="niche_confirmed"]');if(confirmation)confirmation.checked=false;}
    if(['reference_channels','reference_notes'].includes(field))c.state.proposal=null;
    if(field==='voice_direction'){c.state.sample=null;c.target.querySelector('[data-profile-sample]')?.replaceChildren();}
    c.state.dirty=true;
  });
  document.addEventListener('change',event=>{
    if(event.target.dataset?.profileField!=='favorite'||!current)return;
    current.target.querySelector('[data-profile-sample]')?.replaceChildren();
    if(event.target.value==='saved'){current.state.draft.voice_config=current.state.savedRecipe;current.state.dirty=true;current.state.sample=null;return;}
    const favorite=event.target.value===''?null:current.memory.voices?.[Number(event.target.value)];
    const source=favorite?.voice_config||favorite;
    current.state.draft.voice_config=source?Object.fromEntries(['provider','model','voice','speed','direction','request_config','stability','similarity_boost','style','use_speaker_boost'].filter(k=>source[k]!==undefined).map(k=>[k,source[k]])):null;
    current.state.dirty=true;current.state.sample=null;
  });
  document.addEventListener('error',event=>{
    if(!event.target.matches?.('[data-profile-sample] audio')||!current?.target.contains(event.target))return;
    current.state.sample=null;
    draw();
    toast('Não foi possível carregar o áudio. Gere a amostra novamente.','bad');
  },true);
  document.addEventListener('click',event=>{const target=event.target.closest?.('[data-profile-action]');if(!target)return;event.preventDefault();action(target.dataset.profileAction,target);});
  document.addEventListener('submit',event=>{if(event.target.id!=='creation-profile-form')return;event.preventDefault();action(Number(current?.state.draft.step)===3?'complete':'next');});
  return {mount};
})();
