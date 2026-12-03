"""Small views of the saved archive for each creation operation."""
import copy
import json
import re
import unicodedata


RESEARCH = '01_pesquisa_referencias.md'
SOURCE_FIELDS = ('id', 'url', 'title', 'author', 'published', 'consulted', 'access',
                 'summary', 'facts', 'limitations', 'raw_path', 'read_characters', 'available_characters')
MEDIA_FIELDS = ('id', 'url', 'source', 'kind', 'title', 'description', 'author', 'usage',
                'path', 'duration', 'duration_hint', 'metadata_verified', 'license')


def source_view(source, query=''):
    # The full text and image inventory remain in the archive, reachable by ID.
    view = {k: copy.deepcopy(source[k]) for k in SOURCE_FIELDS if k in source}
    for field, limit in (('summary', 1200), ('limitations', 1000)):
        if len(str(view.get(field, ''))) > limit:
            view[field] = str(view[field])[:limit] + ' [trecho; íntegra no acervo]'
    facts = source.get('facts', [])
    words = _words(query)
    relevant = sorted(facts, key=lambda v: len(words & _words(v)), reverse=True) if words else facts
    view['facts'] = [str(v)[:500] for v in relevant[:6]]
    if len(facts) > 6 or any(len(str(v)) > 500 for v in facts):
        view['facts_excerpt'] = True
        view['facts_total'] = len(facts)
    for key, limit in (('title', 400), ('author', 300), ('url', 2048)):
        if key in view: view[key] = str(view[key])[:limit]
    return view


def source_views(sources, query):
    words = _words(query)
    ranked = sorted(reversed(sources), key=lambda v: len(words & _words(str(v.get('title', '')) + ' ' + str(v.get('summary', '')) + ' ' + str(v.get('facts', [])))), reverse=True)
    result, characters = [], 0
    for source in ranked:
        view = source_view(source, query)
        size = len(json.dumps(view, ensure_ascii=False))
        if characters + size > 100000:
            continue
        result.append(view)
        characters += size
        if len(result) >= 32:
            break
    return result


def _words(value):
    text = unicodedata.normalize('NFKD', str(value).lower())
    return {w[:-1] if len(w) > 4 and w.endswith('s') else w for w in
            re.findall(r'[a-z0-9]{3,}', ''.join(c for c in text if not unicodedata.combining(c)))} - {
        'the', 'and', 'para', 'com', 'uma', 'que', 'from', 'https', 'www', 'youtube', 'video'}


def media_view(items, query, *, selected=(), limit=24):
    words = _words(query)
    def score(item):
        return len(words & _words(' '.join(str(item.get(k, '')) for k in ('title', 'description', 'discovery_query'))))
    ranked = sorted(items, key=score, reverse=True)
    chosen = [v for v in items if v.get('id') in selected]
    # Include relevant videos and audio even when an image search returned hundreds of banners.
    for kind in ('video', 'audio'):
        chosen.extend([v for v in ranked if v.get('kind') == kind and score(v) > 0][:4])
    chosen.extend(ranked)
    result, seen = [], set()
    for item in chosen:
        identity = item.get('id') or item.get('url')
        if identity in seen:
            continue
        if len(result) >= max(limit, len(set(selected))):
            break
        seen.add(identity)
        view = {k: copy.deepcopy(item[k]) for k in MEDIA_FIELDS if k in item}
        for field in ('title', 'description'):
            if field in view:
                view[field] = str(view[field])[:600]
        result.append(view)
    return result


def _structured(text):
    marker = '## Dados estruturados para continuidade'
    prose, sep, tail = text.partition(marker)
    match = re.search(r'```json\s*(.*?)```', tail, re.S) if sep else None
    if match:
        try:
            return prose.strip(), json.loads(match.group(1))
        except ValueError:
            pass
    return text, None


def _selected(project, extra):
    current = extra.get('current') or project.get('integrated') or project.get('script') or {}
    return {v.get('media_id') for k in ('scenes', 'tracks') for v in current.get(k, []) if v.get('media_id')}


def prepare(project, stage, documents, extra=None):
    """Never edit saved documents; a run records both archive hashes and view hashes."""
    extra = copy.deepcopy(extra or {})
    query = project['theme'] + ' ' + project.get('brief', '')
    previous = extra.get('previous_review', {})
    if previous:
        query += ' ' + ' '.join(c.get('text', '') for c in previous.get('claims', []) if c.get('status') != 'confirmed')
    if extra.get('specification'):
        query = json.dumps(extra['specification'], ensure_ascii=False)
    selected = _selected(project, extra)
    sources = project.get('sources', [])
    report = project.get('research_review')
    if report and stage >= 2:
        supported = {e['reference'] for c in report['claims'] if c['status'] != 'omit' for e in c['evidence']}
        sources = [v for v in sources if v.get('id') in supported]
    scenes = (project.get('integrated') or project.get('script') or {}).get('scenes', [])
    refs = {ref for scene in scenes for ref in scene.get('references', [])}
    if stage >= 3 and refs:
        sources = [v for v in sources if v.get('id') in refs]
    docs = {}
    for name, text in documents.items():
        prose, data = _structured(text)
        if name == RESEARCH:
            # A previous synthesis can repeat every source and the entire media inventory.
            view = {'archive': project['documents'][name], 'sources': source_views(sources, query),
                    'coverage': project.get('research_review', {}),
                    'scope': 'Usar apenas afirmações confirmadas; incertezas precisam ser explícitas. Omitir as descartadas.'}
            if not sources and not project.get('research_review'):
                view['legacy_summary'] = prose.partition('## Registro das fontes consultadas')[0]
            if stage in (2, 4) and not extra.get('options'):
                view['media'] = media_view(project.get('media_catalog', []), query, selected=selected)
            docs[name] = json.dumps(view, ensure_ascii=False)
        elif data is not None:
            # Reviews also contain the full catalog for archival credits, not for every edit.
            if isinstance(data, dict):
                data = {k: v for k, v in data.items() if k not in ('media_catalog', 'credits', 'metrics', 'feedback')}
            docs[name] = prose + '\n' + json.dumps(data, ensure_ascii=False)
        else:
            docs[name] = text
    for key in ('consulted_sources',):
        if key in extra:
            total = len(extra[key])
            extra[key] = source_views(extra[key], query)
            extra['source_selection'] = {'archive_count': total, 'sent_count': len(extra[key]),
                                         'note': 'Seleção por relevância; trechos marcados não equivalem à íntegra do acervo.'}
    if 'source' in extra:
        extra['source'] = source_view(extra['source'], query)
    for key in ('media_catalog', 'options'):
        if key in extra:
            extra[key] = media_view(extra[key], query, selected=selected if key == 'media_catalog' else ())
    return docs, extra
