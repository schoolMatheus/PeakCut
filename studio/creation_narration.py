"""One complete synthesis per take; scene edits never cut up the narrator's audio."""
import copy
import difflib
import json

from . import creation_store as store, creation_prompts as prompts

POLICY = 'single_request_v1'


def _engine():
    from . import creation
    return creation


def ordered_lines(project):
    lines = project['narration']['lines']
    return [line for scene in project['script']['scenes'] for line in lines if line['scene_id'] == scene['id']]


def plan_hash(project):
    return prompts.digest(json.dumps([{k: line.get(k) for k in ('id', 'scene_id', 'text', 'direction', 'pause_after')}
                                      for line in ordered_lines(project)], ensure_ascii=False, sort_keys=True))


def synthesize(project, settings):
    engine = _engine()
    lines = ordered_lines(project)
    text = '\n\n'.join(line['text'].strip() for line in lines)
    # A provider limit must stop the take, never trigger automatic segmentation.
    if not text or len(text) > 4096:
        raise store.Pending('A narração integral precisa ter até 4.096 caracteres nesta integração. '
                            'Encurte o roteiro ou escolha uma integração que comporte o texto inteiro em uma requisição. '
                            'O áudio não será dividido em várias sínteses.')
    direction = '\n'.join(filter(None, [settings.get('direction', ''),
        'Narre TODO o texto em uma única interpretação contínua, com uma só voz e timbre consistente. '
        'As orientações por parágrafo indicam apenas interpretação e pausas naturais; não troque de locutor. '
        'Leia somente o texto da narração, sem anunciar cenas, parágrafos ou orientações.',
        *[f"Parágrafo {i}: {line.get('direction', '')}. Pausa natural sugerida: {line.get('pause_after', 0)} s."
          for i, line in enumerate(lines, 1)]]))
    recipe = copy.deepcopy(project['voice_config'])
    fingerprint = prompts.digest(json.dumps([POLICY, text, direction, recipe, project.get('voice_take', 0)],
                                           ensure_ascii=False, sort_keys=True))
    relative = f'audio/narration-take-{fingerprint[:16]}.mp3'
    path = store.artifact(project, relative)
    receipt = path.with_suffix('.json')
    saved = store.read(receipt, {})
    if saved.get('state') == 'complete':
        if not path.is_file() or saved.get('sha256') != engine._file_hash(path):
            raise store.Pending('O áudio integral desta versão foi alterado ou removido. Solicite uma nova prévia completa da voz.')
    elif saved:
        raise store.Pending('A tentativa anterior de síntese não foi concluída ou confirmada. '
                            'Solicite uma nova prévia para gerar outra narração integral; não haverá repetição automática nem colagem de falas.')
    else:
        engine.snapshot(project, 3, 'Sintetizar TODO o texto em UMA requisição com UMA voz. '
                        'Não dividir, concatenar falas nem regenerar trechos.', {'text': text, 'policy': POLICY})
        engine.announce(project, 'Gerando a narração inteira em uma única requisição e com uma só voz.')
        # Persist intent first: a timeout may still have consumed a paid request.
        saved = {'state': 'requested', 'policy': POLICY, 'fingerprint': fingerprint,
                 'text_sha256': prompts.digest(text), 'plan_sha256': plan_hash(project),
                 'voice_config': recipe, 'audio': relative}
        store.atomic(receipt, saved)
        try:
            result = engine.ai.creation_speech(settings, text, direction, path)
            saved.update(result, state='complete', duration=engine.movie.audio_duration(path),
                         sha256=engine._file_hash(path), request_count=1)
            store.atomic(receipt, saved)
        except Exception:
            raise store.Pending('Não foi possível confirmar a síntese da narração integral. '
                                'Solicite uma nova prévia completa. O sistema não juntará falas de requisições diferentes.') from None
    project['single_narration'] = saved
    store.save(project)
    engine.announce(project, 'Conferindo a narração integral, sem refazer falas isoladas.')
    report = engine.review_media(project, 3, path, {'text': text, 'voice_config': recipe,
                                 'policy': POLICY, 'check': 'Conteúdo integral, uma voz e consistência de timbre.'})
    project['single_narration']['review'] = report
    if not report['ok']:
        project['narration_issues'] = report
        if not project.get('review_narration', False):
            raise store.Pending('A revisão encontrou problemas na narração integral. '
                                'Ative a prévia para avaliá-la ou solicite outra versão completa; falas isoladas não serão substituídas.')
    else:
        project.pop('narration_issues', None)
    store.save(project)


def integrate(project, *, align=False):
    """Map scene/word times onto the master; the audio itself is never cut or joined."""
    engine = _engine()
    master = project['single_narration']
    if master.get('policy') != POLICY or master.get('sha256') != engine._file_hash(store.artifact(project, master['audio'])):
        raise store.Pending('Gere e aprove uma narração integral em uma única requisição antes de montar o vídeo.')
    sources = project['script']['scenes']
    lines = ordered_lines(project)
    texts = [' '.join(line['text'] for line in lines if line['scene_id'] == scene['id']) for scene in sources]
    duration = master['duration']
    words = None
    boundaries = [0.]
    if align and len(sources) > 1:
        from . import creation_captions as captions
        engine.snapshot(project, 4, 'Alinhar as cenas e legendas ao áudio integral já aprovado, sem editar nem ressintetizar a voz.')
        words = captions.recognized(store.folder(project), store.artifact(project, master['audio']), duration,
                                    'pt', lambda: engine.check(project))
        tokens = [captions._key(token) for text in texts for token in text.split()]
        matches = difflib.SequenceMatcher(None, tokens, [captions._key(w['w']) for w in words], autojunk=False)
        mapping = {block.a+i: block.b+i for block in matches.get_matching_blocks() for i in range(block.size)}
        if len(mapping) < .65 * len(tokens):
            raise store.Pending('O reconhecimento não alinhou o texto à narração com segurança. '
                                'O áudio integral foi preservado. Confira a prévia e o texto antes de retomar.')
        offset = len(texts[0].split())
        for text in texts[1:]:
            indices = [mapping[i] for i in range(offset, offset+len(text.split())) if i in mapping]
            if not indices:
                raise store.Pending('Uma cena não pôde ser localizada na narração integral. Confira o texto e a prévia; a voz foi preservada.')
            first = min(indices)
            boundary = (words[first-1]['e'] + words[first]['s'])/2 if first else words[0]['s']
            if boundary <= boundaries[-1] + .1 or boundary >= duration-.1:
                raise store.Pending('Os tempos reconhecidos das cenas precisam de revisão. A narração integral foi preservada.')
            boundaries.append(boundary)
            offset += len(text.split())
    else:
        weights = [max(1, len(text.split())) for text in texts]
        boundaries.extend(duration * sum(weights[:i])/sum(weights) for i in range(1, len(sources)))
    boundaries.append(duration)
    scenes = []
    for index, source in enumerate(sources):
        start, end = boundaries[index:index+2]
        scene = copy.deepcopy(source)
        scene.update(audio=master['audio'], duration=end-start, timeline_start=start, caption=texts[index],
                     captions=[{'text': texts[index], 'start': 0, 'end': end-start}])
        scenes.append(scene)
    project['integrated'] = {'aspect': '9:16', 'narration_audio': master['audio'],
        'narration_sha256': master['sha256'], 'narration_policy': POLICY,
        'scenes': scenes, 'tracks': copy.deepcopy(project['script'].get('tracks', [])), 'duration': duration,
        'scene_alignment_pending': len(sources) > 1 and not align}
    store.document(project, engine.I, engine._json_doc(
        '# Roteiro integrado\n\nFormato: 9:16; 1080×1920, 30 fps. '
        'Uma narração integral de uma única requisição, sem colagem de falas. '
        + ('Tempos das cenas alinhados ao áudio real.' if align or len(sources) == 1 else
           'Tempos de cena provisórios: serão alinhados ao áudio após a aprovação da voz.')
        + '\n\n' + project['narration']['document'], {'timeline': project['integrated'], 'lines': lines}))
    store.save(project)


def ensure_aligned(project):
    if not project.get('single_narration'):
        raise store.Pending('Esta narração antiga foi montada por trechos. Solicite uma nova prévia integral antes de continuar.')
    from . import creation_previews
    creation_previews._narration_identity(project)
    if project.get('integrated', {}).get('scene_alignment_pending'):
        integrate(project, align=True)
