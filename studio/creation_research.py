"""Automatic evidence review and a saved, limited budget for complementary searches."""
import copy
import json
import re
import time

from . import creation_context as views, creation_prompts as instructions, creation_store as store

MAX_EXTRA_ROUNDS = 2


def fingerprint(project):
    data = {k: project.get(k) for k in ('theme', 'brief', 'duration', 'references', 'memory', 'research_round')}
    data['sources'] = [{k: v.get(k) for k in (*views.SOURCE_FIELDS, 'content_hash')} for v in project.get('sources', [])]
    data['instructions'] = [instructions.digest((instructions.ROOT / 'criacao_de_videos' / instructions.FILES[n]).read_text(encoding='utf-8-sig')) for n in (0, 1)]
    return instructions.digest(json.dumps(data, ensure_ascii=False, sort_keys=True))


def current(project):
    return bool(project.get('research_review') and project.get('research_review_document') and
                project.get('research_review_fingerprint') == fingerprint(project) and
                project.get('research_review_document_fingerprint') == project.get('research_review_fingerprint') and
                project.get('research_review_document') == project.get('documents', {}).get(views.RESEARCH, {}).get('sha256'))


def bound_to_script(project):
    """A visual revision reuses the documented evidence that produced its script."""
    fingerprint = project.get('research_review_fingerprint')
    return bool(fingerprint and project.get('research_review') and
                project.get('script_research_fingerprint') == fingerprint and
                project.get('research_review_document_fingerprint') == fingerprint and
                project.get('research_review_document') and
                project['research_review_document'] == project.get('documents', {}).get(views.RESEARCH, {}).get('sha256'))


def validate_review(project, answer):
    from . import creation as flow
    if not isinstance(answer, dict):
        raise store.Pending('A revisão automática não retornou um objeto válido.')
    claims, questions = answer.get('claims'), answer.get('questions')
    if not isinstance(claims, list) or not 1 <= len(claims) <= 8 or not isinstance(questions, list) or not 1 <= len(questions) <= 8:
        raise store.Pending('A revisão automática não trouxe afirmações e perguntas válidas. Retome para tentar novamente.')
    sources = {v['id']: v for v in project.get('sources', [])}
    checked, ids = [], set()
    for claim in claims:
        if not isinstance(claim, dict):
            raise store.Pending('A revisão automática trouxe uma afirmação inválida.')
        ident, text, status = claim.get('id'), claim.get('text'), claim.get('status')
        if not isinstance(ident, str) or not re.fullmatch(r'CLAIM-\d{3}', ident) or ident in ids or not isinstance(text, str) or not text.strip() or len(text) > 2000 or status not in ('confirmed', 'uncertain', 'omit'):
            raise store.Pending('A revisão automática trouxe uma afirmação inválida. Retome a pesquisa.')
        evidence = claim.get('evidence')
        if not isinstance(evidence, list):
            raise store.Pending('A revisão automática não identificou as evidências recebidas.')
        origins, urls, kept, primary = set(), set(), [], False
        for item in evidence:
            if not isinstance(item, dict):
                raise store.Pending('A revisão automática trouxe uma evidência inválida.')
            ref, origin = item.get('reference'), item.get('origin')
            if ref not in sources or not isinstance(origin, str) or not origin.strip() or len(origin) > 300 or type(item.get('primary')) is not bool:
                raise store.Pending('A revisão automática citou uma evidência ausente ou inválida.')
            url = flow.web.canonical(sources[ref]['url'])
            if url in urls:
                continue
            urls.add(url)
            origins.add(' '.join(origin.casefold().split()))
            primary |= item['primary']
            kept.append({'reference': ref, 'origin': origin, 'primary': item['primary']})
        reason = claim.get('reason', '')
        if not isinstance(reason, str) or len(reason) > 2000:
            raise store.Pending('A revisão automática trouxe uma justificativa inválida.')
        if status == 'confirmed' and not (primary or len(origins) >= 2):
            status = 'uncertain'
            reason += ' Confirmação insuficiente: falta fonte primária direta ou duas origens independentes.'
        if not kept and status != 'omit':
            status = 'omit'
            reason += ' Sem evidência consultada para sustentar a afirmação.'
        checked.append({'id': ident, 'text': text, 'status': status, 'evidence': kept, 'reason': reason})
        ids.add(ident)
    for question in questions:
        if not isinstance(question, dict) or not isinstance(question.get('question'), str) or not question['question'].strip() or not isinstance(question.get('claims'), list) or any(v not in ids for v in question['claims']):
            raise store.Pending('A revisão automática não associou as perguntas às afirmações existentes.')
    queries = answer.get('queries', [])
    if not isinstance(queries, list) or any(not isinstance(v, str) for v in queries):
        raise store.Pending('A revisão automática trouxe consultas inválidas.')
    return {'questions': copy.deepcopy(questions), 'claims': checked, 'queries': [v[:500] for v in queries if v.strip()][:3]}


def review(project):
    from . import creation as flow
    evidence = flow.obj({'reference': flow.STR, 'origin': flow.STR, 'primary': flow.BOOL})
    claim = flow.obj({'id': flow.STR, 'text': flow.STR, 'status': flow.STR,
                      'evidence': flow.arr(evidence), 'reason': flow.STR})
    schema = flow.obj({'questions': flow.arr(flow.obj({'question': flow.STR, 'claims': flow.arr()})),
                       'claims': flow.arr(claim), 'queries': flow.arr()})
    result = flow.ask(project, 1, 'Revisar cobertura e confirmação das afirmações do vídeo. '
                      'Definir as perguntas necessárias ao tema e à duração, não apenas as respondidas pelas fontes. '
                      'Retornar de 1 a 8 afirmações centrais com IDs CLAIM-001 etc. '
                      'status: confirmed, uncertain ou omit. Citar somente IDs REF recebidos. '
                      'Cada evidência informa reference, origin (origem REAL da informação) e primary '
                      '(true somente para evidência primária direta da afirmação). '
                      'Republicações, matérias copiadas e textos baseados no mesmo comunicado compartilham origin. '
                      'Confirmar somente com uma fonte primária direta ou duas origens independentes concordantes. '
                      'Avaliar datas, acesso parcial, limitações, contradições e pertinência. '
                      'Associar cada pergunta aos IDs de afirmação; lista vazia se ainda não houver resposta. '
                      'Propor até três queries específicas para lacunas ou confirmações fracas. '
                      'Quando search_budget_exhausted for true, manter incertezas explícitas ou omitir, '
                      'sem fingir confirmação nem solicitar decisão do usuário. Não acrescentar fatos externos.',
                      schema, {'consulted_sources': project.get('sources', []),
                               'previous_review': project.get('research_review', {}),
                               'search_budget_exhausted': project['research_progress']['extra_rounds'] >= MAX_EXTRA_ROUNDS})
    return validate_review(project, result)


def _needs_search(report):
    by_id = {v['id']: v for v in report['claims']}
    return (any(v['status'] != 'confirmed' for v in report['claims']) or
            any(not q['claims'] or any(by_id[v]['status'] != 'confirmed' for v in q['claims']) for q in report['questions']))


def _collect(project, batch):
    from . import creation as flow
    found = batch.setdefault('found', [])
    batch['failed_queries'] = []
    for query in batch['queries']:
        if query in batch.setdefault('searched', []):
            continue
        flow.announce(project, 'Pesquisando evidências: ' + query[:140])
        try:
            found.extend(flow.google_results(project, query))
            batch['searched'].append(query)
        except store.Pending as error:
            project.setdefault('research_notes', []).append('Consulta indisponível: ' + query[:300] + '. ' + str(error))
            batch['failed_queries'].append(query)
        store.save(project)
    if not batch.get('media_done'):
        # Only the initial batch discovers visual candidates. Gap searches are factual.
        for query in batch.get('media_queries', [])[:3]:
            try:
                flow._register_media(project, flow.google_results(project, query, images=True))
            except store.Pending as error:
                project.setdefault('research_notes', []).append('Busca visual indisponível: ' + str(error))
        if batch.get('initial'):
            for query in (batch.get('media_queries', [])[:2] or batch['queries'][:1]):
                try:
                    found.extend(flow.youtube_results(project, query))
                except Exception:
                    project.setdefault('research_notes', []).append('Busca YouTube indisponível nesta coleta.')
        batch['media_done'] = True
        store.save(project)
    seeds = [{'url': v} for v in project['references'] if v.startswith(('http://', 'https://'))] if batch.get('initial') else []
    for seed in seeds:
        if flow.media.is_youtube(seed['url']):
            try:
                url = flow.web.youtube_video(seed['url'])
                flow._register_media(project, [{'url': url, 'source': url, 'kind': 'video', 'usage': 'unverified'}])
            except ValueError:
                pass
    sources = project.setdefault('sources', [])
    known = {flow.web.canonical(v['url']) for v in sources}
    hashes = {v.get('content_hash') for v in sources}
    progress = project['research_progress']
    attempted = progress.setdefault('attempted', [])
    for candidate in flow.research_candidates(seeds, found)[:24]:
        flow.check(project)
        if batch.get('added', 0) >= (8 if batch.get('initial') else 6):
            break
        url = flow.web.canonical(candidate['url'])
        if url in known or url in attempted:
            continue
        try:
            flow.announce(project, f'Consultando evidências: {len(sources)} fontes preservadas.')
            source = flow.web.read_source(url)
            original = source.pop('text')
            raw_name = f"sources/{source['content_hash']}.txt"
            raw_path = store.artifact(project, raw_name)
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_text(original, encoding='utf-8')
            if source['content_hash'] not in hashes:
                source.update(consulted=time.time(), raw_path=raw_name, available_characters=len(original),
                              read_characters=min(len(original), 24000), origin='user' if any(v['url'] == url for v in seeds) else 'discovered')
                if len(original) > 24000:
                    source['access'] = 'partial_' + source['access']
                result = flow.ask(project, 1, 'Resumir somente o conteúdo de fato recebido desta fonte. Avaliar relevância direta para '
                                  'a pergunta do vídeo; não incluir contexto periférico apenas para aumentar a quantidade. '
                                  'Registrar fatos aproveitáveis, origem da informação, datas e limitações sem inventar evidência.',
                                  flow.obj({'relevant': flow.BOOL, 'summary': flow.STR, 'facts': flow.arr(), 'limitations': flow.STR}),
                                  {'source': source, 'consulted_content': original[:24000]})
                if result.get('relevant') is True and isinstance(result.get('summary'), str) and result['summary'].strip() and isinstance(result.get('facts'), list) and result['facts'] and all(isinstance(v, str) for v in result['facts']):
                    source.update({k: result[k] for k in ('relevant', 'summary', 'facts', 'limitations') if k in result})
                    source['id'] = f'REF-{len(sources)+1:03d}'
                    sources.append(source)
                    known.add(url)
                    hashes.add(source['content_hash'])
                    flow._register_media(project, source.get('images', []))
                    if flow.media.is_youtube(url):
                        flow._register_media(project, [{'url': url, 'source': url, 'description': source['title'], 'kind': 'video', 'usage': 'unverified'}])
                    batch['added'] = batch.get('added', 0) + 1
        except (store.Pending, flow.Cancelled, flow.ai.AIError):
            raise
        except Exception:
            project.setdefault('research_notes', []).append('Fonte não consultada: ' + url[:300])
        attempted.append(url)
        project['source_count'] = len(sources)
        store.save(project)
    batch['complete'] = True
    store.save(project)


def _save_document(project):
    from . import creation as flow
    report = project['research_review']
    lines = [f"# Pesquisa — {project['theme']}", f"Formato: 9:16; duração: {project['duration']} s.",
             '## Cobertura e confirmação automática']
    for q in report['questions']:
        lines.append('- ' + q['question'] + ' (' + ', '.join(q['claims']) + ')')
    for c in report['claims']:
        lines.append(f"\n### {c['id']} — {c['status']}\n{c['text']}\n" +
                     'Fontes: ' + ', '.join(v['reference'] for v in c['evidence']) + '\n' + c['reason'])
    lines.append('\nIncertezas devem ser apresentadas como incertezas; afirmações omitidas não entram no roteiro.')
    # The complete records remain available to the user, regardless of the prompt selection.
    data = {'briefing': {k: project.get(k) for k in ('theme', 'duration', 'brief', 'memory', 'platform')},
            'coverage': report, 'references': project.get('sources', []), 'media': project.get('media_catalog', []),
            'notes': project.get('research_notes', [])}
    store.document(project, flow.R, flow._json_doc('\n\n'.join(lines), data))
    project['research_review_document'] = project['documents'][flow.R]['sha256']
    project['research_review_document_fingerprint'] = project['research_review_fingerprint']
    store.save(project)


def research(project, *, advance=True):
    from . import creation as flow
    if not current(project):
        # An intermediate review must never inherit the binding of an older document.
        project.pop('research_review_document', None)
        project.pop('research_review_document_fingerprint', None)
        generation = project.get('research_round', 0)
        progress = project.get('research_progress')
        if not progress or progress.get('generation') != generation:
            progress = {'generation': generation, 'extra_rounds': 0, 'batches': [], 'attempted': []}
            project['research_progress'] = progress
        if not progress['batches']:
            # Old projects already have an archive; review it before buying more searches.
            if project.get('sources'):
                progress['batches'].append({'queries': [], 'complete': True, 'initial': True})
            else:
                plan = flow.ask(project, 1, 'Planejar até cinco consultas factuais para responder à pergunta central e confirmar '
                                'as afirmações necessárias à duração do vídeo. Priorizar fontes primárias e origens independentes. '
                                'Incluir até três media_queries para trechos de vídeos, imagens e trilha, separadas da pesquisa factual.',
                                flow.obj({'queries': flow.arr(), 'media_queries': flow.arr()}), {'user_references': project['references']})
                queries = [v[:500] for v in plan.get('queries', []) if isinstance(v, str) and v.strip()][:5]
                if not queries:
                    raise store.Pending('A IA não propôs consultas factuais válidas. Retome a pesquisa.')
                progress['batches'].append({'queries': queries, 'media_queries': [v[:500] for v in plan.get('media_queries', []) if isinstance(v, str) and v.strip()][:3], 'initial': True})
            store.save(project)
        while True:
            batch = progress['batches'][-1]
            if not batch.get('complete'):
                _collect(project, batch)
            if not batch.get('review') or project.get('research_review_fingerprint') != fingerprint(project):
                flow.announce(project, 'Revisando automaticamente a cobertura e a confirmação das afirmações.')
                report = review(project)
                batch['review'] = report
                project['research_review'] = report
                project['research_review_fingerprint'] = fingerprint(project)
                store.save(project)
            report = batch['review']
            from . import creation_learning as learning
            if _needs_search(report):
                learning.note(project, 1, 'coverage_gap', 'A revisão encontrou lacunas ou afirmações sem confirmação suficiente.',
                              'Fazer buscas complementares; manter incertezas explícitas ou omitir afirmações sem apoio.',
                              status='observed', token=str(progress['extra_rounds']))
            if not _needs_search(report):
                break
            if batch.get('failed_queries'):
                batch['complete'] = False
                batch.pop('review', None)
                store.save(project)
                raise store.Pending('O serviço de pesquisa ficou indisponível para uma lacuna. As evidências e o orçamento foram preservados; retome para tentar a mesma busca.')
            if progress['extra_rounds'] >= MAX_EXTRA_ROUNDS:
                break
            queries = report['queries'] or [q['question'] for q in report['questions'] if not q['claims']]
            if not queries:
                queries = [c['text'] + ' fonte primária confirmação' for c in report['claims'] if c['status'] != 'confirmed']
            progress['extra_rounds'] += 1
            progress['batches'].append({'queries': queries[:3], 'initial': False})
            store.save(project)
        _save_document(project)
        learning.note(project, 1, 'research_review', 'Evitar tratar fontes repetidas ou evidência insuficiente como confirmação.',
                      'Revisar cobertura, independência das origens e fonte primária; explicitar o que permanece incerto.',
                      status='validated', token=project['research_review_fingerprint'],
                      result='Revisão documentada; incertezas não equivalem a fatos confirmados.')
    project['source_count'] = len(project.get('sources', []))
    if advance:
        project.update(stage=2, status='running', message='Pesquisa revisada automaticamente. Preparando o roteiro.')
    store.save(project)
