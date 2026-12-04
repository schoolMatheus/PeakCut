"""Required moving footage and the human meme handoff for new creations."""
from . import creation_store as store
POLICY = 'context_video_v1'
ROLES = ('context', 'gameplay', 'creator', 'meme')


def active(project):
    return project.get('editorial_policy') == POLICY


def meme_pending(project):
    return active(project) and bool(project.get('meme_request')) and not project.get('meme_asset')


def plan(project, result):
    if not active(project):
        return
    scenes = result['scenes']
    for scene in scenes:
        if scene.get('footage_role') not in ROLES or not str(scene.get('context_reason', '')).strip():
            raise store.Pending('O roteiro precisa explicar a conexão de cada clipe com a fala e indicar contexto, gameplay, criador ou meme. Retome o roteiro.')
    request = result.get('meme_request') or {}
    target = next((s for s in scenes if s['id'] == request.get('scene_id') and s['footage_role'] == 'meme'), None)
    if not target or target['duration'] > 3 or any(not str(request.get(k, '')).strip() for k in ('excerpt', 'emotion', 'context')):
        raise store.Pending('O roteiro precisa reservar uma cena curta de até 3 segundos para o meme, com fala, emoção e contexto. Retome o roteiro.')
    project['meme_request'] = {k: request[k] for k in ('scene_id', 'excerpt', 'emotion', 'context')}
    project.pop('meme_asset', None)


def coverage(project, canonical):
    if not active(project):
        return
    scenes = {s['id']: s for s in project['integrated']['scenes']}
    assets = {a['id']: a for a in canonical['assets']}
    intervals = []
    total = canonical['format']['durationInFrames']
    for track in canonical['tracks']:
        if track['type'] != 'video':
            continue
        for clip in track['clips']:
            scene = scenes.get(clip.get('sceneId'), {})
            role = scene.get('footage_role')
            asset = assets[clip['assetId']]
            if role not in ROLES or not scene.get('context_reason') or asset['kind'] != 'video':
                raise store.Pending('Esta montagem exige clipes de vídeo relacionados à fala. Envie uma mídia ao projeto ou refine a busca; imagens não substituem os clipes obrigatórios.')
            if clip['assetId']=='MEME-ASSET':
                continue
            if role == 'context':
                intervals.append((max(0, clip['startFrame']), min(total, clip['startFrame'] + clip['durationInFrames'])))
            if role == 'meme' and clip['durationInFrames'] > 3 * canonical['format'].get('fps',30):
                raise store.Pending('O meme excede 3 segundos na narração real. Ajuste somente o trecho de transição antes de continuar.')
    covered = 0
    end = 0
    for a, b in sorted(intervals):
        covered += max(0, b - max(a, end))
        end = max(end, b)
    project['footage_coverage'] = {'context_frames': covered, 'total_frames': total, 'ratio': covered / total if total else 0, 'minimum': .6}
    if covered < total * .6:
        raise store.Pending(f'Clipes de contextualização cobrem {covered / total:.0%} do vídeo; o mínimo é 60%. Gameplay de fundo e memes não contam nessa proporção. Ajuste as mídias das cenas e retome a montagem.')


def insert_meme(canonical, request):
    import copy
    if not request:
        return canonical
    result=copy.deepcopy(canonical)
    track=next(t for t in result['tracks'] if t['type']=='video')
    clip=next(c for c in track['clips'] if c.get('sceneId')==request['scene_id'])
    fps=result['format'].get('fps',30)
    start=clip['startFrame'];end=start+clip['durationInFrames']
    incoming=max([t['startFrame']+t['durationInFrames'] for t in result['transitions'] if t['toClipId']==clip['id']]+[start])
    outgoing=min([t['startFrame'] for t in result['transitions'] if t['fromClipId']==clip['id']]+[end])
    a=max(incoming+1,start+round(.5*fps));b=min(a+round(min(2,request.get('max_duration',2))*fps),outgoing-1)
    if b<=a or a<=start or b>=end:
        raise store.Pending('Não há espaço seguro para inserir o meme nesta cena sem alterar a narração.')
    result['assets'].append({'id':'MEME-ASSET','kind':'video','file':request['file']})
    before=copy.deepcopy(clip);before['durationInFrames']=a-start
    after=copy.deepcopy(clip);after.update(id=clip['id']+'-AFTER-MEME',startFrame=b,durationInFrames=end-b)
    after['sourceInSeconds']=clip.get('sourceInSeconds',0)+(b-start)/fps
    for transition in result['transitions']:
        if transition['fromClipId']==clip['id']:transition['fromClipId']=after['id']
    meme={'id':clip['id']+'-MEME','sceneId':clip['sceneId'],'assetId':'MEME-ASSET','startFrame':a,'durationInFrames':b-a,'sourceInSeconds':0,'fit':'contain','loop':True}
    index=track['clips'].index(clip);track['clips'][index:index+1]=[before,meme,after]
    return result
