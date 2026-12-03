"""Explicit channel setup, reusable voice direction, and honest reference analysis."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import time
from urllib.parse import parse_qsl, urlsplit
import uuid

from . import ai, config, creators, ctx, media, usage
from . import creation_prompts as prompts, creation_store as store, creation_web as web
from .creation_voice import clean_recipe, RECIPE_FIELDS

VERSION = 1
PROMPT = 'perfil do canal - primeiro acesso.txt'
TEXT = {'niche': 300, 'audience': 1500, 'reference_notes': 5000, 'voice_direction': 5000,
        'script_style': 5000, 'editing_style': 5000}
FIELDS = set(TEXT) | {'step', 'niche_confirmed', 'reference_channels', 'voice_config', 'caption_style',
                       'default_duration', 'review_narration', 'review_captions'}


def defaults(niche='', confirmed=False):
    return {'version': VERSION, 'completed': False, 'step': 1, **{k: '' for k in TEXT},
            'niche': niche, 'niche_confirmed': confirmed, 'reference_channels': [], 'voice_config': None,
            'caption_style': 'bounce', 'default_duration': 60, 'review_narration': True, 'review_captions': True}


def clean(value, *, complete=False):
    from .render import STYLES
    if not isinstance(value, dict) or set(value)-FIELDS-{'version', 'completed', 'updated', 'completed_at', 'first_saved_at'}:
        raise ValueError('O perfil contém campos inválidos. Não inclua chaves ou credenciais.')
    result = defaults()
    for field, limit in TEXT.items():
        text = value.get(field, '')
        if not isinstance(text, str) or len(text) > limit:
            raise ValueError(f'{field}: informe um texto de até {limit} caracteres.')
        result[field] = text.strip()
    for field in ('niche_confirmed', 'review_narration', 'review_captions'):
        v = value.get(field, result[field])
        if type(v) is not bool: raise ValueError('Confirmações e opções de revisão devem ser sim ou não.')
        result[field] = v
    step = value.get('step', 1)
    if type(step) is not int or not 1 <= step <= 3: raise ValueError('A configuração tem três etapas.')
    result['step'] = step
    refs = value.get('reference_channels', [])
    if not isinstance(refs, list) or len(refs) > 20: raise ValueError('Informe até 20 canais ou vídeos de referência.')
    for url in refs:
        if not isinstance(url, str) or len(url) > 2000: raise ValueError('Uma referência tem endereço inválido.')
        parsed = urlsplit(url.strip())
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('Use links públicos HTTP/HTTPS para as referências, sem credenciais.')
        if any(key.lower() in ('api_key', 'apikey', 'key', 'token', 'access_token', 'secret') for key, _ in parse_qsl(parsed.query)):
            raise ValueError('Não inclua chaves ou tokens nos links das referências.')
        if url.strip() not in result['reference_channels']: result['reference_channels'].append(url.strip())
    style = value.get('caption_style', 'bounce')
    if style not in STYLES: raise ValueError('Escolha um estilo de legenda do PeakCut.')
    result['caption_style'] = style
    duration = value.get('default_duration', 60)
    if isinstance(duration, bool): raise ValueError('Informe a duração padrão em segundos.')
    result['default_duration'] = store.number(duration, 5, 3600, 'Duração padrão')
    recipe = value.get('voice_config')
    if recipe is not None:
        recipe = clean_recipe(recipe)
        if not all(recipe.get(k) for k in ('provider', 'model', 'voice')):
            raise ValueError('A voz favorita precisa informar serviço, modelo e voz.')
    result['voice_config'] = recipe
    if complete and (not all(result[k] for k in TEXT) or not result['reference_channels'] or not result['niche_confirmed']):
        raise ValueError('Conclua o perfil: confirme o nicho e informe público, referências, preferências, voz, roteiro e edição.')
    result['completed'] = complete
    return result


def save(cid, value, *, complete=False):
    if type(complete) is not bool: raise ValueError('A conclusão do perfil deve ser sim ou não.')
    profile = clean(value, complete=complete)
    if complete and profile['voice_config'] is None:
        configured = store.settings()['voice']
        if all(configured.get(k) for k in ('provider', 'model', 'voice')):
            profile['voice_config'] = clean_recipe({k: v for k, v in configured.items() if k in RECIPE_FIELDS})
    with store.LOCK:
        memory = store.memory(cid)
        previous = memory['creation_profile']
        profile.update(updated=time.time(), first_saved_at=previous.get('first_saved_at') or time.time())
        if complete: profile.update(completed_at=time.time(), step=3)
        memory['creation_profile'] = profile
        if complete: memory.update(niche=profile['niche'], confirmed=True)
        memory['history'] = (memory.get('history', []) + [{'at': time.time(), 'source': 'creation_profile', 'previous_profile': previous}])[-100:]
        memory['updated'] = time.time()
        store.atomic(store.channel_dir(cid)/'memory.json', memory)
    ctx.bump()
    return memory


def require_complete(cid):
    profile = store.memory(cid)['creation_profile']
    if not profile.get('completed') or profile.get('version') != VERSION:
        raise ValueError('Conclua o primeiro acesso em Configurações de criação antes de criar um novo vídeo.')
    clean(profile, complete=True)
    return profile


def voice_recipe(profile, configured):
    source = profile.get('voice_config') or {k: v for k, v in configured.items() if k in RECIPE_FIELDS}
    recipe = clean_recipe(source)
    recipe['direction'] = '\n'.join(v for v in (recipe.get('direction', ''), profile.get('voice_direction', '')) if v)
    return clean_recipe(recipe)


def _prompt(cid, operation, context):
    store.channel_dir(cid)
    path = config.ROOT/'criacao_de_videos'/PROMPT
    try: instruction = path.read_text(encoding='utf-8-sig')
    except OSError: raise store.Pending('Não foi possível ler o prompt de primeiro acesso: ' + PROMPT) from None
    if not instruction.strip(): raise store.Pending('O prompt de primeiro acesso está vazio.')
    text, meta = prompts.compose(0, instruction+'\n\n'+operation, context, {}, max_chars=store.settings()['max_context_chars'])
    meta['prompts'].append({'name': PROMPT, 'sha256': prompts.digest(instruction), 'text': instruction})
    return text, meta


def _ask(cid, operation, context, schema):
    if not ai.ready() or not ai.models(): raise store.Pending('Conecte a IA de texto do PeakCut para receber sugestões. Você também pode preencher o perfil manualmente.')
    text, meta = _prompt(cid, operation, context)
    def fresh(): return _prompt(cid, operation, context)[0]
    result, incoming, outgoing = ai.call(ai.models()[0], text, schema, timeout=180, prompt_factory=fresh)
    if not isinstance(result, dict): raise ValueError('A IA não retornou uma sugestão válida.')
    meta.update(model=ai.models()[0], tokens_in=incoming, tokens_out=outgoing, result=result)
    store.atomic(store.channel_dir(cid)/'profile-runs'/(uuid.uuid4().hex+'.json'), meta)
    usage.set_context(cid, 'Configurações de criação'); usage.record(incoming, outgoing, 'creation_profile')
    return result


def suggest_niche(cid):
    from . import creation
    creator = creators.get(cid)
    if not creator: raise FileNotFoundError()
    _prompt(cid, 'Consultar o canal para sugerir um nicho, sem confirmar pelo usuário.', {'creator': {'id': cid, 'name': creator.get('name', '')}})
    url = creator.get('channel') or ''
    evidence = {'status': 'no_channel'}
    if url:
        try: evidence = web.channel_evidence(url)
        except Exception: evidence = {'status': 'unavailable'}
    if evidence.get('status') in ('no_channel', 'empty', 'unavailable'):
        return {'niche': '', 'reason': 'Não há conteúdo suficiente acessível para sugerir um nicho. Informe e confirme o nicho do canal.', 'evidence': evidence}
    result = _ask(cid, 'Sugerir um nicho usando apenas as evidências do canal. Nunca confirmar pelo usuário.',
                  {'evidence': evidence}, creation.obj({'niche': creation.STR, 'reason': creation.STR}))
    return {'niche': str(result.get('niche', ''))[:300], 'reason': str(result.get('reason', ''))[:2000], 'evidence': evidence}


def _reference_audio(reference, folder):
    try: url = web.youtube_video(reference)
    except ValueError:
        evidence = web.channel_evidence(reference)
        url = next((v['url'] for v in evidence.get('videos', []) if v.get('url')), '')
        if not url: raise ValueError('Não há um vídeo acessível para analisar a voz desta referência.')
    source = web.download_asset(url, Path(folder)/'source.mp4')
    sample = Path(folder)/'reference.mp3'
    media.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(source), '-t', '30', '-vn', '-ac', '1', '-ar', '24000', '-b:a', '64k', str(sample)], timeout=90)
    from .creation_render import audio_duration
    return sample, {'url': url, 'start': 0, 'end': min(30., audio_duration(sample)),
                    'sha256': hashlib.sha256(sample.read_bytes()).hexdigest()}


def suggest_voice(cid, value):
    from . import creation
    store.channel_dir(cid)
    profile = clean(value)
    if not profile['reference_channels'] or not profile['reference_notes']:
        raise ValueError('Informe as referências e descreva o que gosta nelas.')
    context = {'profile': profile, 'heard_audio': False, 'evidence': [], 'limitations': []}
    reference = profile['reference_channels'][0]
    try:
        review = ai.creation_review_settings(store.settings()['review'])
    except ValueError:
        review = {}
    if review.get('provider') == 'gemini' or (review.get('provider') == 'global' and ai.provider() == 'gemini'):
        try:
            with tempfile.TemporaryDirectory(prefix='pc-profile-') as folder:
                sample, evidence = _reference_audio(reference, folder)
                prompt, meta = _prompt(cid, 'Analise a amostra real de áudio. Retorne JSON com ok booleano, issues lista, '
                    'summary texto e voice_profile {direction: texto, reason: texto}. Proponha características gerais de ritmo, '
                    'energia, clareza e interpretação adequadas ao perfil do usuário. Se não houver fala suficiente, ok deve ser false.', context)
                result = ai.creation_review(review, sample, prompt)
                direction = (result.get('voice_profile') or {}).get('direction', '')
                if result.get('ok') and isinstance(direction, str) and direction.strip():
                    proposal = {'direction': direction.strip()[:5000], 'reason': str((result.get('voice_profile') or {}).get('reason', ''))[:2000],
                                'basis': 'audio_sample', 'heard_audio': True, 'evidence': evidence}
                    meta.update(result=proposal, model=review['model'])
                    store.atomic(store.channel_dir(cid)/'profile-runs'/(uuid.uuid4().hex+'.json'), meta)
                    usage.set_context(cid, 'Análise de referência de voz')
                    usage.record(result.get('tokens_in', 0), result.get('tokens_out', 0), 'creation_profile_audio')
                    return proposal
                context['limitations'].append('A amostra não ofereceu uma análise de fala confiável.')
        except Exception:
            context['limitations'].append('Não foi possível concluir a análise de áudio da primeira referência.')
    else: context['limitations'].append('A IA escolhida não está disponível para escuta direta nesta integração; esta sugestão usa descrição e texto.')
    try:
        evidence = web.channel_evidence(reference)
        context['evidence'] = [{'url': reference, 'title': evidence.get('title', ''), 'description': evidence.get('description', '')[:4000]}]
    except Exception: context['limitations'].append('O texto público da referência não estava acessível.')
    result = _ask(cid, 'Propor uma direção de voz a partir da descrição do usuário e do texto público disponível. '
                  'Nenhum áudio de voz foi analisado com sucesso. Não alegar ouvir referências nem inferir timbre de metadados.',
                  context, creation.obj({'direction': creation.STR, 'reason': creation.STR}))
    direction = result.get('direction')
    if not isinstance(direction, str) or not direction.strip(): raise ValueError('A sugestão não trouxe uma direção de voz válida.')
    return {'direction': direction.strip()[:5000], 'reason': str(result.get('reason', ''))[:2000],
            'basis': 'user_description_and_public_text', 'heard_audio': False,
            'evidence': context['evidence'], 'limitations': context['limitations']}


def automatic_voice(cid, recipe, key):
    from . import creation
    voices = ai.creation_voices({**recipe, 'key': key})
    available = {row['id'] for row in voices}
    if not available:
        raise store.Pending('O serviço de narração não disponibilizou vozes para este modelo.')
    # Keep the same speaker when this channel uses the previewed direction again.
    signature = json.dumps([recipe[k] for k in ('provider', 'model', 'direction')], ensure_ascii=False)
    path = store.channel_dir(cid) / 'voice-matches' / (prompts.digest(signature) + '.json')
    previous = store.read(path)
    if previous in available:
        return previous
    result = _ask(cid, 'Selecione a voz sintética do catálogo que melhor combina com a direção do canal. '
                  'Retorne em voice apenas o identificador exato de uma das opções.',
                  {'provider': recipe['provider'], 'model': recipe['model'], 'direction': recipe['direction'],
                   'voices': voices}, creation.obj({'voice': creation.STR}))
    choice = result.get('voice')
    if not isinstance(choice, str) or choice not in available:
        raise store.Pending('A IA não escolheu uma voz disponível para este modelo. Tente novamente.')
    with store.LOCK:
        previous = store.read(path)
        if previous in available:
            return previous
        store.atomic(path, choice)
    return choice


def sample(cid, value, output):
    from . import creation_previews
    profile = clean(value)
    _prompt(cid, 'Gerar uma amostra de voz em uma única requisição para revisão do perfil.', {'profile': profile})
    recipe = voice_recipe(profile, store.settings()['voice'])
    settings = creation_previews.voice_settings({'creator': cid, 'voice_config': recipe})
    result = ai.creation_speech(settings, 'Uma boa história começa com uma pergunta. Vamos descobrir a resposta com clareza, curiosidade e atenção aos detalhes.',
                                recipe['direction'], output)
    store.atomic(Path(output).with_suffix('.json'), result)
    ctx.bump()
    return result
