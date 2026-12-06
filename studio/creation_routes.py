"""Authenticated creation endpoints; file paths and ownership stay on the server."""
import json
from pathlib import Path
import re
import uuid

from fastapi import APIRouter, Body, File, HTTPException, UploadFile, Form
from fastapi.responses import FileResponse

from . import ai, config, ctx, creation
from . import creation_store as store
from . import creation_profile as profile
from . import creation_performance as performance


def install(app, quota, throttle):
    router = APIRouter(prefix='/api/creation')

    def guarded(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except FileNotFoundError:
            raise HTTPException(404, 'Projeto, canal ou arquivo não encontrado.') from None
        except (ValueError, ai.AIError) as error:
            raise HTTPException(400, creation._redact(str(error))) from None

    def mutate():
        quota()
        throttle('creation:' + ctx.uid(), 40, 60)

    @router.get('/settings')
    def settings():
        return store.settings(public=True)

    @router.get('/capabilities')
    def capabilities():
        return creation.movie.capabilities()

    @router.put('/settings')
    def settings_save(body: dict = Body(...)):
        mutate()
        return guarded(store.save_settings, body)

    @router.get('/voices')
    def voices():
        throttle('creation-voices:' + ctx.uid(), 20, 60)
        return guarded(ai.creation_voices, store.settings()['voice'])

    @router.get('/voice-catalog/{provider}')
    def voice_catalog(provider: str):
        throttle('creation-voices:' + ctx.uid(), 30, 60)
        key = guarded(store.narration_key, provider, store.settings()['voice'])
        return guarded(ai.creation_voice_catalog, provider, key)

    @router.post('/voice-sample')
    def voice_sample(body: dict = Body(...)):
        mutate()
        text = str(body.get('text') or 'Esta é uma amostra de narração sintetizada para o seu vídeo.')
        if len(text) > 500:
            raise HTTPException(400, 'A amostra aceita até 500 caracteres.')
        ident = uuid.uuid4().hex
        output = config.user_dir(ctx.uid()) / 'creation-samples' / (ident + '.mp3')
        guarded(ai.creation_speech, store.settings()['voice'], text,
                store.settings()['voice'].get('direction', ''), output)
        ctx.bump()
        return {'url': '/api/creation/voice-sample/' + ident, 'synthetic': True}

    @router.get('/voice-sample/{ident}')
    def sample_file(ident: str):
        if not re.fullmatch(r'[a-f0-9]{32}', ident):
            raise HTTPException(404)
        path = config.user_dir(ctx.uid()) / 'creation-samples' / (ident + '.mp3')
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type='audio/mpeg', headers={'Cache-Control': 'private, no-store'})

    @router.get('/memory/{cid}')
    def memory(cid: str):
        from . import creation_learning
        guarded(creation_learning.recover, cid)
        return guarded(store.memory, cid)

    @router.put('/memory/{cid}')
    def memory_save(cid: str, body: dict = Body(...)):
        mutate()
        return guarded(store.save_memory, cid, body)

    @router.get('/projects')
    def projects(creator: str = ''):
        return guarded(store.list_projects, creator or None)

    @router.put('/profile/{cid}')
    def profile_save(cid: str, body: dict = Body(...)):
        mutate()
        return guarded(profile.save, cid, body.get('profile'), complete=body.get('complete', False))

    @router.post('/profile/{cid}/suggest-niche')
    def profile_niche(cid: str):
        mutate()
        return guarded(profile.suggest_niche, cid)

    @router.post('/profile/{cid}/suggest-voice')
    def profile_voice(cid: str, body: dict = Body(...)):
        mutate()
        return guarded(profile.suggest_voice, cid, body.get('profile'))

    @router.post('/profile/{cid}/sample')
    def profile_sample(cid: str, body: dict = Body(...)):
        mutate()
        ident = uuid.uuid4().hex
        output = config.user_dir(ctx.uid()) / 'creation-samples' / (ident + '.mp3')
        result = guarded(profile.sample, cid, body.get('profile'), output)
        return {'url': '/api/creation/voice-sample/' + ident, 'synthetic': True, 'voice': result['voice']}

    @router.post('/projects')
    def project_new(body: dict = Body(...)):
        mutate()
        cid = str(body.get('creator') or '')
        guarded(profile.require_complete, cid)
        project = guarded(store.create, cid, body)
        # Niche confirmation is never inferred from the user's theme.
        guarded(creation.enqueue, cid, project['id'], niche=not project['memory'].get('confirmed'))
        return store.public(project)

    @router.get('/projects/{cid}/{pid}')
    def project_get(cid: str, pid: str):
        return store.public(guarded(store.get, cid, pid))

    @router.get('/projects/{cid}/{pid}/performance')
    def project_performance(cid: str, pid: str):
        return guarded(performance.report, cid, pid)

    @router.post('/projects/{cid}/{pid}/performance/{operation}')
    def performance_save(cid: str, pid: str, operation: str, body: dict = Body(...)):
        mutate()
        actions = {'experiment': performance.experiment, 'observe': performance.observe, 'confirm': performance.confirm}
        if operation not in actions:
            raise HTTPException(400, 'Operação de resultados inválida.')
        return guarded(actions[operation], cid, pid, body)

    @router.delete('/projects/{cid}/{pid}')
    def project_delete(cid: str, pid: str, body: dict = Body(...)):
        # Deleting must remain possible when storage is full.
        throttle('creation-delete:' + ctx.uid(), 40, 60)
        with store.LOCK:
            project = guarded(store.get, cid, pid)
            if creation.key(project) in creation._active or project['status'] in (*store.BUSY, 'cancelling'):
                raise HTTPException(409, 'Interrompa a produção e aguarde o projeto parar antes de excluir.')
            try:
                guarded(store.delete_project, project, body.get('confirm'))
            except OSError:
                raise HTTPException(409, 'Não foi possível excluir todos os arquivos. Alguns podem já ter sido apagados. Feche os arquivos abertos e tente excluir novamente.') from None
        return {'ok': True}

    @router.get('/projects/{cid}/{pid}/media')
    def project_media(cid: str, pid: str):
        return guarded(store.get, cid, pid).get('media_catalog', [])

    @router.get('/projects/{cid}/{pid}/bundle')
    def project_bundle(cid: str, pid: str):
        with store.LOCK:
            import zipfile
            project = guarded(store.get, cid, pid)
            if creation.key(project) in creation._active:
                raise HTTPException(409, 'Aguarde a operação atual antes de baixar o projeto completo.')
            root = store.folder(project).resolve()
            archive = root / 'exports' / 'project.zip'
            archive.parent.mkdir(exist_ok=True)
            temporary = archive.with_name(uuid.uuid4().hex + '.tmp')
            try:
                with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_STORED) as output:
                    for path in root.rglob('*'):
                        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root) and not ({'exports', '.render-cache'} & set(path.relative_to(root).parts)) and path.suffix not in ('.tmp', '.part', '.pending'):
                            output.write(path, str(path.relative_to(root)))
                temporary.replace(archive)
            finally:
                temporary.unlink(missing_ok=True)
            return FileResponse(archive, media_type='application/zip', filename='peakcut-' + pid + '.zip',
                                headers={'Cache-Control': 'private, no-store'})

    @router.post('/projects/{cid}/{pid}/decision')
    def decision(cid: str, pid: str, body: dict = Body(...)):
        with store.LOCK:
            project = guarded(store.get, cid, pid)
            action = body.get('action')
            if action == 'cancel':
                return guarded(creation.cancel, project, reason=body.get('reason',''))
            mutate()
            if creation.key(project) in creation._active:
                raise HTTPException(409, 'O projeto está em execução. Aguarde ou interrompa antes de alterar.')
            if action in ('confirm_niche', 'advance_references', 'deepen_research', 'restart', 'approve', 'approve_narration', 'retry_narration', 'select_voice', 'preview_captions', 'approve_captions') and project.get('pending_operation'):
                project['history'].append({'action': 'replace_pending_request', 'request': project.pop('pending_operation')})
            if action == 'confirm_niche':
                guarded(creation.confirm_niche, cid, body.get('niche', ''))
                if project['stage'] == 1:
                    project['memory'] = store.memory_snapshot(cid)
                project.update(status='ready', message='Nicho confirmado. Pronto para pesquisar.')
                store.save(project)
            elif action == 'niche':
                return guarded(creation.enqueue, cid, pid, niche=True)
            elif action in ('advance_references', 'deepen_research'):
                if project['status'] != 'waiting_references':
                    raise HTTPException(400, 'Não há uma decisão de referências pendente.')
                project['history'].append({'action': action, 'source_count': project.get('source_count', 0)})
                # Old clients resume automatic review; source counts no longer grant approval.
                project.update(stage=1, status='ready')
                store.save(project)
            elif action == 'feedback':
                return guarded(creation.queue_feedback, project, body.get('text', ''), remember=body.get('remember') is True)
            elif action == 'correct_captions':
                return guarded(creation.queue_caption_correction, project, body.get('text', ''), body.get('sha256'), body.get('style'))
            elif action == 'approve_narration':
                guarded(creation.previews.approve_narration, project, body.get('sha256'),
                        save_favorite=body.get('save_favorite') is True, name=body.get('name', ''))
            elif action in ('retry_narration', 'select_voice'):
                guarded(creation.previews.select_voice, project, body.get('voice_config'))
            elif action == 'preview_captions':
                from .render import STYLES
                if body.get('style') not in STYLES:
                    raise HTTPException(400, 'Escolha um estilo de legenda disponível no PeakCut.')
                if not project.get('integrated'):
                    raise HTTPException(400, 'Gere e revise a narração antes da prévia das legendas.')
                from .creation_timeline import CaptionAppearance
                appearance = body.get('appearance', project.get('caption_appearance'))
                if appearance is not None:
                    appearance = guarded(CaptionAppearance.model_validate, appearance).model_dump()
                creation.invalidate(project, 4)
                project.update(caption_style=body['style'], caption_appearance=appearance, review_captions=True, stage=4, status='ready')
                store.save(project)
            elif action == 'approve_captions':
                guarded(creation.previews.approve_captions, project, body.get('sha256'))
            elif action == 'approve':
                if type(body.get('revision')) is not int:
                    raise HTTPException(400, 'Informe a versão exata do piloto.')
                guarded(creation.approve, project, body['revision'])
            elif action == 'restart':
                stage = body.get('stage')
                if type(stage) is not int or stage not in range(1, 6):
                    raise HTTPException(400, 'Escolha uma etapa entre 1 e 5.')
                if stage == 5:
                    raise HTTPException(400, 'A exportação final exige a aprovação da versão atual do piloto.')
                if stage <= 3:
                    project.pop('narration', None)
                creation.invalidate(project, stage)
                project.update(stage=stage, status='ready')
                store.save(project)
            elif action != 'run':
                raise HTTPException(400, 'Decisão desconhecida.')
            return guarded(creation.enqueue, cid, pid)

    @router.post('/projects/{cid}/{pid}/assets')
    def asset_upload(cid: str, pid: str, file: UploadFile = File(...), purpose: str = Form('')):
        with store.LOCK:
            mutate()
            project = guarded(store.get, cid, pid)
            if creation.key(project) in creation._active:
                raise HTTPException(409, 'Interrompa a execução antes de adicionar uma mídia.')
            suffix = Path(file.filename or '').suffix.lower()
            if suffix not in ('.jpg', '.jpeg', '.png', '.webp', '.mp4', '.webm', '.mov', '.mp3', '.wav', '.ogg', '.flac'):
                raise HTTPException(400, 'Envie uma imagem, vídeo ou áudio em formato compatível.')
            if purpose == 'meme' and (not project.get('meme_request') or suffix not in ('.mp4', '.webm', '.mov')):
                raise HTTPException(400, 'Envie um vídeo MP4, WEBM ou MOV para o meme solicitado.')
            relative = 'assets/uploads/' + uuid.uuid4().hex + suffix
            path = store.artifact(project, relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            total = 0
            try:
                with path.open('wb') as output:
                    for chunk in iter(lambda: file.file.read(1024 * 1024), b''):
                        total += len(chunk)
                        if total > min(config.MAX_UPLOAD_MB, 100) * 1024 * 1024:
                            raise ValueError('A mídia excede o limite de 100 MB ou o limite do servidor.')
                        output.write(chunk)
                if suffix in ('.jpg', '.jpeg', '.png', '.webp'):
                    from PIL import Image
                    with Image.open(path) as image:
                        image.verify()
                    kind = 'image'
                else:
                    from . import creation_render
                    creation_render.validate_asset(path)
                    creation_render.audio_duration(path)
                    kind = 'video' if suffix in ('.mp4', '.webm', '.mov') else 'audio'
            except Exception:
                path.unlink(missing_ok=True)
                raise HTTPException(400, 'A mídia está inválida ou excede o tamanho permitido.') from None
            creation._register_media(project, [{'url': 'upload://' + path.stem, 'source': 'user',
                 'description': str(file.filename or '')[:160], 'kind': kind, 'usage': 'provided_by_user', 'path': relative}])
            if purpose == 'meme':
                project['meme_asset'] = project['media_catalog'][-1]['id']
                project['message'] = 'Meme recebido. Clique em Retomar etapa para continuar.'
            store.save(project)
            return project['media_catalog'][-1]

    @router.get('/projects/{cid}/{pid}/files/{name:path}')
    def project_file(cid: str, pid: str, name: str, download: int = 0):
        project = guarded(store.get, cid, pid)
        path = guarded(store.artifact, project, name)
        if not path.is_file():
            raise HTTPException(404)
        # Files are downloaded/rendered as data, never executable HTML from an external page.
        types = {'.mp4': 'video/mp4', '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.srt': 'text/plain',
                 '.md': 'text/plain', '.json': 'application/json', '.txt': 'text/plain',
                 '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
        return FileResponse(path, media_type=types.get(path.suffix, 'application/octet-stream'),
                            filename=path.name if download else None,
                            headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})

    app.include_router(router)
