"""Manual publication observations, separate from production and its approvals."""
import copy
import math
import statistics
import time
import uuid

from . import ctx, creation_store as store

METRICS = ('views', 'engaged_views', 'feed_shown', 'likes', 'comments', 'shares',
           'stayed_pct', 'avg_view_seconds', 'avg_view_pct')
COUNTS = METRICS[:6]
VARIABLES = ('opening', 'duration', 'cta')


def text(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'Informe um texto válido de até {limit} caracteres.')
    return value.strip()


def number(value, maximum=None, positive=False, integer=False):
    if (type(value) not in (int, float) or not math.isfinite(value) or value < 0 or
            (positive and value == 0) or (maximum is not None and value > maximum) or
            (integer and value != int(value))):
        raise ValueError('Informe números válidos, sem negativos, dentro dos limites do campo.')
    return value


def location(cid, pid):
    return store.folder(store.get(cid, pid)) / 'performance.json'


def read(cid, pid):
    return store.read(location(cid, pid), {'experiments': [], 'observations': [], 'learnings': []})


def write(cid, pid, data):
    store.atomic(location(cid, pid), data)
    ctx.bump()


def experiment(cid, pid, body):
    if not isinstance(body, dict) or set(body) - {'variable', 'hypothesis', 'variant'}:
        raise ValueError('Experiência inválida.')
    if body.get('variable') not in VARIABLES:
        raise ValueError('Escolha abertura, duração ou chamada para interação.')
    row = {'id': uuid.uuid4().hex, 'at': time.time(), 'variable': body['variable'],
           'hypothesis': text(body.get('hypothesis'), 1500, True),
           'variant': text(body.get('variant'), 1500, True)}
    with store.LOCK:
        data = read(cid, pid)
        if len(data['experiments']) >= 100:
            raise ValueError('O projeto já tem 100 versões de experiência.')
        data['experiments'].append(row)
        write(cid, pid, data)
    return row


def observe(cid, pid, body):
    allowed = {'window_hours', 'duration_seconds', 'source', 'group', 'metrics', 'notes'}
    if not isinstance(body, dict) or set(body) - allowed:
        raise ValueError('Registro de resultados inválido.')
    values = body.get('metrics')
    if not isinstance(values, dict) or set(values) - set(METRICS) or not any(v is not None for v in values.values()):
        raise ValueError('Informe pelo menos uma métrica conhecida.')
    metrics = {key: None if values.get(key) is None else number(values[key],
               maximum=100 if key == 'stayed_pct' else None, integer=key in COUNTS) for key in METRICS}
    row = {'id': uuid.uuid4().hex, 'recorded_at': time.time(),
           'window_hours': number(body.get('window_hours'), 87600, positive=True),
           'duration_seconds': number(body.get('duration_seconds'), 86400, positive=True),
           'source': text(body.get('source'), 300, True), 'group': text(body.get('group'), 200, True),
           'notes': text(body.get('notes', ''), 2000), 'metrics': metrics}
    # Different denominators answer different questions. Never divide by zero.
    row['ratios'] = {f'likes_per_{key}_pct': round(100 * metrics['likes'] / metrics[key], 2)
                     if metrics['likes'] is not None and metrics[key] else None
                     for key in ('views', 'engaged_views')}
    with store.LOCK:
        project = store.get(cid, pid)
        data = read(cid, pid)
        if len(data['observations']) >= 200:
            raise ValueError('O projeto já tem 200 observações; preserve o histórico antes de continuar.')
        row.update(platform=project['platform'], theme=project['theme'],
                   revision=project['revision'], script_fingerprint=project.get('script_fingerprint'),
                   experiment=copy.deepcopy(data['experiments'][-1] if data['experiments'] else None))
        data['observations'].append(row)
        write(cid, pid, data)
    return row


def report(cid, pid):
    data = read(cid, pid)
    data['comparisons'] = []
    data['trend'] = {}
    if not data['observations']:
        return data
    latest = data['observations'][-1]
    # One observation per other video, at the same age, platform and editorial group.
    for path in sorted((store.channel_dir(cid) / 'projects').glob('*/performance.json')):
        if path.parent.name == pid:
            continue
        other = store.get(cid, path.parent.name)
        for row in reversed(read(cid, other['id'])['observations']):
            if all(row[k] == latest[k] for k in ('window_hours', 'platform', 'group')):
                data['comparisons'].append({'project': other['id'], 'theme': other['theme'],
                    'observation': row, 'delta': {k: latest['metrics'][k] - row['metrics'][k]
                        if latest['metrics'][k] is not None and row['metrics'][k] is not None else None for k in METRICS}})
                break
    rows = [v['observation'] for v in data['comparisons']]
    for key in METRICS:
        available = [r['metrics'][key] for r in rows if r['metrics'][key] is not None]
        data['trend'][key] = {'n': len(available), 'median': statistics.median(available) if available else None}
    data['caution'] = 'Comparação descritiva: não demonstra causa nem prevê alcance. Confira tema, público, duração e tráfego. Percentuais variam em pontos percentuais.'
    if latest.get('experiment'):
        data['suggestion'] = {'text': 'Continuar testando a hipótese: ' + latest['experiment']['hypothesis'][:1200] +
            '. Tratar como experiência, sem assumir efeito comprovado sobre o alcance.',
            'observation_ids': [latest['id']]}
    return data


def confirm(cid, pid, body):
    if not isinstance(body, dict) or body.get('confirm') is not True:
        raise ValueError('Confirme explicitamente para salvar a preferência do canal.')
    value = text(body.get('text'), 1500, True)
    ids = body.get('observation_ids')
    with store.LOCK:
        data = read(cid, pid)
        if not isinstance(ids, list) or not ids or any(not isinstance(i, str) or i not in {r['id'] for r in data['observations']} for i in ids):
            raise ValueError('Associe o aprendizado às observações deste projeto.')
        prefs = store.memory(cid).get('preferences', [])
        preference = {'key': 'Aprendizado editorial', 'value': value, 'status': 'confirmed',
                      'source': 'performance:' + pid + ':' + ','.join(ids)}
        store.save_memory(cid, {'preferences': prefs + [preference]})
        data['learnings'].append({'text': value, 'observation_ids': ids, 'at': time.time()})
        write(cid, pid, data)
    return preference


def context(cid):
    """Bounded, observational context; never replaces research evidence or preferences."""
    rows = []
    paths = sorted((store.channel_dir(cid) / 'projects').glob('*/performance.json'),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:8]
    for path in paths:
        data = read(cid, path.parent.name)
        if data['observations']:
            row = data['observations'][-1]
            rows.append({k: row[k] for k in ('id', 'theme', 'platform', 'window_hours', 'duration_seconds', 'group', 'metrics', 'experiment')})
    return {'observations': rows, 'rule': 'Dados descritivos, não causais. Gerar hipóteses; nunca alterar preferências automaticamente nem usar como fonte factual.'}
