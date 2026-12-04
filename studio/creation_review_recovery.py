"""Recover from a saved review without blindly rendering the same edit again."""
import copy
import difflib
from . import creation_store as store


def findings(report):
    return list(dict.fromkeys(str(issue) for part in report.get('parts',[]) for issue in part.get('issues',[])))


def fix_spelling(project):
    from .creation_captions import _key
    changed=False
    for scene in (project.get('caption_timeline') or {}).get('scenes',[]):
        words=copy.deepcopy(scene.get('caption_words') or [])
        script=scene.get('caption','').split()
        alignment=scene.get('caption_alignment') or {}
        if not words or not alignment.get('source_words_sha256'):continue
        matcher=difflib.SequenceMatcher(None,[_key(w['w']) for w in words],[_key(w) for w in script],autojunk=False)
        edits=False
        for kind,a,b,c,d in matcher.get_opcodes():
            if kind=='replace' and b-a==d-c and b-a<=2:
                for i,written in zip(range(a,b),script[c:d]):
                    words[i]['w']=written;edits=True
        if edits:
            project.setdefault('caption_overrides',{})[scene['id']]={'audio_sha256':alignment['audio_sha256'],
                'source_words_sha256':alignment['source_words_sha256'],'words':words}
            changed=True
    return changed


def render_inputs(project):
    fields=('id','media','media_id','start','duration','fit','focus_x','focus_y','motion','transition',
            'transition_duration','text','text_x','text_y','template_id','overlays','original_volume')
    timeline=project['integrated']
    return {'scenes':[{k:s.get(k) for k in fields} for s in timeline.get('scenes',[])],
            'tracks':timeline.get('tracks',[]),'caption_overrides':project.get('caption_overrides',{})}


def recover(project):
    from . import creation
    report=project.get('failed_pilot_review')
    if not report:return False
    before=copy.deepcopy(render_inputs(project))
    creation.announce(project,'Aplicando as pendências do relatório salvo antes de remontar o piloto.')
    fix_spelling(project)
    creation.repair_render(project,{'code':'saved_audiovisual_review','review':report})
    if before==render_inputs(project):
        raise store.Pending('A correção não produziu mudanças aplicáveis. O piloto não foi renderizado novamente. Confira as pendências abaixo e envie ajustes específicos; cenas e narração foram preservadas.')
    project.pop('failed_pilot_review',None)
    store.save(project)
    return True
