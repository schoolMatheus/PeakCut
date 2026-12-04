"""Creation APIs in local and multi-account modes; no external calls."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-capi-'), DATABASE_URL='', PEAKCUT_FETCH_MODEL='0', PEAKCUT_UPDATE_CHECK='0')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import server, config, auth, ctx, creation, creation_store as store


def channel_profile():
    return {'step': 3, 'niche': 'Science', 'niche_confirmed': True, 'audience': 'Curious viewers',
            'reference_channels': ['https://www.youtube.com/@example'], 'reference_notes': 'Clear explanations',
            'voice_direction': 'Clear and natural.', 'script_style': 'Question and explanation.',
            'editing_style': 'Readable graphics and footage.'}


class CreationAPI(unittest.TestCase):
    def test_meme_upload_binds_only_video_to_the_requested_project(self):
        from studio import creation_render
        with patch.object(config,'ACCOUNTS',False),patch.object(creation,'enqueue'),TestClient(server.app,base_url='http://localhost') as client:
            headers={'Origin':'http://localhost'}
            cid=client.post('/api/creators',json={'name':'Meme handoff'},headers=headers).json()['id']
            client.put('/api/creation/profile/'+cid,json={'profile':channel_profile(),'complete':True},headers=headers)
            response=client.post('/api/creation/projects',json={'creator':cid,'theme':'Meme'},headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            pid=response.json()['id'];base=f'/api/creation/projects/{cid}/{pid}'
            with ctx.as_user(auth.local_user().id):
                p=store.get(cid,pid);p.update(stage=3,status='pending',meme_request={'scene_id':'CENA-002','excerpt':'Será?','emotion':'Doubt','context':'Uncertain claim'})
                store.save(p)
            bad=client.post(base+'/assets',data={'purpose':'meme'},files={'file':('still.png',b'not-a-video','image/png')},headers=headers)
            self.assertEqual(bad.status_code,400)
            with patch.object(creation_render,'validate_asset'),patch.object(creation_render,'audio_duration',return_value=2):
                good=client.post(base+'/assets',data={'purpose':'meme'},files={'file':('reaction.mp4',b'test-video','video/mp4')},headers=headers)
            self.assertEqual(good.status_code,200,good.text)
            with ctx.as_user(auth.local_user().id):
                p=store.get(cid,pid)
                self.assertEqual(p['meme_asset'],good.json()['id'])
                self.assertEqual(p['status'],'pending')
                self.assertEqual(p['meme_request']['scene_id'],'CENA-002')

    def test_caption_review_actions_save_appearance_and_queue_correction(self):
        with patch.object(config,'ACCOUNTS',False),patch.object(creation,'enqueue'), \
             patch.object(creation.jobs,'submit_user') as submit,TestClient(server.app,base_url='http://localhost') as client:
            headers={'Origin':'http://localhost'}
            cid=client.post('/api/creators',json={'name':'Caption review'},headers=headers).json()['id']
            saved=client.put('/api/creation/profile/'+cid,json={'profile':channel_profile(),'complete':True},headers=headers)
            self.assertEqual(saved.status_code,200,saved.text)
            initial_appearance={'ink':'#ffffff','accent':'#ff0000','outline':'#000000','size':120,'y':.6}
            response=client.post('/api/creation/projects',json={'creator':cid,'theme':'Caption review','caption_appearance':initial_appearance},headers=headers)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['caption_appearance'],initial_appearance)
            pid=response.json()['id'];base=f'/api/creation/projects/{cid}/{pid}'
            with ctx.as_user(auth.local_user().id):
                p=store.get(cid,pid);p.update(integrated={'scenes':[]},status='waiting_captions',stage=4,
                    script={'document':'Approved script'}, single_narration={'sha256':'approved-audio'},
                    narration_approval={'sha256':'approved-audio'})
                store.save(p)
            appearance={'ink':'#ffffff','accent':'#ff0000','outline':'#000000','size':120,'y':.6}
            bad=client.post(base+'/decision',json={'action':'preview_captions','style':'bounce','appearance':{**appearance,'y':2}},headers=headers)
            self.assertEqual(bad.status_code,400,bad.text)
            good=client.post(base+'/decision',json={'action':'preview_captions','style':'bounce','appearance':appearance},headers=headers)
            self.assertEqual(good.status_code,200,good.text)
            with ctx.as_user(auth.local_user().id):
                preserved=store.get(cid,pid)
                self.assertEqual(preserved['stage'],4)
                self.assertEqual(preserved['script'],{'document':'Approved script'})
                self.assertEqual(preserved['single_narration'],{'sha256':'approved-audio'})
                self.assertEqual(preserved['narration_approval'],{'sha256':'approved-audio'})
            self.assertEqual(client.get(base).json()['caption_appearance'],appearance)
            with ctx.as_user(auth.local_user().id):
                p=store.get(cid,pid);p.update(status='waiting_captions',captions_preview={'sha256':'caption-hash'})
                store.save(p)
            with patch.object(creation.previews,'caption_correction_input',return_value='Mova a caixa preta.'):
                queued=client.post(base+'/decision',json={'action':'correct_captions','style':'bounce','sha256':'caption-hash','text':'Mova a caixa preta.'},headers=headers)
            self.assertEqual(queued.status_code,200,queued.text)
            self.assertEqual(queued.json()['status'],'queued');submit.assert_called_once()
            with ctx.as_user(auth.local_user().id):
                p=store.get(cid,pid)
                self.assertEqual(p['pending_operation']['kind'],'caption_correction')
                self.assertEqual(p['pending_operation']['text'],'Mova a caixa preta.')
                creation._active.pop(creation.key(p),None)

    def test_narration_form_uses_existing_settings_without_changing_subscription(self):
        import subprocess
        result=subprocess.run(['node','tests/test_creation_settings_ui.js'],cwd=Path(__file__).resolve().parent.parent,
                              capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_local_create_confirm_niche_documents_and_settings(self):
        with patch.object(config, 'ACCOUNTS', False), patch.object(creation, 'enqueue') as enqueue, TestClient(server.app, base_url='http://localhost') as client:
            headers = {'Origin': str(client.base_url).rstrip('/')}
            c = client.post('/api/creators', json={'name': 'Local creation'}, headers=headers)
            self.assertEqual(c.status_code, 200, c.text)
            cid = c.json()['id']
            blocked=client.post('/api/creation/projects',json={'creator':cid,'theme':'Too early'},headers=headers)
            self.assertEqual(blocked.status_code,400,blocked.text)
            enqueue.assert_not_called()
            self.assertFalse(client.get('/api/creation/memory/'+cid).json()['creation_profile']['completed'])
            saved=client.put('/api/creation/profile/'+cid,json={'profile':channel_profile(),'complete':True},headers=headers)
            self.assertEqual(saved.status_code,200,saved.text)
            r = client.post('/api/creation/projects', json={'creator': cid, 'theme': 'A topic'}, headers=headers)
            self.assertEqual(r.status_code, 200, r.text)
            pid = r.json()['id']
            self.assertEqual(r.json()['aspect'], '9:16')
            base = f'/api/creation/projects/{cid}/{pid}'
            r = client.post(base + '/decision', json={'action': 'confirm_niche', 'niche': 'Science'}, headers=headers)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(client.get('/api/creation/memory/' + cid).json()['niche'], 'Science')
            self.assertEqual(client.get(base + '/files/not-found.txt').status_code, 404)
            r = client.put('/api/creation/settings', json={'voice': {'provider': 'openai', 'key': 'private-api-secret', 'voice': 'coral', 'model': 'tts-test'}}, headers=headers)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertNotIn('private-api-secret', r.text)
            self.assertTrue(client.get('/api/creation/settings').json()['voice']['has_key'])
            with patch.object(creation.ai, 'creation_voice_catalog', return_value={'models': [], 'voices': []}) as catalog:
                with patch.object(config, '_secret', return_value=''):
                    self.assertEqual(client.get('/api/creation/voice-catalog/elevenlabs').status_code, 200)
                catalog.assert_called_once_with('elevenlabs', '')
                self.assertEqual(client.get('/api/creation/voice-catalog/openai').status_code, 200)
                catalog.assert_called_with('openai', 'private-api-secret')
                self.assertEqual(client.get('/api/creation/voice-catalog/unknown').status_code, 400)
                self.assertEqual(client.get('/api/creation/settings').json()['voice']['provider'], 'openai')
            self.assertEqual(client.post(base + '/decision', json={'action': 'approve', 'revision': 0}, headers=headers).status_code, 400)
            with ctx.as_user(auth.local_user().id):
                project=store.get(cid,pid)
                project.update(status='waiting_references', sources=[{'id':'REF-001','url':'https://example.com/one'}],source_count=1)
                store.document(project,creation.R,'# Partial research')
                store.save(project)
            # A legacy source-count decision now schedules automatic review. It cannot grant evidence approval.
            accepted=client.post(base+'/decision',json={'action':'advance_references'},headers=headers)
            self.assertEqual(accepted.status_code,200,accepted.text)
            with ctx.as_user(auth.local_user().id):
                resumed = store.get(cid,pid)
                self.assertEqual(resumed['stage'], 1)
                with self.assertRaises(store.Pending): creation.require_research(resumed)
            with patch.object(server.load,'disk_full',return_value=True):
                cancelled=client.post(base+'/decision',json={'action':'cancel'},headers=headers)
            self.assertEqual(cancelled.status_code,200,cancelled.text)

    def test_anonymous_and_other_accounts_cannot_read_projects(self):
        with patch.object(config, 'ACCOUNTS', True), patch.object(creation, 'enqueue'), TestClient(server.app) as owner:
            headers = {'Origin': str(owner.base_url).rstrip('/')}
            signup = owner.post('/api/auth/signup', json={'email': 'creation-owner@example.com', 'password': 'testing-pass-123', 'name': 'Owner'}, headers=headers)
            self.assertEqual(signup.status_code, 200, signup.text)
            # Creation belongs to the authenticated account regardless of a forged user field.
            cid = owner.post('/api/creators', json={'name': 'Private channel'}, headers=headers).json()['id']
            saved=owner.put('/api/creation/profile/'+cid,json={'profile':channel_profile(),'complete':True},headers=headers)
            self.assertEqual(saved.status_code,200,saved.text)
            result = owner.post('/api/creation/projects', json={'creator': cid, 'theme': 'Private subject', 'user': 'another-user'}, headers=headers)
            self.assertEqual(result.status_code, 200, result.text)
            pid = result.json()['id']
            with TestClient(server.app) as stranger:
                self.assertEqual(stranger.get('/api/creation/projects').status_code, 401)
                stranger.post('/api/auth/signup', json={'email': 'creation-stranger@example.com', 'password': 'testing-pass-123', 'name': 'Stranger'}, headers=headers)
                self.assertEqual(stranger.get(f'/api/creation/projects/{cid}/{pid}').status_code, 404)
                self.assertEqual(stranger.get('/api/creation/memory/' + cid).status_code, 404)
                self.assertEqual(stranger.put('/api/creation/profile/'+cid,json={'profile':channel_profile(),'complete':True},headers=headers).status_code,404)


if __name__ == '__main__':
    unittest.main(verbosity=2)
