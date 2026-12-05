"""Observable, bounded progress for selecting and downloading scene media."""
import time
from . import creation_store as store,ctx


def update(project, phase, **values):
    state=project.setdefault('media_progress',{})
    state.update(values,phase=phase,updated=time.time())
    catalog={a['id']:a for a in project.get('media_catalog',[])}
    state['ready']=sum(bool(catalog.get(s.get('media_id'),{}).get('path')) and store.artifact(project,catalog[s['media_id']]['path']).is_file() for s in project.get('integrated',{}).get('scenes',[]))
    state['total']=len(project.get('integrated',{}).get('scenes',[]))
    store.save(project)


def download_callback(project):
    last=[0.0]
    def report(event):
        now=time.monotonic()
        if now-last[0]<1 and event.get('status')!='finished':return
        last[0]=now
        update(project,'preparing' if event.get('status')=='finished' else 'downloading',
               downloaded_bytes=max(0,int(event.get('downloaded_bytes') or 0)),
               total_bytes=event.get('total_bytes'),
               speed=event.get('speed'),eta=event.get('eta'))
    return ctx.bind(report)
