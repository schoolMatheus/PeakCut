"""Private, traceable lessons. An attempted change is never proof of success."""
import copy
import json
import re
import time

from . import creation_store as store, ctx
from .creation_prompts import digest

STATUSES = {'observed', 'attempted', 'validated', 'approved', 'superseded'}
_RECOVERED = set()


def _cycle(project, stage):
    if stage == 2:
        return project.get('script_generation', 0)
    return project.get('voice_take', 0) if stage == 3 else project.get('revision', 0)


def _text(value, limit):
    text = str(value or '')
    # Service addresses and local paths are not reusable editorial lessons.
    text = re.sub(r'https?://\S+|[A-Za-z]:[\\/][^\s]+', '[origem no projeto]', text)
    return text.strip()[:limit]


def note(project, stage, kind, problem, improvement, *, status='attempted', cycle=None,
         result='', token='', historical=False, documents=None):
    if stage not in range(1, 6) or status not in STATUSES:
        raise ValueError('Etapa ou situação do aprendizado inválida.')
    cycle = cycle if cycle is not None else _cycle(project, stage)
    problem, improvement = _text(problem, 600), _text(improvement, 900)
    ident = digest(json.dumps([stage, kind, problem.casefold(), improvement.casefold(), cycle, token], ensure_ascii=False))[:24]
    events = project.setdefault('learning_events', [])
    if any(v['id'] == ident for v in events):
        return
    events.append({'id': ident, 'stage': stage, 'kind': kind, 'problem': problem,
        'improvement': improvement, 'status': status, 'cycle': cycle,
        'result': _text(result, 300), 'at': time.time(), 'historical': historical,
        'source_token': _text(token, 160),
        'documents': {k: copy.deepcopy(v) for k, v in (documents if documents is not None else project.get('documents', {})).items() if int(k[:2]) <= stage}})


def validate(project, stage, status, *, cycle=None, result=''):
    if status not in ('validated', 'approved'):
        raise ValueError('Validação de aprendizado inválida.')
    cycle = cycle if cycle is not None else _cycle(project, stage)
    for event in project.get('learning_events', []):
        if event['stage'] == stage and event['cycle'] == cycle and event['status'] in ('attempted', 'validated'):
            event.update(status=status, result=_text(result, 300), updated=time.time())


def supersede(project, stage, kind=None):
    for event in project.get('learning_events', []):
        if event['stage'] == stage and event['status'] == 'attempted' and (kind is None or event['kind'] == kind):
            event.update(status='superseded', updated=time.time())


def sync(project):
    """Update only this project's occurrences under the channel lock."""
    events = project.get('learning_events', [])
    if not events:
        return
    with store.LOCK:
        store.folder(project)  # Enforce both account and channel ownership.
        path = store.channel_dir(project['creator']) / 'learning.json'
        data = store.read(path, {'projects': {}})
        saved = data['projects'].get(project['id'], {})
        merged = {**saved, **{v['id']: saved[v['id']] if v['historical'] and v['id'] in saved else v for v in events}}
        if merged == saved:
            return
        data['projects'][project['id']] = copy.deepcopy(merged)
        store.atomic(path, data)
        ctx.bump()


def read(cid):
    data = store.read(store.channel_dir(cid) / 'learning.json', {'projects': {}})
    rows = {}
    for pid, events in data['projects'].items():
        for event in events.values():
            key = digest(json.dumps([event['stage'], ' '.join(event['problem'].casefold().split()),
                                    ' '.join(event['improvement'].casefold().split())], ensure_ascii=False))[:24]
            ref = {'project': pid, 'event': event['id'], 'status': event['status'],
                   'historical': event['historical'], 'cycle': event['cycle'], 'documents': event['documents'],
                   'source_token': event.get('source_token', '')}
            row = rows.setdefault(key, {**copy.deepcopy(event), 'id': key, 'occurrences': 0, 'evidence': []})
            row['occurrences'] += 1
            if event.get('updated', event['at']) >= row.get('updated', row['at']):
                row.update(status=event['status'], result=event['result'], updated=event.get('updated', event['at']))
            row['evidence'].append(ref)
    return sorted(rows.values(), key=lambda r: r.get('updated', r['at']), reverse=True)


def context(cid, stage):
    with store.LOCK:
        if (ctx.uid(), cid) not in _RECOVERED:
            recover(cid)
    selected = []
    rows = read(cid)
    # Keep room for both checked solutions and recent problems still needing work.
    checked = [r for r in rows if r['stage'] == stage and r['status'] in ('validated', 'approved')]
    unresolved = [r for r in rows if r['stage'] == stage and r['status'] in ('observed', 'attempted')]
    unresolved.sort(key=lambda r: r['kind'] in ('document_revision', 'historical_document'))
    for row in checked[:6] + unresolved[:8]:
        if row['stage'] != stage or row['status'] == 'superseded':
            continue
        item = {k: row[k] for k in ('id', 'problem', 'improvement', 'result', 'status', 'occurrences')}
        item['origins'] = [{k: e[k] for k in ('project', 'event', 'status')} for e in row['evidence'][-3:]]
        if len(json.dumps(selected + [item], ensure_ascii=False)) > 12000:
            break
        selected.append(item)
        if len(selected) == 8:
            break
    return {'stage': stage, 'lessons': selected}


def _document_records(project):
    names = set(project.get('documents', {})) | set(project.get('document_versions', {}))
    for name in sorted(names):
        if not store.DOC.fullmatch(name):
            continue
        directory = store.artifact(project, f'documents/{name[:-3]}/placeholder.md').parent
        for path in sorted(directory.glob('r*.md')):
            if path.is_symlink() or not re.fullmatch(r'r\d+\.md', path.name):
                continue
            try:
                relative = str(path.relative_to(store.folder(project))).replace('\\', '/')
                text = store.artifact(project, relative).read_text(encoding='utf-8')
            except (OSError, ValueError):
                continue
            sha = digest(text)
            current = project.get('documents', {}).get(name, {})
            verified = current.get('path') == relative and current.get('sha256') == sha
            yield name, {'path': relative, 'revision': int(path.stem[1:]), 'sha256': sha}, text, verified


def recover(cid):
    """Recover only facts actually recorded by older projects, without new AI calls."""
    with store.LOCK:
        for path in (store.channel_dir(cid) / 'projects').glob('*/project.json'):
            if path.is_symlink() or path.parent.is_symlink():
                continue
            try:
                project = store.get(cid, path.parent.name)
            except (FileNotFoundError, ValueError):
                continue
            for name, item, text, verified in _document_records(project):
                # An existing document establishes a revision, not that its choices worked.
                note(project, int(name[:2]), 'historical_document', f'Registro da etapa: {name}',
                     text.split('## Dados estruturados para continuidade', 1)[0],
                     status='observed', token=item['path'] + ':' + item['sha256'], cycle=item['path'], historical=True,
                     documents={name: item},
                     result=f'Revisão {item["revision"]} preservada. Consultar a revisão antes de reutilizar a escolha.')
                if name in ('04_revisao_piloto.md', '05_entrega_final.md'):
                    try:
                        structured = json.loads(text.split('```json\n', 1)[1].rsplit('\n```', 1)[0])
                    except (IndexError, ValueError):
                        continue
                    if not isinstance(structured, dict):
                        continue
                    report = structured.get('audiovisual', {})
                    if not isinstance(report, dict) or not isinstance(report.get('parts', []), list):
                        continue
                    parts = [part for part in report.get('parts', []) if isinstance(part, dict)]
                    issues = [str(v) for part in parts for v in part.get('issues', [])]
                    note(project, int(name[:2]), 'historical_review', '; '.join(issues) or 'Verificação audiovisual documentada.',
                         '; '.join(str(v.get('summary', '')) for v in parts),
                         status='validated' if verified and report.get('ok') is True else 'observed',
                         token=item['path'] + ':' + item['sha256'], cycle=item['path'], historical=True,
                         documents={name: item},
                         result='Revisão automática documentada, sem pressupor aprovação humana ou resultado de público.')
            preview, approval = project.get('narration_preview') or {}, project.get('narration_approval') or {}
            if approval.get('sha256') and approval.get('sha256') == preview.get('sha256') and approval.get('identity') == preview.get('identity'):
                note(project, 3, 'historical_voice_approval', 'Revisão humana da narração.',
                     'A versão identificada na aprovação foi aceita pelo usuário.', status='approved',
                     token=approval['sha256'], cycle=approval['sha256'], historical=True)
            for row in project.get('feedback', []):
                note(project, 4, 'legacy_feedback', row.get('text'), 'Pedido registrado; conferir o resultado no projeto.',
                     status='observed', token=str(row.get('at', '')), cycle=row.get('revision', 0), historical=True)
            for row in project.get('history', []):
                action = row.get('action')
                if action == 'automatic_pilot_repair':
                    note(project, 4, action, row.get('problem') or 'A revisão registrou uma falha no piloto.',
                         row.get('improvement') or 'Uma correção automática foi tentada; resultado não confirmado neste registro.',
                         token=str(row.get('at', '')), cycle=row.get('revision', 0), historical=True)
                elif action == 'correct_captions':
                    note(project, 4, action, row.get('text'), row.get('summary'),
                         token=str(row.get('at', '')), cycle=row.get('revision', 0), historical=True)
                elif action == 'approve' and isinstance(row.get('revision'), int):
                    note(project, 4, 'historical_pilot_approval', 'Revisão humana do piloto.',
                         f'O histórico registra aprovação explícita do piloto r{row["revision"]}.', status='approved',
                         token=str(row.get('at', '')), cycle=row['revision'], historical=True, documents={},
                         result='Aprovação histórica dessa versão; não aprova revisões posteriores.')
            sync(project)
        _RECOVERED.add((ctx.uid(), cid))
    return read(cid)


def document_change(project, name, previous, item, text):
    if not previous:
        return
    # The prose before the structured data describes the revision; facts remain episodic.
    description = text.split('## Dados estruturados para continuidade', 1)[0]
    note(project, int(name[:2]), 'document_revision', f'Documento revisado: {name}',
         description, status='observed', token=item['sha256'],
         result=f'Revisão {previous["revision"]} → {item["revision"]}. Mudança documentada, sem aprovação presumida.')
