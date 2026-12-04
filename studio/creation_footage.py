"""Discover moving footage independently of factual sources and record actual cuts."""
import copy
import math

from . import creation_store as store


def _engine():
    from . import creation
    return creation


def youtube_results(project, query):
    engine = _engine()
    query = str(query).strip()[:1000]
    if not query:
        return []
    cache = project.setdefault('search_cache', {})
    key = f"youtube:{project.get('research_round', 0)}:{query}"
    if project.get('footage_search_round'):
        key += f":alternatives-{project['footage_search_round']}"
    if key not in cache:
        try:
            found = engine.web.search_youtube(query)
        except Exception:
            found = []
            note = 'Busca direta no YouTube indisponível: ' + query + '. Tentando o serviço de busca configurado.'
            if note not in project.setdefault('research_notes', []):
                project['research_notes'].append(note)
        if not found:
            try:
                found = engine.google_results(project, 'site:youtube.com/watch ' + query)
            except store.Pending:
                found = []
        candidates = []
        for item in found:
            try:
                url = engine.web.youtube_video(item.get('url', ''))
            except (ValueError, TypeError):
                continue
            candidates.append({'url': url, 'source': url, 'kind': 'video',
                'title': str(item.get('title') or '')[:500],
                'description': str(item.get('description') or item.get('title') or '')[:1500],
                'author': str(item.get('author') or '')[:300],
                'duration_hint': item.get('duration'), 'metadata_verified': False,
                'usage': 'unverified', 'discovery_query': query})
        cache[key] = candidates
        if not candidates:
            note = 'Nenhum candidato de vídeo disponível para: ' + query
            if note not in project.setdefault('research_notes', []):
                project['research_notes'].append(note)
    result = copy.deepcopy(cache[key])
    engine._register_media(project, result)
    store.save(project)
    return result


def record(project, canonical):
    engine = _engine()
    engine.snapshot(project, 4, 'Registrar origem, autoria disponível e intervalos reais dos vídeos usados na timeline validada. '
                    'Não confundir validação técnica com revisão do conteúdo nem com licença de uso.')
    assets = {a['id']: a for a in canonical['assets']}
    catalog = {a['path']: a for a in project.get('media_catalog', []) if a.get('path')}
    fps, records, inspections = canonical['format']['fps'], [], {}
    for track in canonical['tracks']:
        if track['type'] != 'video':
            continue
        for clip in track['clips']:
            asset = assets[clip['assetId']]
            if asset['kind'] != 'video':
                continue
            path = asset['file']
            if path not in inspections:
                inspections[path] = engine.movie.validate_asset(store.artifact(project, path),
                                                                check_cancel=lambda: engine.check(project))
            probe = inspections[path]
            duration = float(probe.get('format', {}).get('duration', 0))
            if not math.isfinite(duration) or duration <= 0:
                raise store.Pending('Não foi possível verificar a duração de um vídeo usado na montagem.')
            item = catalog.get(path, {})
            begin, needed = clip.get('sourceInSeconds', 0), clip['durationInFrames']/fps
            available_end = min(duration, clip.get('sourceOutSeconds') or duration)
            records.append({'scene_id': clip.get('sceneId', ''), 'clip_id': clip['id'], 'asset_id': asset['id'],
                'media_id': item.get('id', ''), 'file': path, 'source_url': item.get('source') or item.get('url', ''),
                'author': item.get('author') or 'Autoria não informada pela fonte',
                'source_start': begin, 'source_end': min(available_end, begin+needed), 'source_duration': duration,
                'timeline_start': clip['startFrame']/fps, 'timeline_end': (clip['startFrame']+clip['durationInFrames'])/fps,
                'looped': bool(clip.get('loop')) and needed > available_end-begin+1/fps,
                'usage': item.get('usage', 'unverified')})
    if project.get('footage_usage') != records or engine.V not in project['documents']:
        project['footage_usage'] = records
        store.document(project, engine.V, engine._json_doc(
            '# Trechos de vídeo utilizados\n\nFormato 9:16. Intervalos medidos na timeline validada, incluindo transições. '
            'Autoria ausente e condições de uso não verificadas são identificadas. '
            'A validação técnica não substitui a revisão audiovisual do piloto.\n\n'
            + ('Nenhum trecho de vídeo foi incorporado nesta versão; as cenas usam imagens.\n' if not records else ''),
            {'clips': records, 'discovery_notes': project.get('research_notes', [])}))
