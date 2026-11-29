"""Real audio and caption previews, with approvals bound to their exact inputs."""
import copy
import json
from pathlib import Path
import time
import uuid

from . import config, creation_store as store, creation_prompts as prompts, media

NARRATION_DOC = '03_previa_narracao.md'
CAPTIONS_DOC = '04_previa_legendas.md'


def _engine():
    from . import creation
    return creation


def voice_settings(project):
    from .creation_voice import clean_recipe
    configured = store.settings()['voice']
    recipe = clean_recipe(project.get('voice_config') or {k: v for k, v in configured.items() if k not in ('key', 'has_key')})
    key = configured.get('key', '') if configured.get('provider') == recipe['provider'] else ''
    if not key and not config.ACCOUNTS:
        variable = {'gemini': 'PEAKCUT_CREATION_GEMINI_KEY', 'openai': 'PEAKCUT_CREATION_OPENAI_KEY',
                    'elevenlabs': 'PEAKCUT_ELEVENLABS_KEY'}[recipe['provider']]
        key = config._secret(variable, variable + '_FILE')
    if not key or not recipe.get('voice') or not recipe.get('model'):
        raise store.Pending('Configure a chave, o modelo e a voz do serviço de narração selecionado para este projeto.')
    project['voice_config'] = recipe
    return {**recipe, 'key': key}


def _narration_identity(project):
    from .creation_narration import ordered_lines, plan_hash
    engine = _engine()
    master = project.get('single_narration') or {}
    if master.get('policy') != 'single_request_v1' or master.get('state') != 'complete':
        raise ValueError('Gere uma nova narração integral em uma única requisição antes de aprovar. A versão antiga por trechos não será reutilizada.')
    text = '\n\n'.join(line['text'].strip() for line in ordered_lines(project))
    if (master.get('text_sha256') != prompts.digest(text) or master.get('plan_sha256') != plan_hash(project) or
            master.get('voice_config') != project.get('voice_config') or
            master.get('sha256') != engine._file_hash(store.artifact(project, master['audio']))):
        raise ValueError('A narração ou a receita de voz mudou. Gere e aprove uma nova prévia integral.')
    return prompts.digest(json.dumps({
        'voice_config': project.get('voice_config'), 'policy': master['policy'],
        'audio': [master['audio'], master['duration'], master['sha256']],
        'directions': [{k: v.get(k) for k in ('id', 'text', 'direction', 'pause_after')} for v in project['narration']['lines']],
        'narration_document': project['documents'].get(engine.N, {}).get('sha256')
    }, ensure_ascii=False, sort_keys=True))


def present_narration(project):
    engine = _engine()
    engine.snapshot(project, 3, 'Preparar prévia real da narração integral, com pausas e receita de voz, para revisão humana antes de montar o vídeo.')
    identity = _narration_identity(project)
    preview = project.get('narration_preview') or {}
    if preview.get('identity') != identity or not store.artifact(project, preview.get('audio', 'audio/missing.mp3')).is_file():
        master = project['single_narration']
        relative = master['audio']
        examples = [{'scene_id': line['scene_id'], 'direction': line['direction'],
                     'pause_after': line['pause_after']} for line in project['narration']['lines']]
        preview = {'audio': relative, 'sha256': master['sha256'], 'identity': identity,
                   'voice_config': copy.deepcopy(master['voice_config']), 'direction_examples': examples,
                   'applied_direction': master.get('applied_direction', ''),
                   'policy': master['policy'], 'request_count': 1,
                   'duration': master['duration'], 'synthetic': True}
        project['narration_preview'] = preview
        project['artifacts']['narration'] = relative
        store.document(project, NARRATION_DOC, engine._json_doc(
            '# Prévia da narração\nÁudio integral de UMA requisição com UMA voz, sem concatenar falas. Receita abaixo. Revisão humana pendente. '
            'A receita não contém chaves. Modelos generativos podem variar o resultado ao repetir a receita.', preview))
    approved = project.get('narration_approval') or {}
    if project.get('review_narration', False) and not (approved.get('identity') == identity and
            approved.get('sha256') == preview['sha256'] == engine._file_hash(store.artifact(project, preview['audio']))):
        project.update(stage=3, status='waiting_narration', message='Ouça a narração completa e aprove a voz ou peça uma nova versão antes da montagem.')
        store.save(project)
        return False
    return True


def approve_narration(project, sha256, *, save_favorite=False, name=''):
    engine = _engine()
    if project['status'] != 'waiting_narration':
        raise ValueError('A narração precisa estar disponível para revisão.')
    engine.snapshot(project, 3, 'Registrar aprovação humana da prévia exata da narração; salvar a receita somente quando solicitado.')
    preview = project.get('narration_preview') or {}
    if not sha256 or sha256 != preview.get('sha256') or preview.get('identity') != _narration_identity(project) or sha256 != engine._file_hash(store.artifact(project, preview['audio'])):
        raise ValueError('A narração ou suas configurações mudaram. Ouça e aprove a prévia atual.')
    project['narration_approval'] = {'sha256': sha256, 'identity': preview['identity'], 'at': time.time()}
    if save_favorite:
        favorite = {**copy.deepcopy(preview['voice_config']), 'voice_config': copy.deepcopy(preview['voice_config']),
                    'id': uuid.uuid4().hex, 'name': str(name).strip()[:160] or 'Voz aprovada · ' + project['theme'][:100],
                    'direction_examples': copy.deepcopy(preview['direction_examples']),
                    'sample': {'creator': project['creator'], 'project': project['id'], 'audio': preview['audio'], 'sha256': sha256}}
        memory = store.memory(project['creator'])
        store.save_memory(project['creator'], {'voices': (memory['voices'] + [favorite])[-100:]})
    project['history'].append({'action': 'approve_narration', 'sha256': sha256, 'at': time.time()})
    current = store.read_documents(project, [NARRATION_DOC])[NARRATION_DOC]
    store.document(project, NARRATION_DOC, current + '\n\n## Decisão do usuário\nPrévia aprovada explicitamente: ' + sha256 + '.\n')
    project.update(stage=4, status='ready', message='Narração aprovada. Pronto para preparar a montagem e as legendas.')
    store.save(project)


def select_voice(project, value):
    from .creation_voice import clean_recipe
    engine = _engine()
    engine.require_research(project)
    store.read_documents(project, [engine.S])
    project['voice_config'] = clean_recipe(value)
    project['review_narration'] = True
    engine.invalidate(project, 3)
    project.pop('narration_voice', None)
    project.update(stage=3, status='ready', message='Receita de voz atualizada. A nova narração será apresentada para revisão.')
    store.save(project)


def _caption_identity(project, timeline):
    engine = _engine()
    canonical = engine.movie.canonicalize(timeline, store.folder(project))
    return prompts.digest(json.dumps({'render': engine.movie.identity(canonical, store.folder(project)),
        'integrated_document': project['documents'].get(engine.I, {}).get('sha256'),
        'narration_approval': project.get('narration_approval')}, sort_keys=True))


def prepare_captions(project, timeline):
    from . import creation_captions
    engine = _engine()
    style = project.get('caption_style', 'segment_v1')
    if style == 'segment_v1':
        return timeline
    engine.snapshot(project, 4, 'Alinhar legendas à fala real e aplicar o estilo de legenda escolhido pelo usuário.', {'caption_style': style})
    engine.announce(project, 'Alinhando as legendas à narração para a prévia.')
    prepared = creation_captions.prepare(timeline, store.folder(project), style, check_cancel=lambda: engine.check(project))
    if not project.get('review_captions', False):
        return prepared
    identity = _caption_identity(project, prepared)
    preview = project.get('captions_preview') or {}
    if preview.get('identity') != identity:
        engine.snapshot(project, 4, 'Renderizar uma prévia curta e uma imagem das legendas com o mesmo estilo do vídeo final.', {'caption_style': style})
        engine.announce(project, 'Gerando a prévia das legendas para revisão.')
        preview = creation_captions.preview(prepared, store.folder(project),
            store.artifact(project, 'previews/captions-' + identity[:16] + '.mp4'), style,
            check_cancel=lambda: engine.check(project))
        preview.update(identity=identity, video_sha256=engine._file_hash(store.artifact(project, preview['video'])),
                       image_sha256=engine._file_hash(store.artifact(project, preview['image'])))
        project['captions_preview'], project['caption_timeline'] = preview, prepared
        store.document(project, CAPTIONS_DOC, engine._json_doc(
            '# Prévia das legendas\nTrecho real em 9:16 e imagem renderizados com o mesmo modelo de legenda da exportação final. '
            'Aprovação humana ainda pendente.', preview))
    approved = project.get('captions_approval') or {}
    if approved.get('sha256') != preview['sha256'] or approved.get('identity') != identity:
        project.update(stage=4, status='waiting_captions', message='Confira o trecho e a imagem das legendas. Escolha outro estilo ou aprove antes de montar o piloto completo.')
        store.save(project)
        return None
    _check_caption_files(project, preview)
    return prepared


def _check_caption_files(project, preview):
    engine = _engine()
    if any(engine._file_hash(store.artifact(project, preview[field])) != preview[field + '_sha256'] for field in ('video', 'image')):
        raise ValueError('Os arquivos da prévia das legendas mudaram. Gere e aprove uma nova prévia.')


def approve_captions(project, sha256):
    engine = _engine()
    if project['status'] != 'waiting_captions':
        raise ValueError('Gere uma prévia de legendas antes de aprovar.')
    engine.snapshot(project, 4, 'Registrar aprovação humana da prévia exata das legendas, do estilo e das mídias usadas.')
    preview = project.get('captions_preview') or {}
    if not sha256 or sha256 != preview.get('sha256') or preview.get('style') != project.get('caption_style') or preview.get('identity') != _caption_identity(project, project['caption_timeline']):
        raise ValueError('O estilo ou a montagem mudaram. Gere e aprove a prévia atual.')
    _check_caption_files(project, preview)
    project['captions_approval'] = {'sha256': sha256, 'identity': preview['identity'], 'at': time.time()}
    project['history'].append({'action': 'approve_captions', 'sha256': sha256, 'at': time.time()})
    current = store.read_documents(project, [CAPTIONS_DOC])[CAPTIONS_DOC]
    store.document(project, CAPTIONS_DOC, current + '\n\n## Decisão do usuário\nEstilo e prévia aprovados explicitamente: ' + sha256 + '.\n')
    project.update(status='ready', message='Legendas aprovadas. Pronto para montar o piloto completo.')
    store.save(project)
