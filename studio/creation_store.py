"""Creation projects, preferences and private service settings belong to one user."""
import copy
import json
import math
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from . import config, creators, ctx
from .creation_prompts import Pending, digest

LOCK = threading.RLock()
ID = re.compile(r'v[a-f0-9]{20}')
DOC = re.compile(r'0[1-5]_[a-z_]+\.md')
BUSY = {'queued', 'running'}
SEARCH_PROVIDERS = {'serpapi': 'SerpAPI', 'tavily': 'Tavily', 'scrapedo': 'Scrape.do'}


def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Repeating a review's hash in the temporary name exceeds Windows' path limit.
    temp = path.with_name(uuid.uuid4().hex + '.tmp')
    with LOCK:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        for attempt in range(8):
            try:
                temp.replace(path)
                return
            except PermissionError:
                time.sleep(.03 * (attempt + 1))
        # Keep the complete new version rather than overwriting a file in place.
        raise Pending('O Windows está usando um arquivo do projeto. A nova versão foi preservada; aguarde e retome a etapa.')


def read(path, default=None):
    try:
        with LOCK:
            return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return copy.deepcopy(default)
    except (OSError, ValueError):
        raise Pending('Um arquivo do projeto não pôde ser lido. Preserve-o e tente novamente.') from None


def channel_dir(cid):
    if not creators.get(cid):
        raise FileNotFoundError('Canal não encontrado nesta conta.')
    return creators.root(cid) / 'creation'


def project_dir(cid, pid):
    if not isinstance(pid, str) or not ID.fullmatch(pid):
        raise ValueError('Identificador de projeto inválido.')
    return channel_dir(cid) / 'projects' / pid


def folder(project):
    if project.get('user') != ctx.uid():
        raise FileNotFoundError('Projeto não encontrado nesta conta.')
    return project_dir(project['creator'], project['id'])


def artifact(project, name):
    base = folder(project).resolve()
    raw = Path(str(name))
    if raw.is_absolute() or '..' in raw.parts or not str(name) or ':' in str(name):
        raise ValueError('Caminho de arquivo inválido.')
    path = (base / raw).resolve()
    if not path.is_relative_to(base) or path == base:
        raise ValueError('O arquivo precisa pertencer a este projeto.')
    return path


def save(project, *, creating=False):
    with LOCK:
        if not creating and not (folder(project) / 'project.json').is_file():
            raise FileNotFoundError('Projeto não encontrado nesta conta.')
        project['updated'] = time.time()
        atomic(folder(project) / 'project.json', project)
        from . import creation_learning
        creation_learning.sync(project)
    ctx.bump()
    return project


def get(cid, pid):
    project = read(project_dir(cid, pid) / 'project.json')
    if not isinstance(project, dict) or project.get('user') != ctx.uid() or project.get('creator') != cid or project.get('id') != pid:
        raise FileNotFoundError('Projeto não encontrado nesta conta.')
    return project


def delete_project(project, confirm):
    """Remove only this project's folder. The caller holds the worker lock."""
    if not isinstance(confirm, str) or confirm != project['id']:
        raise ValueError('Confirme a exclusão permanente deste projeto.')
    current = get(project['creator'], project['id'])
    owner = config.user_dir(ctx.uid()).resolve()
    channel = creators.root(current['creator']).resolve()
    parent = channel / 'creation' / 'projects'
    target = folder(current).resolve()
    if (channel == owner or not channel.is_relative_to(owner) or parent.resolve() != parent or
            target != parent / current['id'] or target.parent != parent):
        raise ValueError('A exclusão precisa ficar dentro da pasta deste projeto.')
    try:
        shutil.rmtree(target)
    except OSError:
        # Keep a failed deletion visible so the user can close open files and retry.
        if target.exists():
            atomic(target / 'project.json', current)
        ctx.bump()
        raise
    # Voice recipes survive deletion; detach only their old audio sample links.
    for creator in creators.all_creators():
        try:
            path = channel_dir(creator['id']) / 'memory.json'
            saved = read(path)
            changed = False
            if not saved:
                continue
            for voice in saved.get('voices', []):
                sample = voice.get('sample') or {}
                if sample.get('creator') == current['creator'] and sample.get('project') == current['id']:
                    voice.pop('sample', None)
                    changed = True
            if changed:
                atomic(path, saved)
        except (OSError, Pending):
            # A failed metadata write cannot undo deletion. Existing favorites are repaired when saved.
            continue
    ctx.bump()


def create(cid, body):
    from .creation_voice import clean_recipe
    from .render import STYLES
    theme = str(body.get('theme') or '').strip()
    if not theme or len(theme) > 2000:
        raise ValueError('Informe um tema com até 2.000 caracteres.')
    preferences = memory_snapshot(cid)
    profile = preferences.get('creation_profile') or {}
    defaults = profile if profile.get('completed') else {}
    duration = number(body.get('duration', defaults.get('default_duration', 60)), 5, 3600, 'Duração')
    refs = body.get('references') or []
    if isinstance(refs, str):
        refs = [v.strip() for v in refs.splitlines() if v.strip()]
    if not isinstance(refs, list) or len(refs) > 80 or any(not isinstance(v, str) or len(v) > 2000 for v in refs):
        raise ValueError('Informe até 80 referências, uma por linha.')
    style = body.get('caption_style', defaults.get('caption_style', creators.get(cid).get('style', 'bounce')))
    if style not in STYLES:
        raise ValueError('Escolha um estilo de legenda disponível no PeakCut.')
    for flag in ('review_narration', 'review_captions'):
        if flag in body and type(body[flag]) is not bool:
            raise ValueError('A opção de revisão deve ser sim ou não.')
    voice = clean_recipe(body['voice_config']) if body.get('voice_config') is not None else None
    from .creation_timeline import CaptionAppearance
    appearance = CaptionAppearance.model_validate(body['caption_appearance']).model_dump() if body.get('caption_appearance') is not None else None
    if voice is None and defaults:
        from .creation_profile import voice_recipe
        voice = voice_recipe(defaults, settings()['voice'])
    project = {'id': 'v' + uuid.uuid4().hex[:20], 'creator': cid, 'user': ctx.uid(),
               'theme': theme, 'duration': duration, 'references': refs, 'aspect': '9:16',
               'platform': str(body.get('platform') or 'YouTube Shorts')[:100],
               'brief': str(body.get('brief') or '')[:10000], 'memory': preferences,
               'created': time.time(), 'stage': 1, 'status': 'ready' if preferences.get('confirmed') else 'waiting_niche',
               'message': '', 'documents': {}, 'history': [], 'feedback': [], 'artifacts': {},
               'metrics': [], 'revision': 0, 'approved_revision': None, 'allow_fewer': False,
               'voice_config': voice, 'editorial_policy': 'context_video_v1',
               'caption_appearance': appearance,
               'caption_style': style, 'review_narration': body.get('review_narration', defaults.get('review_narration', True)),
               'review_captions': body.get('review_captions', defaults.get('review_captions', True))}
    folder(project).mkdir(parents=True, exist_ok=False)
    return save(project, creating=True)


def list_projects(cid=None):
    out = []
    for creator in ([creators.get(cid)] if cid else creators.all_creators()):
        if not creator:
            continue
        for path in channel_dir(creator['id']).glob('projects/*/project.json'):
            try:
                project = get(creator['id'], path.parent.name)
                out.append(public(project))
            except (ValueError, FileNotFoundError):
                continue
    return sorted(out, key=lambda p: p['created'], reverse=True)


def progress(project):
    """Equal stage weights, advanced only by recorded work, never a timer."""
    stage = max(1, min(5, int(project.get('stage', 1))))
    status = project.get('status', 'ready')
    percent = (stage - 1) * 20
    if status == 'done':
        percent = 100
    elif status == 'waiting_niche':
        percent = 0
    elif stage == 1:
        percent = min(20, max(0, project.get('source_count', 0))) * .7
    elif stage == 3:
        if '03_direcao_narracao.md' in project.get('documents', {}):
            percent += 4
        lines = project.get('narration', {}).get('lines', [])
        master = project.get('single_narration')
        if master:
            if master.get('state') == 'complete' and master.get('review', {}).get('ok') is True:
                percent += 14 if project.get('review_narration') else 16
        elif lines:
            completed = sum(bool(v.get('audio')) and v.get('review', {}).get('ok') is True for v in lines)
            percent += (14 if project.get('review_narration') else 16) * completed / len(lines)
        if status == 'waiting_narration':
            percent = 58
    elif stage in (4, 5):
        caption_preview = stage == 4 and bool(project.get('captions_preview'))
        if caption_preview:
            percent = 64
        event = project.get('render_progress') or {}
        if event.get('stage') == stage and event.get('revision') == project.get('revision'):
            value = float(event.get('progress', 0))
            if math.isfinite(value):
                percent += (14 if caption_preview else 18) * max(0, min(1, value))
        elif stage == 4 and status == 'pending' and project.get('artifacts', {}).get('pilot') and '04_revisao_piloto.md' in project.get('documents', {}):
            percent = 78
        if stage == 4 and status in ('waiting_feedback', 'waiting_clarification'):
            percent = 80
    return {'percent': round(percent), 'stage': stage,
            'label': ['Pesquisa', 'Roteiro', 'Narração', 'Montagem e revisão', 'Exportação'][stage - 1]}


def public(project):
    keys = ('id', 'creator', 'theme', 'duration', 'aspect', 'platform', 'created', 'updated', 'stage',
            'status', 'message', 'documents', 'revision', 'approved_revision', 'artifacts', 'questions',
            'source_count', 'feedback', 'metrics', 'history', 'niche_proposal', 'voice_config', 'caption_style',
            'review_narration', 'review_captions', 'narration_preview', 'narration_approval', 'captions_preview', 'captions_approval',
            'caption_appearance', 'caption_correction_message', 'pilot_review', 'media_progress', 'editorial_policy', 'meme_request', 'meme_asset', 'footage_coverage')
    result = {**{key: copy.deepcopy(project[key]) for key in keys if key in project}, 'progress': progress(project)}
    research = project.get('research_progress') or {}
    batches = research.get('batches', [])
    result['research_activity'] = {
        'queries_done': sum(len(batch.get('searched', [])) for batch in batches),
        'queries_total': sum(len(batch.get('queries', [])) for batch in batches),
        'sources_checked': len(research.get('attempted', [])),
        'sources_kept': len(project.get('sources', [])),
        'round': 1 + research.get('extra_rounds', 0),
    }
    result['opening_card'] = copy.deepcopy(project.get('script', {}).get('opening_card'))
    reports = project.get('single_narration', {}).get('review', {}).get('parts', [])
    if reports:
        result['narration_review'] = {'methods': sorted({p.get('method', 'legacy') for p in reports}),
            'providers': sorted({p.get('provider', '') for p in reports}),
            'limitations': list(dict.fromkeys(v for p in reports for v in p.get('limitations', [])))}
    return result


def document(project, name, text):
    if not DOC.fullmatch(name) or not isinstance(text, str) or not text.strip():
        raise ValueError('O documento gerado está vazio ou tem nome inválido.')
    with LOCK:
        if not (folder(project) / 'project.json').is_file():
            raise FileNotFoundError('Projeto não encontrado nesta conta.')
        directory = artifact(project, f'documents/{name[:-3]}/placeholder.md').parent
        existing = [int(p.stem[1:]) for p in directory.glob('r*.md') if re.fullmatch(r'r\d+', p.stem)]
        revision = max(existing + [project.setdefault('document_versions', {}).get(name, 0)]) + 1
        relative = f'documents/{name[:-3]}/r{revision:04d}.md'
        path = artifact(project, relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as output:
            output.write(text)
        item = {'path': relative, 'revision': revision, 'sha256': digest(text), 'created': time.time()}
        previous = project['documents'].get(name)
        project['documents'][name] = item
        project['document_versions'][name] = revision
        from . import creation_learning
        creation_learning.document_change(project, name, previous, item, text)
        save(project)
        return item


def read_documents(project, names):
    out = {}
    for name in names:
        item = project.get('documents', {}).get(name)
        if not item:
            raise Pending(f'Documento obrigatório ainda não disponível: {name}.')
        try:
            text = artifact(project, item['path']).read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            raise Pending(f'Não foi possível ler o documento obrigatório: {name}.') from None
        if digest(text) != item['sha256']:
            raise Pending(f'O documento {name} mudou fora do fluxo. Refaça a etapa para registrar uma revisão válida.')
        out[name] = text
    return out


def memory(cid):
    from .creation_profile import defaults
    value = read(channel_dir(cid) / 'memory.json', {'niche': '', 'confirmed': False, 'preferences': [], 'voices': [], 'history': []})
    value.setdefault('creation_profile', defaults(value.get('niche', ''), bool(value.get('confirmed'))))
    from . import creation_learning
    value['learnings'] = creation_learning.read(cid)
    return value


def memory_snapshot(cid):
    value = memory(cid)
    return {k: copy.deepcopy(value.get(k)) for k in ('niche', 'confirmed', 'preferences', 'voices', 'creation_profile')}


def save_memory(cid, body):
    from .creation_voice import clean_recipe, RECIPE_FIELDS
    with LOCK:
        old = memory(cid)
        value = copy.deepcopy(old)
        if 'niche' in body:
            value['niche'] = str(body['niche']).strip()[:300]
            value['confirmed'] = bool(body.get('confirmed', False)) and bool(value['niche'])
            if value['creation_profile'].get('completed'):
                value['creation_profile'].update(niche=value['niche'], niche_confirmed=value['confirmed'])
                if not value['confirmed']: value['creation_profile']['completed'] = False
        for key in ('preferences', 'voices'):
            if key in body:
                items = body[key]
                if not isinstance(items, list) or len(items) > 100:
                    raise ValueError('A memória aceita até 100 itens por categoria.')
                clean = []
                allowed = ('key', 'value', 'status', 'source') if key == 'preferences' else ('provider', 'voice', 'model', 'name', 'direction', 'speed')
                for item in items:
                    if not isinstance(item, dict):
                        raise ValueError('Item de memória inválido.')
                    if key == 'voices':
                        recipe = copy.deepcopy(item.get('voice_config') or {k: v for k, v in item.items() if k in RECIPE_FIELDS})
                        for numeric in ('speed', 'stability', 'similarity_boost', 'style'):
                            if isinstance(recipe, dict) and numeric in recipe and isinstance(recipe[numeric], str):
                                recipe[numeric] = number(recipe[numeric], .25 if numeric == 'speed' else 0, 4 if numeric == 'speed' else 1, numeric)
                        recipe = clean_recipe(recipe)
                        entry = {**recipe, 'voice_config': recipe, 'name': str(item.get('name', recipe['voice']))[:160],
                                 'id': str(item.get('id') or uuid.uuid4().hex)[:80]}
                        examples = item.get('direction_examples', [])
                        if not isinstance(examples, list) or len(examples) > 300:
                            raise ValueError('Diretrizes de voz inválidas.')
                        entry['direction_examples'] = []
                        for example in examples:
                            if not isinstance(example, dict) or not isinstance(example.get('direction'), str) or len(example['direction']) > 20000:
                                raise ValueError('Diretriz da voz inválida.')
                            entry['direction_examples'].append({'scene_id': str(example.get('scene_id', ''))[:80],
                                'direction': example['direction'], 'pause_after': number(example.get('pause_after', 0), 0, 5, 'Pausa')})
                        if item.get('sample'):
                            sample = item['sample']
                            if not isinstance(sample, dict):
                                raise ValueError('Amostra da voz inválida.')
                            known = any(v.get('id') == item.get('id') and v.get('sample') == sample for v in old.get('voices', []))
                            try:
                                source_project = get(str(sample.get('creator', '')), str(sample.get('project', '')))
                            except FileNotFoundError:
                                if not known:
                                    raise
                            else:
                                path = artifact(source_project, sample.get('audio', ''))
                                if path.suffix not in ('.wav', '.mp3') or (not path.is_file() and not known):
                                    raise ValueError('A amostra da voz não está disponível.')
                                if path.is_file():
                                    entry['sample'] = {k: sample[k] for k in ('creator', 'project', 'audio', 'sha256')}
                        if len(json.dumps(entry, ensure_ascii=False)) > 1000000:
                            raise ValueError('A receita da voz excede o tamanho permitido.')
                    else:
                        entry = {k: str(item[k])[:4000] for k in allowed if k in item}
                    if key == 'preferences' and entry.get('status', 'declared') not in ('declared', 'confirmed', 'inferred'):
                        raise ValueError('Situação da preferência inválida.')
                    entry.update(at=time.time(), source=entry.get('source', 'user'))
                    if key == 'preferences':
                        ident = tuple(' '.join(entry.get(k, '').casefold().split()) for k in ('key', 'value'))
                        clean = [v for v in clean if tuple(' '.join(v.get(k, '').casefold().split()) for k in ('key', 'value')) != ident]
                    clean.append(entry)
                value[key] = clean
        value['updated'] = time.time()
        value['history'] = (old.get('history', []) + [{'at': time.time(), 'source': 'user',
            'previous': {k: old.get(k) for k in ('niche', 'confirmed', 'preferences', 'voices')}}])[-100:]
        atomic(channel_dir(cid) / 'memory.json', {k: v for k, v in value.items() if k != 'learnings'})
    ctx.bump()
    return value


def number(value, low, high, label):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}: informe um número.') from None
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{label}: use um valor entre {low:g} e {high:g}.')
    return value


def _stored_settings():
    defaults = {'search': {'provider': 'serpapi', 'key': ''},
                'voice': {'provider': 'elevenlabs', 'key': '', 'model': 'eleven_multilingual_v2', 'voice': '', 'speed': 1.0},
                'review': {'provider': 'global', 'key': '', 'model': '', 'base_url': ''}, 'max_context_chars': 240000}
    saved = read(config.user_dir(ctx.uid()) / 'creation-settings.json', {})
    for section in ('search', 'voice', 'review'):
        defaults[section].update(saved.get(section) or {})
    defaults['max_context_chars'] = saved.get('max_context_chars', defaults['max_context_chars'])
    search = defaults['search']
    provider = search.get('provider', 'serpapi')
    if provider not in SEARCH_PROVIDERS:
        raise ValueError('Escolha SerpAPI, Tavily ou Scrape.do para a pesquisa.')
    keys = {k: v for k, v in (search.get('keys') or {}).items() if k in SEARCH_PROVIDERS and isinstance(v, str) and v}
    if search.get('key'):
        keys.setdefault(provider, search['key'])
    defaults['search'] = {'provider': provider, 'keys': keys}
    return defaults


def narration_key(provider, configured):
    variable = {'openai': 'PEAKCUT_CREATION_OPENAI_KEY', 'elevenlabs': 'PEAKCUT_ELEVENLABS_KEY',
                'gemini': 'PEAKCUT_CREATION_GEMINI_KEY'}.get(provider)
    if not variable:
        raise ValueError('Serviço de narração desconhecido.')
    if provider == configured.get('provider') and configured.get('key'):
        return configured['key']
    return '' if config.ACCOUNTS else config._secret(variable, variable + '_FILE')


def settings(*, public=False):
    defaults = _stored_settings()
    selected = defaults['search']['provider']
    search_keys = dict(defaults['search']['keys'])
    if not config.ACCOUNTS:
        for provider, variable in [('serpapi', 'PEAKCUT_SERPAPI_KEY'), ('tavily', 'PEAKCUT_TAVILY_KEY'), ('scrapedo', 'PEAKCUT_SCRAPEDO_KEY')]:
            search_keys[provider] = search_keys.get(provider) or config._secret(variable, variable + '_FILE')
        search_keys['serpapi'] = search_keys.get('serpapi') or config._secret('PEAKCUT_SEARCH_KEY', 'PEAKCUT_SEARCH_KEY_FILE')
    defaults['search'] = {'provider': selected, 'key': search_keys.get(selected, ''),
                          'providers': {name: {'has_key': bool(search_keys.get(name))} for name in SEARCH_PROVIDERS}}
    if not config.ACCOUNTS:
        for section, variable in [('review', 'PEAKCUT_REVIEW_KEY')]:
            if defaults[section].get('provider') == 'gemini':
                defaults[section]['key'] = defaults[section].get('key') or config._secret(variable, variable + '_FILE')
        defaults['voice']['key'] = narration_key(defaults['voice']['provider'], defaults['voice'])
    if public:
        for section in ('search', 'voice', 'review'):
            defaults[section]['has_key'] = bool(defaults[section].pop('key', ''))
        from . import ai
        choice = ai.current()
        defaults['review']['global_ai'] = {'label': ai.PROVIDERS.get(choice['provider'], ('IA global',))[0],
            'model': choice['models'][0] if choice['models'] else '', 'ready': ai.ready()}
    return defaults


def save_settings(body):
    from .creation_voice import clean_recipe, RECIPE_FIELDS
    with LOCK:
        value = _stored_settings()
        review_change = body.get('review', {})
        if isinstance(review_change, dict):
            previous = value['review']
            selected = review_change.get('provider', previous['provider'])
            if selected not in ('global', 'gemini', 'openai', 'custom'):
                raise ValueError('Escolha a IA global, Gemini, OpenAI ou uma API compatível para a revisão.')
            if selected != previous['provider'] or (selected == 'custom' and
                    str(review_change.get('base_url', previous['base_url'])).strip().rstrip('/') != previous['base_url']):
                previous['key'] = ''
            if selected != previous['provider']:
                previous.update(model='', base_url='')
        voice_change = body.get('voice', {})
        if body.get('replace_voice') is True and isinstance(voice_change, dict):
            previous = value['voice']
            selected = voice_change.get('provider', previous['provider'])
            value['voice'] = {'provider': selected, 'key': previous.get('key', '') if selected == previous['provider'] else ''}
        if isinstance(voice_change, dict) and voice_change.get('provider', value['voice']['provider']) != value['voice']['provider']:
            # A key for one company must never be sent to a different provider.
            value['voice']['key'] = ''
            for field in ('request_config', 'stability', 'similarity_boost', 'style', 'use_speaker_boost'):
                value['voice'].pop(field, None)
        if 'search' in body:
            if not isinstance(body['search'], dict):
                raise ValueError('Configuração de pesquisa inválida.')
            search = body['search']
            provider = search.get('provider', value['search']['provider'])
            if provider not in SEARCH_PROVIDERS:
                raise ValueError('Escolha SerpAPI, Tavily ou Scrape.do para a pesquisa.')
            value['search']['provider'] = provider
            if 'key' in search:
                if not isinstance(search['key'], str) or len(search['key']) > 4000:
                    raise ValueError('Chave de pesquisa inválida ou longa demais.')
                if search['key'].strip():
                    value['search']['keys'][provider] = search['key'].strip()
        allowed = {'voice': ('provider', 'key', 'model', 'voice', 'speed', 'direction', 'stability', 'similarity_boost', 'style'),
                   'review': ('provider', 'key', 'model', 'base_url')}
        for section, fields in allowed.items():
            if section not in body:
                continue
            if not isinstance(body[section], dict):
                raise ValueError('Configuração de serviço inválida.')
            for field in fields:
                if field in body[section]:
                    v = body[section][field]
                    if field in ('speed', 'stability', 'similarity_boost', 'style'):
                        v = number(v, 0.25 if field == 'speed' else 0, 4 if field == 'speed' else 1, field)
                    else:
                        v = str(v).strip()
                        if len(v) > (4000 if field in ('key', 'direction') else 300 if field == 'base_url' else 160):
                            raise ValueError('Configuração longa demais.')
                        if field in ('model', 'voice') and v and not re.fullmatch(r'[\w.\-:/]+', v):
                            raise ValueError('Identificador de modelo ou voz inválido.')
                    if field == 'key' and not v:
                        # An empty field keeps the saved key for this service.
                        continue
                    value[section][field] = v
        review = value['review']
        review['base_url'] = review['base_url'].rstrip('/')
        if review['base_url'] and not re.fullmatch(r'https?://[^\s]+', review['base_url']):
            raise ValueError('O endereço da API de revisão deve começar com http:// ou https://.')
        address = urlsplit(review['base_url'])
        if review['base_url'] and (not address.hostname or address.username or address.password or address.query or address.fragment):
            raise ValueError('Use o endereço da API de revisão sem credenciais, parâmetros ou fragmentos. Informe a chave no campo próprio.')
        if 'voice' in body:
            source = {k: v for k, v in value['voice'].items() if k in RECIPE_FIELDS}
            for field in ('request_config', 'use_speaker_boost'):
                if field in body['voice']:
                    source[field] = body['voice'][field]
            key = value['voice'].get('key', '')
            value['voice'] = {**clean_recipe(source), 'key': key}
        if value['voice']['provider'] not in ('openai', 'elevenlabs', 'gemini'):
            raise ValueError('Escolha OpenAI, ElevenLabs ou Gemini para a voz.')
        if 'max_context_chars' in body:
            value['max_context_chars'] = int(number(body['max_context_chars'], 20000, 2000000, 'Contexto'))
        atomic(config.user_dir(ctx.uid()) / 'creation-settings.json', value)
    ctx.bump()
    return settings(public=True)
