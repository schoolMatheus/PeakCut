"""The creation workflow. Models propose edits; validated code carries them out."""
import copy
import hashlib
import json
from pathlib import Path
import re
import threading
import time
import uuid

from . import ai, config, creators, ctx, jobs, media, usage
from . import creation_prompts as instructions, creation_store as store
from . import creation_previews as previews
from . import creation_editorial as editorial
from . import creation_media_progress as media_progress
from . import creation_learning as learning
from .creation_policy import clean_text_layers
from . import creation_web as web, creation_render as movie
from . import creation_context as context_views, creation_research as evidence

R = '01_pesquisa_referencias.md'
S = '02_roteiro_audiovisual.md'
N = '03_direcao_narracao.md'
I = '03_roteiro_integrado.md'
P = '04_revisao_piloto.md'
V = '04_trechos_utilizados.md'
F = '05_entrega_final.md'
INPUTS = {0: [], 1: [], 2: [R], 3: [R, S], 4: [R, S, N, I], 5: [R, S, N, I, P]}
_active = {}


class Cancelled(Exception):
    pass


def obj(properties, required=None):
    return {'type': 'OBJECT', 'properties': properties, 'required': list(properties) if required is None else required}


STR, NUM, BOOL = {'type': 'STRING'}, {'type': 'NUMBER'}, {'type': 'BOOLEAN'}


def arr(items=STR):
    return {'type': 'ARRAY', 'items': items}


SCENE = obj({'id': STR, 'description': STR, 'visual_query': STR, 'media_id': STR, 'text': STR,
             'narration_plan': STR, 'references': arr(), 'motion': STR, 'transition': STR,
             'fit': STR, 'duration': NUM, 'start': NUM, 'focus_x': NUM, 'focus_y': NUM, 'mood': STR, 'sound_direction': STR,
             'template_id': STR, 'transition_duration': NUM, 'original_volume': NUM, 'text_x': NUM, 'text_y': NUM,
             'overlays': arr(obj({'text': STR, 'template_id': STR, 'at': NUM, 'duration': NUM, 'x': NUM, 'y': NUM}))},
            ['id', 'description', 'visual_query', 'media_id', 'text', 'narration_plan', 'references', 'motion', 'transition', 'fit', 'duration'])
TRACK = obj({'media_id': STR, 'query': STR, 'kind': STR, 'at': NUM, 'volume': NUM, 'duration': NUM, 'loop': BOOL})
SCENE['properties'].update(footage_role={'type':'STRING','enum':list(editorial.ROLES)}, context_reason=STR)
SCRIPT = obj({'document': STR, 'scenes': arr(SCENE), 'tracks': arr(TRACK),
              'meme_request': obj({'scene_id':STR,'excerpt':STR,'emotion':STR,'context':STR})}, ['document','scenes','tracks'])
LINES = obj({'document': STR, 'lines': arr(obj({'id': STR, 'scene_id': STR, 'text': STR, 'direction': STR, 'pause_after': NUM}))})
SCRIPT['properties']['opening_card'] = obj({
    'alternatives': arr(obj({'speech': STR, 'visual': STR, 'reason': STR, 'references': arr()})),
    'selected': NUM, 'selection_reason': STR, 'payoff_scene_id': STR, 'cta': STR,
    'cta_scene_id': STR, 'hypothesis': STR})
SCRIPT['required'].append('opening_card')


def key(project):
    return ctx.uid(), project['creator'], project['id']


def check(project):
    event = _active.get(key(project))
    if event and event.is_set():
        raise Cancelled()


def announce(project, message):
    check(project)
    project['message'] = message
    store.save(project)


def snapshot(project, stage, operation, extra=None):
    check(project)
    if stage >= 2 and not (stage >= 4 and evidence.bound_to_script(project)):
        require_research(project)
    docs = store.read_documents(project, INPUTS[stage])
    # A partial research/review and narration directions also travel on retries.
    for name in ([N, I] if stage == 3 else [P] if stage == 4 else []):
        if name in project['documents'] and name not in docs:
            docs.update(store.read_documents(project, [name]))
    for name in (previews.NARRATION_DOC, previews.CAPTIONS_DOC, V):
        if int(name[:2]) <= stage and name in project['documents'] and name not in docs:
            docs.update(store.read_documents(project, [name]))
    archive_characters = {name: len(text) for name, text in docs.items()}
    docs, extra = context_views.prepare(project, stage, docs, extra)
    context = {'theme': project['theme'], 'duration': project['duration'], 'aspect': '9:16',
               'platform': project['platform'], 'brief': project.get('brief', ''),
               'preferences': project['memory'], 'feedback': project.get('feedback', []),
               **(extra or {}), 'editing_capabilities': movie.capabilities()}
    context['channel_learning'] = learning.context(project['creator'], stage)
    if stage == 2:
        from .creation_performance import context as performance_context
        context['publication_results'] = performance_context(project['creator'])
    prompt, meta = instructions.compose(stage, operation, context, docs,
                           max_chars=store.settings()['max_context_chars'])
    meta.update(created=time.time(), input_revisions=copy.deepcopy(project['documents']),
                context_selection={'archive_characters': archive_characters,
                                   'sent_characters': {name: len(text) for name, text in docs.items()}})
    path = store.folder(project) / 'runs' / (str(time.time_ns()) + '-' + uuid.uuid4().hex[:8] + '.json')
    store.atomic(path, meta)
    return prompt, meta, path


def require_research(project):
    if not evidence.current(project):
        raise store.Pending('A pesquisa precisa de revisão automática antes desta etapa. Retome a produção para revisar as evidências.')


def ask(project, stage, operation, schema, extra=None):
    if not ai.ready() or not ai.models():
        raise store.Pending('Configure a IA de texto nas configurações do PeakCut para executar esta etapa.')
    # Rebuild context for every attempt; never retry a stale instruction string.
    last = None
    for attempt in range(2):
        prompt, meta, path = snapshot(project, stage, operation, extra)
        began, cpu = time.perf_counter(), time.process_time()
        try:
            def fresh_prompt():
                current_prompt, sent_meta, sent_path = snapshot(project, stage, operation, extra)
                sent_meta.update(model=ai.models()[0], kind='provider_send')
                store.atomic(sent_path, sent_meta)
                return current_prompt
            value, incoming, outgoing = ai.call(ai.models()[0], prompt, schema, timeout=900, prompt_factory=fresh_prompt)
            usage.set_context(project['creator'], project['theme'])
            usage.record(incoming, outgoing, f'creation_{stage}')
            if not isinstance(value, dict):
                raise ValueError('A IA não retornou um objeto de resultado.')
            meta.update(model=ai.models()[0], tokens_in=incoming, tokens_out=outgoing, ok=True)
            return value
        except ai.AIError as error:
            last = error
            meta['ok'] = False
            if getattr(error, 'wait', None) or getattr(error, 'daily', False):
                break
        finally:
            elapsed = time.perf_counter() - began
            project['metrics'].append({'stage': stage, 'operation': operation[:100], 'seconds': round(elapsed, 3),
                                       'cpu_seconds': round(time.process_time() - cpu, 3), 'characters': len(prompt)})
            store.atomic(path, meta)
            store.save(project)
    raise last or store.Pending('A IA não respondeu. Tente retomar a etapa.')


def _json_doc(text, data):
    return text.strip() + '\n\n## Dados estruturados para continuidade\n\n```json\n' + json.dumps(data, ensure_ascii=False, indent=2) + '\n```\n'


def confirm_niche(cid, niche):
    if not str(niche).strip():
        raise ValueError('Informe o nicho correto ou confirme a sugestão.')
    return store.save_memory(cid, {'niche': niche, 'confirmed': True})


def infer_niche(project):
    creator = creators.get(project['creator'])
    url = creator.get('channel') or ''
    evidence = {'status': 'no_channel'}
    if url:
        try:
            evidence = web.channel_evidence(url)
        except Exception:
            evidence = {'status': 'unavailable', 'message': 'Não foi possível consultar o canal; isso não significa que esteja vazio.'}
    if evidence.get('status') in ('no_channel', 'unavailable', 'empty'):
        snapshot(project, 0, 'Identificar disponibilidade do canal', {'evidence': evidence})
        project['niche_proposal'] = {'niche': '', 'evidence': evidence}
    else:
        result = ask(project, 0, 'Inferir o nicho com base apenas nas evidências. Não confirmar pelo usuário.',
                     obj({'niche': STR, 'reason': STR, 'subniches': arr()}), {'channel_evidence': evidence})
        project['niche_proposal'] = {**result, 'evidence': evidence}
    project.update(status='waiting_niche', message='Confirme o nicho sugerido ou informe o nicho do canal.')
    store.save(project)


def _register_media(project, candidates):
    catalog = project.setdefault('media_catalog', [])
    known = {v['url'] for v in catalog}
    for item in candidates:
        if not item.get('url') or item['url'] in known:
            continue
        url = item['url']
        catalog.append({**item, 'id': f'MID-{len(catalog)+1:03d}', 'url': url,
                        'usage': item.get('usage') or 'unverified'})
        known.add(url)
    return catalog


def research_candidates(seeds, found):
    from itertools import zip_longest
    seed_urls = {web.canonical(v['url']) for v in seeds}
    external = [v for v in found if web.canonical(v['url']) not in seed_urls]
    output, seen = [], set()
    for pair in zip_longest(external, seeds):
        for item in pair:
            if item is None:
                continue
            identity = web.canonical(item['url'])
            if identity not in seen:
                seen.add(identity)
                output.append(item)
    return output


def google_results(project, query, *, images=False):
    """A failed query must not erase successful paid searches when resuming."""
    cache = project.setdefault('search_cache', {})
    settings = store.settings()['search']
    provider = settings.get('provider', 'serpapi')
    legacy_key = str(project.get('research_round', 0)) + ':' + ('images:' if images else 'pages:') + query
    cache_key = provider + ':' + legacy_key
    if cache_key not in cache and provider == 'serpapi' and legacy_key in cache:
        cache[cache_key] = copy.deepcopy(cache[legacy_key])
    if cache_key not in cache:
        cache[cache_key] = web.search_google(query, settings, images=images)
        store.save(project)
    return copy.deepcopy(cache[cache_key])


def youtube_results(project, query):
    from .creation_footage import youtube_results as discover
    return discover(project, query)


def record_footage(project, canonical):
    from .creation_footage import record
    record(project, canonical)


def research(project):
    evidence.research(project)


def script(project):
    announce(project, 'Montando o roteiro audiovisual vertical a partir da pesquisa documentada.')
    result = ask(project, 2, 'Escrever roteiro completo, documento detalhado e cenas executáveis. '
                 'Usar exclusivamente as afirmações da revisão automática como base factual. '
                 'Não usar afirmações omitidas; apresentar as uncertain como incertezas, nunca como fatos confirmados. '
                 'Cada cena exige referências existentes nas afirmações utilizáveis. '
                 'Seguir editing_capabilities: motion none, zoom_in, zoom_out, pan_left, pan_right, ken_burns_v1; '
                 'transition cut, fade, crossfade ou slide_left; fit cover ou contain. '
                 'template_id somente title_pop_v1 para o título curto. '
                 'transition_duration em segundos (até 2); original_volume de 0 a 1, mudo por padrão. '
                 'REGRA EDITORIAL: no mínimo 60% da duração deve usar clipes contextuais de outros criadores, diretamente relacionados à fala. '
                 'Em cada cena, indicar footage_role context, gameplay, creator ou meme e context_reason explicando a conexão. '
                 'Nos demais trechos, gameplay do jogo citado; se empresa, jogos famosos dela; se criador, gameplay ou vídeo viral dele. '
                 'Reservar uma cena de até 3 segundos e fala curta para meme de emoção coerente. Retornar meme_request com scene_id CENA-NNN, excerpt, emotion e context para solicitar o arquivo ao usuário. '
                 'overlays deve ser uma lista vazia: não criar caixas de comentário, faixas pretas, '
                 'legendas duplicadas ou textos explicativos sobre a imagem. Usar somente título curto e legenda principal. '
                 'Não solicitar comandos de shell. media_id deve existir no catálogo ou ser vazio com visual_query específico. '
                 'Preferir trechos relevantes de vídeos de outros criadores do catálogo, combinando imagens e gráficos quando úteis. '
                 'start é o início em segundos na fonte, não na timeline final; não alegar verificação de timecodes apenas sugeridos. '
                 'text é somente o título visual curto, com até 5 palavras; narration_plan contém a fala e sua intenção. '
                 'Tracks descrevem trilha/efeitos reais necessários: media_id disponível ou query para localizar, '
                 'kind music ou effect, at/duration em segundos, volume entre 0 e 1 e loop booleano.', SCRIPT)
    result = clean_text_layers(result)
    scenes = result.get('scenes')
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 300:
        raise store.Pending('O roteiro não trouxe cenas válidas. Retome a etapa.')
    refs = {item['reference'] for claim in project.get('research_review', {}).get('claims', [])
            if claim['status'] != 'omit' for item in claim['evidence']}
    for index, scene in enumerate(scenes, 1):
        scene['id'] = f'CENA-{index:03d}'
        if not scene.get('references') or not set(scene['references']).issubset(refs):
            raise store.Pending('O roteiro citou uma fonte ausente da pesquisa. Refaça a etapa de roteiro.')
        if scene.get('motion') not in movie.MOTIONS or scene.get('transition') not in movie.TRANSITIONS or scene.get('fit') not in ('cover', 'contain'):
            raise store.Pending('O roteiro solicitou uma edição não suportada. Retome para reformular o plano.')
        scene['duration'] = store.number(scene.get('duration'), .1, 600, 'Duração da cena')
        scene['start'] = store.number(scene.get('start', 0), 0, 86400, 'Início da mídia')
        scene['focus_x'] = store.number(scene.get('focus_x', .5), 0, 1, 'Foco horizontal')
        scene['focus_y'] = store.number(scene.get('focus_y', .5), 0, 1, 'Foco vertical')
    from .creation_opening import validate as validate_opening
    validate_opening(result.get('opening_card'), scenes, refs)
    editorial.plan(project, result)
    project['script'] = result
    project['script_fingerprint'] = instructions.digest(json.dumps(result, ensure_ascii=False, sort_keys=True))
    store.document(project, S, _json_doc('# Roteiro audiovisual\n\nFormato: 9:16; final: 1080×1920, 30 fps. Tempos estimados.\n\n' + result['document'],
                                      {'aspect': '9:16', 'scenes': scenes, 'tracks': result.get('tracks', []),
                                       'opening_card': result['opening_card']}))
    project['script_research_fingerprint'] = project['research_review_fingerprint']
    learning.note(project, 2, 'script', 'Evitar roteiro sem referências e abertura verificável.',
                  'Validar referências, cenas executáveis e abertura antes de preparar a narração.',
                  status='validated', token=project['script_fingerprint'], result='Roteiro passou pelas validações estruturais; eficácia editorial ainda não confirmada.')
    learning.validate(project, 2, 'validated', result='A nova versão do roteiro passou pelas validações estruturais; revisar o resultado editorial.')
    project.update(stage=3, status='running')
    store.save(project)


def _file_hash(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def review_media(project, stage, path, expected):
    try:
        settings = ai.creation_review_settings(store.settings()['review'])
    except ValueError as error:
        raise store.Pending(str(error)) from None
    duration = movie.audio_duration(path)
    video = Path(path).suffix.lower() == '.mp4'
    reports = []
    offset = 0.0
    source_hash = _file_hash(path)
    while offset < duration - .01:
        check(project)
        length = min(25, duration - offset)
        announce(project, f'Revisão automática pela IA: trecho {int(offset // 25) + 1} de {int((duration + 24.999) // 25)}. '
                 'Aguarde; nenhuma ação é necessária agora.')
        operation = ('Revisar imagem e áudio do vídeo' if video else 'Revisar a narração') + f' de {offset:.3f}s a {offset+length:.3f}s. '
        operation += 'Examinar o conteúdo real inteiro desta parte. Retornar JSON {ok:boolean,issues:[string],summary:string}. '
        operation += 'Relatar falhas concretas de fala, pronúncia, sincronização, enquadramento, legibilidade, conteúdo ou mixagem. '
        if video and offset == 0:
            operation += ('Examinar especificamente os primeiros 3 segundos reais: primeira fala e imagem contextual, '
                          'silêncio inicial, legibilidade e promessa. No summary registrar observações com timecodes absolutos '
                          'e separar hipóteses editoriais de falhas verificáveis. Não prever retenção ou viralização. '
                          'Sugestões de novo texto não autorizam regenerar narração aprovada. ')
        if any(s.get('preserve_framing') for s in project.get('integrated',{}).get('scenes',[])):
            operation += 'O usuário aprovou o enquadramento completo com contain e barras; não reprovar essa preferência estética. '
        operation += 'Não inventar inspeção humana. Avaliar os requisitos do trecho, sem exigir que o vídeo inteiro caiba nesta parte.'
        prompt, meta, audit = snapshot(project, stage, operation, {'expected': expected, 'interval': [offset, offset+length]})
        fingerprint = instructions.digest(source_hash + instructions.digest(prompt) +
            json.dumps(settings['identity'], sort_keys=True) + 'review-v2')
        receipt = store.folder(project) / 'reviews' / (fingerprint + '.json')
        report = store.read(receipt)
        if not report:
            part = store.folder(project) / 'reviews' / (fingerprint + ('.mp4' if video else '.mp3'))
            part.parent.mkdir(parents=True, exist_ok=True)
            command = ['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(offset), '-i', str(path), '-t', str(length)]
            command += ['-vf', 'scale=-2:640', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '25', '-c:a', 'aac'] if video else ['-vn', '-c:a', 'libmp3lame']
            media.run(command + [str(part)], timeout=120)
            report = ai.creation_review(settings, part, prompt)
            usage.set_context(project['creator'], project['theme'])
            usage.record(report.pop('tokens_in', 0), report.pop('tokens_out', 0), 'creation_review')
            report.update(start=offset, end=offset+length, model=settings['model'],
                          provider=settings['identity']['provider'], review_source=settings['identity']['source'], source_hash=source_hash)
            store.atomic(receipt, report)
            part.unlink(missing_ok=True)
        meta.update(report=report)
        store.atomic(audit, meta)
        reports.append(report)
        offset += length
    outcome = {'ok': bool(reports) and all(v['ok'] for v in reports), 'parts': reports,
               'covered_seconds': duration, 'source_hash': source_hash}
    issues = [str(issue) for part in reports for issue in part.get('issues', [])]
    summaries = [str(part.get('summary', '')) for part in reports]
    learning.note(project, stage, 'audiovisual_review', '; '.join(issues) if issues else 'Verificar a qualidade audiovisual da versão gerada.',
                  '; '.join(summaries), status='validated' if outcome['ok'] else 'observed', token=source_hash,
                  result='Revisão automática aprovada.' if outcome['ok'] else 'Revisão encontrou pendências.')
    return outcome


def narration(project):
    announce(project, 'Preparando a narração integral com uma só voz.')
    settings = previews.voice_settings(project)
    if not settings.get('key') or not settings.get('voice') or not settings.get('model'):
        raise store.Pending('Configure serviço, modelo, voz e chave de narração antes de gerar os áudios.')
    if not project.get('narration') or project.get('narration_script') != project['script_fingerprint']:
        result = ask(project, 3, 'Criar a narração integral e direção detalhada. Cada fala deve pertencer a uma cena existente. '
                     'As falas por cena são apenas marcações do roteiro: TODO o texto será sintetizado em UMA requisição com UMA voz. '
                     'O texto integral deve ter até 4096 caracteres. pause_after em segundos de 0 a 5. '
                     'Separar texto falado de direção; não acrescentar fatos à pesquisa. Respeitar o estilo de voz configurado.', LINES,
                     {'voice_settings': {k: v for k, v in settings.items() if k != 'key'}})
        lines = result.get('lines')
        scene_ids = {v['id'] for v in project['script']['scenes']}
        if not isinstance(lines, list) or not lines or {v.get('scene_id') for v in lines} != scene_ids:
            raise store.Pending('A narração não cobriu todas as cenas do roteiro. Retome a etapa.')
        for index, line in enumerate(lines, 1):
            line['id'] = f'FALA-{index:03d}'
            if not isinstance(line.get('text'), str) or not 1 <= len(line['text']) <= 4096:
                raise store.Pending('A IA trouxe uma fala vazia ou longa demais. Refaça a direção de narração.')
            line['pause_after'] = store.number(line.get('pause_after', 0), 0, 5, 'Pausa')
        project['narration'], project['narration_script'] = result, project['script_fingerprint']
        store.document(project, N, _json_doc(result['document'], {'lines': lines, 'voice': {k: v for k, v in settings.items() if k != 'key'}}))
    voice_fingerprint = instructions.digest(json.dumps([project['voice_config'], project.get('voice_take', 0)], ensure_ascii=False, sort_keys=True))
    if project.get('narration_voice') != voice_fingerprint:
        for line in project['narration']['lines']:
            for field in ('audio', 'duration', 'review', 'direction_supported', 'timeline_start', 'timeline_end'):
                line.pop(field, None)
        store.document(project, N, _json_doc(project['narration']['document'],
                       {'lines': project['narration']['lines'], 'voice': project['voice_config']}))
        project['narration_voice'] = voice_fingerprint
    from . import creation_narration
    creation_narration.synthesize(project, settings)
    creation_narration.integrate(project)
    if project.get('review_narration', False) and not previews.present_narration(project):
        return
    project.update(stage=4, status='running')
    store.save(project)


def choose_asset(project, specification, kind='image'):
    catalog = project.setdefault('media_catalog', [])
    required_video = kind == 'image' and editorial.active(project)
    if project.get('media_progress'):project['media_progress']['attempt_limit']=12 if required_video else 4
    requested_id = project.get('meme_asset') if required_video and (project.get('meme_request') or {}).get('placement') != 'visual_insert' and specification.get('id') == (project.get('meme_request') or {}).get('scene_id') else specification.get('media_id')
    chosen = next((v for v in catalog if v['id'] == requested_id), None)
    if chosen and chosen.get('url') in project.get('media_failures', {}):
        chosen = None
    if chosen and not (chosen.get('kind', 'image') in (('video',) if required_video else ('image', 'video')) if kind == 'image' else chosen.get('kind') == 'audio'):
        chosen = None
    if chosen and chosen.get('path') and store.artifact(project, chosen['path']).is_file():
        return chosen
    query = specification.get('visual_query') or specification.get('query') or specification.get('description') or project['theme']
    options = [v for v in catalog if (v.get('kind', 'image') in (('video',) if required_video else ('image', 'video')) if kind == 'image' else v.get('kind') == 'audio')]
    if kind == 'image' and not chosen and (required_video or not any(v.get('kind') == 'video' for v in options)):
        youtube_results(project, query)
        options = [v for v in catalog if v.get('kind', 'image') in (('video',) if required_video else ('image', 'video'))]
    if not chosen and len(options) < 3 and not required_video:
        candidates = web.search_google(query, store.settings()['search'], images=kind == 'image')
        if kind != 'image':
            candidates = [{'url': v['url'], 'source': v['url'], 'description': v.get('title', ''), 'kind': 'audio'}
                          for v in candidates if re.search(r'\.(mp3|wav|ogg|flac)(?:\?|$)', v['url'], re.I)]
        _register_media(project, candidates)
        try:
            _register_media(project, web.search_commons(query, kind='audio' if kind != 'image' else 'image'))
            if kind != 'image' and not any(v.get('kind') == 'audio' for v in catalog):
                _register_media(project, web.search_commons('instrumental music', kind='audio'))
        except Exception:
            pass
        options = [v for v in catalog if (v.get('kind', 'image') in (('video',) if required_video else ('image', 'video')) if kind == 'image' else v.get('kind') == 'audio')]
    failures = project.setdefault('media_failures', {})
    # Old failures also survive restarts; downloaded local files remain usable.
    old_failed = {v['media_id'] for v in project.get('substitutions', []) if v.get('media_id')}
    failed = [v['id'] for v in catalog if (v.get('url') in failures or v['id'] in old_failed)
              and not (v.get('path') and store.artifact(project,v['path']).is_file())]
    for attempt in range(12 if required_video else 4):
        if required_video and (attempt % 4 == 0 and (failed or attempt)):
            media_progress.update(project,'searching',attempt=attempt+1)
            announce(project, 'Buscando outras fontes de vídeo para a cena; os links que falharam serão ignorados.')
            queries = ask(project, 4, 'Propor três consultas curtas diferentes para encontrar clipes relacionados à fala. '
                          'Preservar o jogo, empresa ou criador e o contexto. Não usar links que falharam.',
                          obj({'queries':arr()}), {'scene':specification,'failed_urls':list(failures)[-30:]})
            project['footage_search_round'] = project.get('footage_search_round',0)+1
            for alternative in queries.get('queries',[])[:3]:
                youtube_results(project, str(alternative)[:300])
            options = [v for v in catalog if v.get('kind') == 'video' and v['id'] != project.get('meme_asset')]
        options = [v for v in options if v['id'] != project.get('meme_asset') or v['id'] == requested_id]

        if chosen is None or chosen['id'] in failed:
            available = [v for v in options if v['id'] not in failed and v['id'] not in specification.get('excluded_media_ids',[])]
            if not available and required_video and attempt < 8:
                continue
            if not available:
                raise store.Pending('Não foi possível obter uma mídia adequada para: ' + query[:150] + '. Envie uma mídia ao projeto ou refine a pesquisa.')
            if project.get('media_progress'):media_progress.update(project,'selecting',attempt=attempt+1)
            selected = ask(project, 4, 'Selecionar mídia adequada à cena/faixa. Respeitar contexto e condições identificadas. '
                           'Para cenas visuais, preferir um trecho de vídeo relevante de outro criador quando disponível; '
                           'não usar imagem ou gráfico quando a política editorial exigir clipe em movimento. Não inventar autoria nem inspeção do vídeo. '
                           'Não tratar uso não verificado como licença. Retornar um media_id existente nas opções.',
                           obj({'media_id': STR, 'reason': STR}), {'specification': specification, 'options': available})
            chosen = next((v for v in available if v['id'] == selected.get('media_id')), None)
            if not chosen:
                raise store.Pending('A IA não escolheu uma mídia existente no catálogo.')
        try:
            check(project)
            if chosen.get('path') and store.artifact(project, chosen['path']).is_file():
                return chosen
            snapshot(project, 4, 'Obter mídia selecionada e registrar procedência.', {'selected_media': chosen})
            ext = '.mp3' if kind != 'image' else '.mp4' if chosen.get('kind') == 'video' else '.jpg'
            output = store.artifact(project, f"assets/{chosen['id']}/asset{ext}")
            media_progress.update(project,'downloading',media_title=chosen.get('title') or chosen.get('description',''),attempt=attempt+1,downloaded_bytes=0,total_bytes=None)
            path = web.download_asset(chosen['url'], output, kind=kind,on_progress=media_progress.download_callback(project))
            movie.validate_asset(path)
            chosen['path'] = str(path.relative_to(store.folder(project))).replace('\\', '/')
            store.save(project)
            return chosen
        except Cancelled:
            raise
        except Exception as error:
            failures[chosen.get('url',chosen['id'])] = {'media_id':chosen['id'],'reason':type(error).__name__}
            if project.get('media_progress'):media_progress.update(project,'retrying',attempt=attempt+1)
            failed.append(chosen['id'])
            project.setdefault('substitutions', []).append({'media_id': chosen['id'], 'reason': 'Obtenção indisponível; alternativa necessária.'})
            store.save(project)
            chosen = None
    raise store.Pending('A busca automática tentou fontes alternativas, mas não conseguiu baixar os clipes desta cena. A narração e as cenas foram preservadas. Consulte os detalhes das fontes ou tente novamente mais tarde.' if required_video else 'As mídias candidatas não puderam ser obtidas. Envie uma alternativa e retome a montagem.')


def render_progress(project):
    last = [0.0, '']
    labels = {'prepare': 'Preparando mídias', 'visual': 'Compondo cenas no Remotion',
              'audio': 'Mixando áudio no FFmpeg', 'verify': 'Verificando o arquivo', 'complete': 'Render concluído'}
    def update(event):
        check(project)
        now, phase = time.monotonic(), event['phase']
        if phase == last[1] and now - last[0] < 1:
            return
        last[:] = [now, phase]
        project['render_progress'] = {**event, 'stage': project['stage'], 'revision': project['revision']}
        project['message'] = f"{labels.get(phase, phase)} · {round(event['progress'] * 100)}%"
        if phase == 'complete':
            project['message'] = 'Render concluído. A produção continua com a verificação e a revisão automática. Aguarde.'
        store.save(project)
    return update


def repair_render(project, issue):
    # A repair is a set of visual patches, never a replacement for narrated scenes.
    original = project['integrated']
    previous = {v['id']: v for v in original['scenes']}
    editable = ('description', 'visual_query', 'media_id', 'text', 'motion', 'transition',
                'fit', 'start', 'focus_x', 'focus_y', 'template_id', 'transition_duration',
                'original_volume', 'text_x', 'text_y')
    fields = {key: SCENE['properties'][key] for key in editable}
    fields['id'] = {'type': 'STRING', 'enum': list(previous)}
    schema = obj({'document': STR, 'scenes': arr(obj(fields, ['id'])), 'tracks': arr(TRACK),
                  'replace_media_scene_ids':arr({'type':'STRING','enum':list(previous)})}, ['document', 'scenes'])
    announce(project, 'Corrigindo os problemas da revisão, preservando as cenas e a narração aprovada.')
    for attempt in range(2):
        fixed = ask(project, 4, 'Corrigir os erros concretos de validação, renderização ou revisão em render_issue. '
                    'Retornar somente ajustes visuais para IDs existentes em current. Não criar, remover ou renomear cenas. '
                    'Cenas omitidas permanecem intactas. Preservar ordem, duração, fatos, legendas e áudio narrado. '
                    'Não gerar código nem alegar corrigir voz com imagem. Vídeos com legendas incorporadas ou imagens sem relação '
                    'exigem substituição: indicar replace_media_scene_ids e nova visual_query. Respeitar preserve_framing; '
                    'não substituir uma escolha estética explícita do usuário.', schema,
                    extra={'current': original, 'render_issue': issue, 'allowed_scene_ids': list(previous),
                           'media_catalog': project.get('media_catalog', [])})
        patches = fixed.get('scenes', [])
        ids = [v.get('id') for v in patches]
        if len(ids) == len(set(ids)) and all(ident in previous for ident in ids):
            break
    else:
        raise store.Pending('A IA devolveu ajustes com cenas inválidas. As cenas e a narração aprovada foram preservadas. '
                            'Clique em Retomar etapa para tentar novamente a montagem; não é necessário refazer o roteiro.')
    updated = copy.deepcopy(original)
    by_id = {v['id']: v for v in updated['scenes']}
    for patch in patches:
        by_id[patch['id']].update({key: value for key, value in patch.items() if key in editable})
    replacement_ids=set(fixed.get('replace_media_scene_ids',[]))
    for scene in updated['scenes']:
        old=previous[scene['id']]
        if scene.get('visual_query')!=old.get('visual_query') and scene.get('media_id')==old.get('media_id'):
            replacement_ids.add(scene['id'])
    for ident in replacement_ids:
        if ident not in by_id:raise store.Pending('A revisão indicou uma cena inválida; o projeto foi preservado.')
        scene=by_id[ident];old=previous[ident].get('media_id')
        scene['excluded_media_ids']=[v for v in set(scene.get('excluded_media_ids',[])+[old]) if v]
        scene.pop('media_id',None);scene.pop('media',None)
    for scene in updated['scenes']:
        if previous[scene['id']].get('preserve_framing'):
            for field in ('fit','focus_x','focus_y','motion'):
                if field in previous[scene['id']]:scene[field]=previous[scene['id']][field]
    if 'tracks' in fixed:
        updated['tracks'] = fixed['tracks']
    project['integrated'] = clean_text_layers(updated)
    store.document(project, I, _json_doc(fixed['document'], project['integrated']))
    learning.supersede(project, 4, kind='repair')
    learning.note(project, 4, 'repair', json.dumps(issue, ensure_ascii=False), fixed['document'],
                  cycle=project['revision'] + 1, token=project['documents'][I]['path'])
    project['history'].append({'action': 'automatic_pilot_repair', 'revision': project['revision'],
                               'code': issue.get('code'), 'at': time.time()})
    store.save(project)


def pilot(project, repair_attempt=0):
    from .creation_review_recovery import recover
    if not repair_attempt and recover(project):
        repair_attempt=1
    if project.get('review_narration', False) and not previews.present_narration(project, stage=4):
        return
    from . import creation_narration
    creation_narration.ensure_aligned(project)
    announce(project, 'Selecionando mídias e montando o piloto completo em 9:16.')
    before_selection = copy.deepcopy(project['integrated'])
    project['integrated'] = clean_text_layers(project['integrated'])
    timeline = copy.deepcopy(project['integrated'])
    for index, scene in enumerate(timeline['scenes']):
        media_progress.update(project,'selecting',current=index+1,scene_id=scene['id'],attempt=0,downloaded_bytes=0,total_bytes=None)
        chosen = choose_asset(project, scene)
        scene['media'], scene['media_id'] = chosen['path'], chosen['id']
        scene['start'] = store.number(scene.get('start', 0), 0, 86400, 'Início da mídia')
        project['integrated']['scenes'][index].update(media=chosen['path'], media_id=chosen['id'])
    media_progress.update(project,'complete')
    tracks = []
    for index, track in enumerate(timeline.get('tracks', [])):
        chosen = choose_asset(project, track, kind='audio')
        project['integrated']['tracks'][index]['media_id'] = chosen['id']
        tracks.append({'file': chosen['path'], 'media_id': chosen['id'], 'at': track.get('at', 0),
                       'kind': track.get('kind', 'music'),
                       'volume': track.get('volume', .12), 'loop': track.get('loop', False),
                       'duration': min(track.get('duration', timeline['duration']), timeline['duration'])})
    timeline['tracks'] = tracks
    if project['integrated'] != before_selection:
        store.document(project, I, _json_doc('# Roteiro integrado — mídias selecionadas\nFormato 9:16. '
                       'As mídias locais e seus identificadores são preservados nas retomadas e nas prévias.', project['integrated']))
    request=project.get('meme_request') or {}
    if request.get('placement')=='visual_insert' and project.get('meme_asset'):
        meme=next(v for v in project['media_catalog'] if v['id']==project['meme_asset'])
        timeline['meme_insert']={**request,'file':meme['path']}
    if editorial.active(project):
        from .creation_timeline import migrate
        editorial.coverage(project, migrate(timeline))
    timeline = previews.prepare_captions(project, timeline)
    if timeline is None:
        return
    try:
        timeline = movie.canonicalize(timeline, store.folder(project), check_cancel=lambda: check(project))
    except ValueError as error:
        if repair_attempt:
            raise store.Pending('A correção da timeline não resolveu o problema: ' + str(error)) from None
        repair_render(project, {'code': 'timeline_invalid', 'message': str(error)})
        return pilot(project, repair_attempt=1)
    editorial.coverage(project, timeline)
    project['revision'] += 1
    record_footage(project, timeline)
    project['approved_revision'] = None
    revision = project['revision']
    relative = f'renders/pilot-r{revision:04d}.mp4'
    output = store.artifact(project, relative)
    snapshot(project, 4, 'Executar montagem vertical de acordo com a timeline validada.', {'timeline': timeline})
    began, cpu = time.perf_counter(), time.process_time()
    try:
        rendered = movie.render(timeline, store.folder(project), output, height=960,
                               check_cancel=lambda: check(project), on_progress=render_progress(project))
    except store.Pending:
        raise
    except (ValueError, RuntimeError) as error:
        if repair_attempt:
            raise store.Pending('O render continua com problemas após uma correção: ' + str(error)) from None
        repair_render(project, {'code': 'render_failed', 'message': str(error)})
        return pilot(project, repair_attempt=1)
    announce(project, 'Verificando o arquivo do piloto antes da revisão automática. Aguarde.')
    technical = movie.inspect(output)
    report = review_media(project, 4, output, {'timeline': timeline, 'revision': revision})
    project['metrics'].append({'stage': 4, 'operation': 'render_pilot', 'seconds': round(time.perf_counter()-began, 3),
                               'cpu_seconds': round(time.process_time()-cpu, 3), 'duration': technical['duration']})
    timeline_path = f'timelines/r{revision:04d}.json'
    store.atomic(store.artifact(project, timeline_path), timeline)
    project['timeline'] = timeline
    project['render_identity'] = {k: rendered['manifest'][k] for k in
                                 ('timeline_sha256', 'assets_sha256', 'templates_sha256')}
    project['artifacts'].update(pilot=relative, timeline=timeline_path,
                               render_manifest=str(Path(relative).with_suffix('.manifest.json')).replace('\\', '/'))
    project['pilot_hash'] = _file_hash(output)
    store.document(project, P, _json_doc(f'# Revisão do piloto r{revision}\n\nFormato: 9:16; 540×960.\n\n'
                   'Inspeção técnica e análise audiovisual por modelo realizadas; revisão humana ainda pendente.',
                   {'revision': revision, 'technical': technical, 'audiovisual': report,
                    'render': rendered['manifest'],
                    'substitutions': project.get('substitutions', []), 'media_catalog': project.get('media_catalog', []),
                    'footage_usage': project.get('footage_usage', [])}))
    if not report['ok']:
        from .creation_review_recovery import findings,fix_spelling
        project['failed_pilot_review']=report
        project['pilot_review']={'revision':revision,'issues':findings(report)}
        store.save(project)
        if repair_attempt == 0:
            fix_spelling(project)
            repair_render(project, {'code': 'audiovisual_review', 'review': report})
            return pilot(project, repair_attempt=1)
        raise store.Pending('O piloto está pronto, mas a revisão encontrou pendências. Veja os problemas abaixo. Retomar etapa tentará corrigir o relatório salvo antes de remontar; não é necessário refazer roteiro ou narração.')
    learning.validate(project, 4, 'validated', result='A revisão audiovisual da nova versão não encontrou pendências.')
    project.pop('failed_pilot_review',None)
    project.pop('pilot_review',None)
    project.update(status='waiting_feedback', message='Piloto completo disponível. Assista, envie ajustes ou aprove esta versão.')
    if not project.get('footage_usage'):
        project['message'] += ' Esta versão usa imagens; nenhum trecho de vídeo foi incorporado. Consulte o registro de mídias.'
    store.save(project)


def apply_visual_changes(project, changes):
    existing = {v['id']:v for v in project['integrated']['scenes']}
    scene_schema={**SCENE,'properties':{**SCENE['properties'],'id':{'type':'STRING','enum':list(existing)}}}
    updated = ask(project, 4, 'Aplicar SOMENTE as alterações objetivas descritas em requested_changes. '
                  'Não adivinhar os demais comentários ou perguntas pendentes. Preservar IDs, falas e fatos. '
                  'Usar somente operações suportadas e não alterar texto narrado. '
                  'Se o usuário pedir troca de vídeo, retornar replace_media_scene_ids com os IDs das cenas a substituir; '
                  'reescrever visual_query para buscar o vídeo pedido, sem reutilizar a mídia atual nessas cenas. '
                  'Não afirmar que a troca foi concluída antes da busca e do render.',
                  obj({**SCRIPT['properties'],'scenes':arr(scene_schema),'replace_media_scene_ids':arr({'type':'STRING','enum':list(existing)})}, ['document','scenes','tracks','replace_media_scene_ids']),
                  {'current': project['integrated'], 'requested_changes': changes,
                   'media_catalog': project.get('media_catalog', [])})
    existing = {v['id']: v for v in project['integrated']['scenes']}
    incoming={v.get('id'):v for v in updated['scenes']}
    if not set(incoming).issubset(existing) or len(incoming)!=len(updated['scenes']):
        raise store.Pending('A IA indicou cenas inválidas no ajuste visual. As cenas e a narração foram preservadas; retome para tentar novamente, sem refazer o roteiro.')
    updated['scenes']=[{**copy.deepcopy(original),**incoming.get(ident,{})} for ident,original in existing.items()]
    replacement_ids=set(updated.get('replace_media_scene_ids',[]))
    if not replacement_ids.issubset(existing):
        raise store.Pending('A revisão indicou uma cena inexistente; o piloto anterior foi preservado.')
    for scene in updated['scenes']:
        original = existing[scene['id']]
        media_changed=scene.get('media_id')!=original.get('media_id')
        query_changed=scene.get('visual_query')!=original.get('visual_query')
        if scene['id'] in replacement_ids or (query_changed and not media_changed):
            scene.pop('media_id',None);scene.pop('media',None)
            scene['excluded_media_ids']=[v for v in set(original.get('excluded_media_ids',[])+[original.get('media_id')]) if v]
        elif media_changed:
            scene.pop('media',None)
        for field in ('audio', 'duration', 'caption', 'captions', 'timeline_start', 'footage_role', 'context_reason', 'narration_plan', 'references'):

            if field in original:
                scene[field] = original[field]
        scene['start'] = store.number(scene.get('start', original.get('start', 0)), 0, 86400, 'Início da mídia')
        scene['focus_x'] = store.number(scene.get('focus_x', original.get('focus_x', .5)), 0, 1, 'Foco horizontal')
        scene['focus_y'] = store.number(scene.get('focus_y', original.get('focus_y', .5)), 0, 1, 'Foco vertical')
    by_id={scene['id']:scene for scene in updated['scenes']}
    project['integrated']['scenes'] = [by_id[ident] for ident in existing]
    project['integrated']['tracks'] = updated.get('tracks', project['integrated']['tracks'])
    store.document(project, I, _json_doc(updated['document'], project['integrated']))


def feedback(project, text, *, remember=False, operation_id=None):
    if project['status'] not in ('waiting_feedback', 'waiting_clarification', 'pending', 'error') or not project.get('timeline'):
        raise ValueError('O piloto precisa estar disponível para receber alterações.')
    text = str(text).strip()
    if not text or len(text) > 10000:
        raise ValueError('Descreva o ajuste em até 10.000 caracteres.')
    if not operation_id or not any(v.get('operation_id') == operation_id for v in project['feedback']):
        project['feedback'].append({'text': text, 'at': time.time(), 'revision': project['revision'],
                                    'remember': bool(remember), 'operation_id': operation_id})
    project['approved_revision'] = None
    project['status']='running'
    announce(project, 'Aplicando seu pedido de revisão visual. O piloto exibido ainda é a versão anterior; aguarde a nova montagem.')
    result = ask(project, 4, 'Converter feedback em mudanças objetivas. Se faltar informação, fazer perguntas específicas '
                 'sem adivinhar preferências. changes é a explicação das mudanças claras; restart_stage é 2 para '
                 'alterar conteúdo/roteiro, 3 para voz/narração ou 4 para edição visual/áudio. Não pedir esclarecimento '
                 'sobre pedidos já claros. Trocar vídeo, imagem ou gancho visual sem mudar a fala exige restart_stage 4; '
                 'não refazer roteiro nem narração nesses pedidos. needs_clarification booleano, questions lista de perguntas.',
                 obj({'needs_clarification': BOOL, 'questions': arr(), 'changes': STR, 'restart_stage': NUM}),
                 {'feedback': project['feedback'], 'timeline': project['timeline']})
    if remember:
        memory = store.memory(project['creator'])
        preferences = memory['preferences'] + [{'key': 'feedback', 'value': text, 'status': 'declared', 'source': 'user'}]
        store.save_memory(project['creator'], {'preferences': preferences[-100:]})
    requested_stage = int(result.get('restart_stage', 4))
    if requested_stage in (2, 3, 4):
        learning.supersede(project, requested_stage, kind='feedback')
        learning.note(project, requested_stage, 'feedback', text, result.get('changes') or 'Aguardando esclarecimento do pedido.',
                      status='observed' if result.get('needs_clarification') else 'attempted',
                      cycle=project.get('script_generation', 0) + 1 if requested_stage == 2 else project.get('voice_take', 0) + 1 if requested_stage == 3 else project['revision'] + 1,
                      token=str(operation_id or len(project['feedback'])))
    if result.get('needs_clarification'):
        if result.get('changes', '').strip() and int(result.get('restart_stage', 4)) == 4:
            apply_visual_changes(project, result['changes'])
        project.update(status='waiting_clarification', questions=result.get('questions') or ['Qual trecho e qual resultado você deseja alterar?'],
                       message='Responda às perguntas para orientar a revisão.')
    else:
        stage = int(result.get('restart_stage', 4))
        if stage not in (2, 3, 4):
            raise ValueError('Etapa de revisão inválida.')
        project.pop('questions', None)
        project['changes'] = result['changes']
        if stage == 4:
            apply_visual_changes(project, result['changes'])
        elif stage == 3:
            project.pop('narration', None)
        invalidate(project, stage)
        project.update(stage=stage, status='ready', message='Alterações registradas. A revisão está pronta para execução.')
    if operation_id and project.get('pending_operation', {}).get('id') == operation_id:
        project['pending_operation'].update(phase='applied', result_status=project['status'])
    store.save(project)
    return store.public(project)


def invalidate(project, stage):
    if stage <= 2:
        project['script_generation'] = project.get('script_generation', 0) + 1
    if stage == 4:
        previews.preserve_caption_content_approval(project)
    if stage <= 3:
        project.pop('caption_content_approval',None)
    if stage <= 3:
        project['voice_take'] = project.get('voice_take', 0) + 1
        for field in ('narration_preview', 'narration_approval', 'narration_voice', 'single_narration', 'caption_overrides', 'caption_preview_target'):
            project.pop(field, None)
        project['artifacts'].pop('narration', None)
    if stage <= 4:
        for field in ('captions_preview', 'captions_approval', 'caption_timeline', 'render_progress'):
            project.pop(field, None)
    for name in list(project['documents']):
        if int(name[:2]) >= stage and not (stage == 4 and name == I):
            project['documents'].pop(name)
    project['approved_revision'] = None
    project.pop('approved_identity', None)
    for name in ('final', 'subtitles'):
        project['artifacts'].pop(name, None)


def approve(project, revision):
    if project['status'] != 'waiting_feedback' or revision != project['revision']:
        raise ValueError('Aprove a versão atual do piloto depois de assisti-la.')
    if _file_hash(store.artifact(project, project['artifacts']['pilot'])) != project['pilot_hash']:
        raise ValueError('O piloto foi alterado fora do fluxo. Refaça a montagem antes de aprovar.')
    identity = movie.identity(project['timeline'], store.folder(project))
    if identity != project.get('render_identity'):
        raise ValueError('A timeline, as mídias ou os templates foram alterados. Refaça o piloto antes de aprovar.')
    project['approved_identity'] = identity
    project.update(approved_revision=revision, stage=5, status='ready', message='Piloto aprovado. Pronto para exportação final.')
    project['history'].append({'at': time.time(), 'action': 'approve', 'revision': revision})
    learning.validate(project, 4, 'approved', cycle=revision, result='Usuário aprovou esta versão exata do piloto.')
    store.save(project)
    return store.public(project)


def finalize(project):
    if clean_text_layers(project['timeline']) != project['timeline']:
        raise store.Pending('Este piloto contém uma caixa de texto extra. Refaça a montagem e aprove a versão sem essa camada antes de exportar.')
    if project.get('approved_revision') != project.get('revision'):
        raise store.Pending('É necessário aprovar a versão atual do piloto antes da exportação final.')
    if movie.identity(project['timeline'], store.folder(project)) != project.get('approved_identity'):
        raise store.Pending('A timeline, as mídias ou os templates foram alterados após a aprovação. Refaça e aprove o piloto.')
    editorial.coverage(project, project['timeline'])
    announce(project, 'Exportando o vídeo final em 1080×1920 e verificando imagem e áudio.')
    snapshot(project, 5, 'Renderizar a timeline aprovada em 9:16, sem mudanças editoriais.', {'timeline': project['timeline']})
    relative = f"renders/final-r{project['revision']:04d}.mp4"
    path = store.artifact(project, relative)
    rendered = movie.render(project['timeline'], store.folder(project), path, height=1920,
                           check_cancel=lambda: check(project), on_progress=render_progress(project))
    announce(project, 'Verificando o arquivo final antes da revisão automática. Aguarde.')
    technical = movie.inspect(path)
    report = review_media(project, 5, path, {'timeline': project['timeline'], 'revision': project['revision']})
    if not report['ok']:
        raise store.Pending('A revisão da exportação final encontrou problemas. Consulte os relatórios e refaça a etapa.')
    project['artifacts'].update(final=relative, subtitles=str(Path(relative).with_suffix('.srt')).replace('\\', '/'),
                               final_manifest=str(Path(relative).with_suffix('.manifest.json')).replace('\\', '/'))
    store.document(project, F, _json_doc('# Entrega final\n\nVídeo vertical 9:16; 1080×1920, 30 fps.\n\n'
                   'Exportação verificada tecnicamente e por análise audiovisual de modelo. Piloto aprovado pelo usuário.\n'
                   'A narração foi sintetizada por IA. O vídeo não foi publicado automaticamente.',
                   {'revision': project['revision'], 'artifacts': project['artifacts'], 'technical': technical,
                    'audiovisual': report, 'render': rendered['manifest'], 'approved_identity': project['approved_identity'],
                    'credits': project.get('media_catalog', []), 'feedback': project['feedback'], 'metrics': project['metrics']}))
    project.update(status='done', message='Vídeo final 9:16 disponível para assistir e baixar.')
    learning.note(project, 5, 'export', 'Evitar entregar arquivo diferente do piloto aprovado ou sem revisão.',
                  'Verificar identidade do piloto, inspeção técnica e análise audiovisual da exportação.',
                  status='validated', result='Arquivo final verificado; não indica sucesso de público.', token=project['pilot_hash'])
    store.save(project)


def _redact(message):
    for section in ('voice', 'review', 'search'):
        secret = store.settings()[section].get('key')
        if secret:
            message = message.replace(secret, '[credencial ocultada]')
    return re.sub(r'https?://\S+', '[endereço do serviço]', message)[:1600]


def run(cid, pid, *, niche=False):
    project = store.get(cid, pid)
    try:
        project.update(status='running', message='Iniciando a etapa.')
        store.save(project)
        if niche:
            snapshot(project, 0, 'Analisar evidências do canal para propor o nicho.')
            infer_niche(project)
            return
        memory = store.memory(cid)
        if not memory.get('confirmed'):
            project.update(status='waiting_niche', message='Confirme o nicho do canal antes de criar o vídeo.')
            store.save(project)
            return
        if not project['memory'].get('confirmed'):
            project['memory'] = store.memory_snapshot(cid)
        while project['status'] == 'running':
            check(project)
            stage = project['stage']
            if stage >= 3 and editorial.meme_pending(project):
                project.update(status='pending', message='Envie o meme solicitado para a transição do roteiro. A narração e a montagem aguardam esse arquivo.')
                store.save(project)
                break
            visual_revision = stage >= 4 and evidence.bound_to_script(project)
            if stage >= 2 and not visual_revision and not evidence.current(project):
                evidence.research(project, advance=False)
            if stage >= 3 and project.get('script_research_fingerprint') != project.get('research_review_fingerprint'):
                # This binding also survives a stop between evidence review and script rebuilding.
                invalidate(project, 2)
                project.update(stage=2, status='running')
                store.save(project)
                continue
            snapshot(project, stage, 'Iniciar ou retomar a etapa com seus documentos obrigatórios.')
            began, cpu = time.perf_counter(), time.process_time()
            {1: research, 2: script, 3: narration, 4: pilot, 5: finalize}[stage](project)
            project['metrics'].append({'stage': stage, 'operation': 'stage_total', 'seconds': round(time.perf_counter()-began, 3),
                                       'cpu_seconds': round(time.process_time()-cpu, 3)})
            store.save(project)
    except Cancelled:
        project['cancel_reason']=store.get(cid,pid).get('cancel_reason','A execução recebeu um pedido de parada.')
        project.update(status='cancelled', message=cancel_message(project))
        store.save(project)
    except Exception as error:
        status = 'pending' if isinstance(error, (store.Pending, ValueError)) else 'error'
        learning.note(project, project['stage'], 'failure', _redact(str(error)),
                      'Problema observado; não há solução validada neste registro.', status='observed')
        project.update(status=status, message=_redact(str(error)))
        store.save(project)
    finally:
        ctx.bump()


def enqueue(cid, pid, *, niche=False):
    with store.LOCK:
        project = store.get(cid, pid)
        if key(project) in _active:
            raise ValueError('Este projeto já está na fila ou em execução.')
        if project['status'] in ('waiting_feedback', 'waiting_clarification', 'waiting_narration', 'waiting_captions', 'done') and not niche and not project.get('pending_operation'):
            raise ValueError('Responda à decisão pendente antes de continuar.')
        _check_slots()
        project['pending_operation'] = ({'id': uuid.uuid4().hex, 'kind': 'niche'} if niche else
            project.get('pending_operation') or {'id': uuid.uuid4().hex, 'kind': 'run'})
        _active[key(project)] = threading.Event()
        project.update(status='queued', message='Aguardando a fila de criação.')
        store.save(project)
        jobs.submit_user(lambda: _execute_request(cid, pid))
        return store.public(project)


def _check_slots():
    running = active_count()
    running += sum(j.get('status') in ('queued', 'running') for j in jobs.list_jobs())
    if running >= config.MAX_ACTIVE_JOBS_PER_USER:
        raise store.Pending('Você atingiu o limite de trabalhos em andamento. Aguarde ou interrompa um deles.')


def _execute_request(cid, pid):
    project = store.get(cid, pid)
    operation = project.get('pending_operation') or {'kind': 'run'}
    try:
        check(project)
        if operation['kind'] == 'caption_correction':
            if operation.get('phase') != 'applied':
                changed = previews.correct_captions(project, operation['text'], operation['sha256'], operation['style'], operation_id=operation['id'])
                project['pending_operation'].update(phase='applied', changed=changed)
                store.save(project)
            if project['pending_operation'].get('changed') is False:
                project.update(status='waiting_captions', message=project.get('caption_correction_message') or 'Confira a prévia e ajuste o pedido de correção.')
                project.pop('pending_operation', None)
                store.save(project)
                return
        if operation['kind'] == 'feedback':
            if operation['revision'] != project['revision']:
                raise store.Pending('O feedback pertence a outro piloto. Revise a versão atual antes de aplicar.')
            if operation.get('phase') == 'applied':
                project['status'] = operation['result_status']
            else:
                project['status'] = operation['previous_status']
                feedback(project, operation['text'], remember=operation['remember'], operation_id=operation['id'])
            if project['status'] != 'ready':
                project.pop('pending_operation', None)
                store.save(project)
                return
            project['pending_operation'] = {'id': uuid.uuid4().hex, 'kind': 'run'}
            store.save(project)
        run(cid, pid, niche=operation['kind'] == 'niche')
        project = store.get(cid, pid)
        if project['status'] in ('waiting_niche', 'waiting_feedback', 'waiting_clarification', 'waiting_narration', 'waiting_captions', 'done'):
            project.pop('pending_operation', None)
            store.save(project)
    except Cancelled:
        project = store.get(cid, pid)
        project.update(status='cancelled', message=cancel_message(project))
        store.save(project)
    except Exception as error:
        project = store.get(cid, pid)
        project.update(status='pending', message=_redact(str(error)))
        store.save(project)
    finally:
        with store.LOCK:
            _active.pop(key(project), None)
        ctx.bump()


def cancel_message(project):
    return (project.get('cancel_reason') or 'A execução recebeu um pedido de parada.') + ' Os arquivos e as aprovações já salvos foram preservados. Clique em Retomar etapa para continuar de onde parou.'


def cancel(project, *, reason=''):
    if not isinstance(reason,str) or len(reason)>500:
        raise ValueError('Informe o motivo da interrupção em até 500 caracteres.')
    with store.LOCK:
        project['cancel_reason']=reason.strip() or 'A execução foi interrompida por um pedido de parada.'
        event = _active.get(key(project))
        if event:
            event.set()
            project.update(status='cancelling', message='Interrompendo após a operação atual. Motivo: ' + project['cancel_reason'] + ' Aguarde a parada para retomar.')
        else:
            project.update(status='cancelled', message=cancel_message(project))
        store.save(project)
    return store.public(project)


def queue_feedback(project, text, *, remember=False):
    if project['status'] not in ('waiting_feedback', 'waiting_clarification', 'pending', 'error') or not project.get('timeline'):
        raise ValueError('O piloto precisa estar disponível para receber alterações.')
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValueError('Descreva o ajuste em até 10.000 caracteres.')
    with store.LOCK:
        if key(project) in _active:
            raise ValueError('O projeto já está em execução.')
        _check_slots()
        previous_status = project['status']
        project['pending_operation'] = {'id': uuid.uuid4().hex, 'kind': 'feedback', 'text': text,
             'remember': bool(remember), 'revision': project['revision'], 'previous_status': previous_status, 'phase': 'received'}
        _active[key(project)] = threading.Event()
        project.update(status='queued', message='Aguardando a revisão do feedback.')
        store.save(project)

        jobs.submit_user(lambda: _execute_request(project['creator'], project['id']))
    return store.public(project)


def queue_caption_correction(project, text, sha256, style):
    with store.LOCK:
        if project['status'] != 'waiting_captions':
            raise ValueError('Abra a prévia das legendas antes de pedir uma correção.')
        if key(project) in _active:
            raise ValueError('O projeto já está em execução.')
        text = previews.caption_correction_input(project, text, sha256, style)
        _check_slots()
        if project.get('pending_operation'):
            project['history'].append({'action': 'replace_pending_request', 'request': project['pending_operation']})
        project['pending_operation'] = {'id': uuid.uuid4().hex, 'kind': 'caption_correction',
            'text': text, 'sha256': sha256, 'style': style, 'phase': 'received'}
        _active[key(project)] = threading.Event()
        project.update(status='queued', message='Aguardando a correção da prévia das legendas e da composição.')
        store.save(project)
        jobs.submit_user(lambda: _execute_request(project['creator'], project['id']))
    return store.public(project)


def busy(cid=None):
    with store.LOCK:
        return any(uid == ctx.uid() and (cid is None or creator == cid) for uid, creator, _ in _active)


def active_count():
    with store.LOCK:
        return sum(uid == ctx.uid() for uid, _, _ in _active)


def recover_all():
    for user in config.USERS_DIR.iterdir():
        if not user.is_dir():
            continue
        with ctx.as_user(user.name):
            for row in store.list_projects():
                if row['status'] in ('queued', 'running', 'cancelling'):
                    project = store.get(row['creator'], row['id'])
                    project.update(status='interrupted', message='O servidor reiniciou. Retome para continuar dos arquivos salvos.')
                    store.save(project)
