"""Project deletion is permanent, confirmed, private and limited to idle projects."""
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-project-delete-'), DATABASE_URL='', PEAKCUT_FETCH_MODEL='0', PEAKCUT_UPDATE_CHECK='0')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import server, config, auth, ctx, creators, creation, creation_store as store


class ProjectDeletion(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.accounts = patch.object(config, 'ACCOUNTS', False); self.accounts.start()
        self.client = TestClient(server.app, base_url='http://localhost'); self.client.__enter__()
        self.headers = {'Origin': 'http://localhost'}
        self.uid = auth.local_user().id
        with ctx.as_user(self.uid):
            self.cid = creators.create({'name': 'Deletion tests'})['id']
            self.p = store.create(self.cid, {'theme': 'Delete only this project'})
            self.keep = store.create(self.cid, {'theme': 'Keep this project'})
            self.root = store.folder(self.p)
            self.keep_root = store.folder(self.keep)
            self.memory = store.channel_dir(self.cid) / 'memory.json'
            self.memory.write_text('{"niche":"Keep channel memory"}', encoding='utf8')
            for filename in ('renders/final.mp4', 'audio/narration.wav', 'sources/original.txt', 'documents/old/r0001.md'):
                target = store.artifact(self.p, filename); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(b'private test artifact')
        self.url = f'/api/creation/projects/{self.cid}/{self.p["id"]}'

    def tearDown(self):
        self.client.__exit__(None, None, None); self.accounts.stop()

    def delete(self, **kwargs):
        return self.client.request('DELETE', self.url, headers=self.headers, json={'confirm': self.p['id']}, **kwargs)

    def test_confirmation_interface(self):
        result = subprocess.run(['node', 'tests/test_creation_delete_ui.js'], cwd=Path(__file__).resolve().parent.parent,
                                capture_output=True, text=True, encoding='utf8', timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_confirmation_is_required_and_all_project_files_are_permanently_removed(self):
        before = ctx.version(self.uid)
        self.assertEqual(self.client.request('DELETE', self.url, headers=self.headers, json={}).status_code, 400)
        self.assertTrue(self.root.is_dir())
        result = self.delete()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(self.root.exists())
        self.assertTrue(self.keep_root.is_dir())
        self.assertIn('Keep channel memory', self.memory.read_text(encoding='utf8'))
        self.assertGreater(ctx.version(self.uid), before)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(self.url+'/files/renders/final.mp4').status_code, 404)
        self.assertNotIn(self.p['id'], [p['id'] for p in self.client.get('/api/creation/projects').json()])
        self.assertEqual(self.delete().status_code, 404)

    def test_worker_and_queued_status_block_deletion(self):
        with ctx.as_user(self.uid):
            key = creation.key(self.p)
        creation._active[key] = threading.Event()
        try:
            self.assertEqual(self.delete().status_code, 409)
            self.assertTrue(self.root.exists())
        finally:
            creation._active.pop(key, None)
        for status in ('queued', 'running', 'cancelling'):
            with ctx.as_user(self.uid):
                self.p['status'] = status; store.save(self.p)
            self.assertEqual(self.delete().status_code, 409)
            self.assertTrue(self.root.exists())

    def test_other_accounts_and_cross_site_requests_cannot_delete(self):
        self.assertEqual(self.client.request('DELETE', self.url, headers={'Origin': 'https://outside.example'}, json={'confirm': self.p['id']}).status_code, 403)
        with patch.object(config, 'ACCOUNTS', True), TestClient(server.app, base_url='http://localhost') as stranger:
            self.assertEqual(stranger.request('DELETE', self.url, headers=self.headers, json={'confirm': self.p['id']}).status_code, 401)
            stranger.post('/api/auth/signup', headers=self.headers, json={'email': 'project-delete-stranger@example.com', 'password': 'testing-pass-123', 'name': 'Stranger'})
            self.assertEqual(stranger.request('DELETE', self.url, headers=self.headers, json={'confirm': self.p['id'], 'user': self.uid}).status_code, 404)
        self.assertTrue(self.root.is_dir())

    def test_delete_remains_available_when_disk_is_full(self):
        with patch.object(server.load, 'disk_full', return_value=True):
            result = self.delete()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(self.root.exists())

    def test_delete_rejects_a_folder_outside_this_project(self):
        with patch.object(store, 'folder', return_value=self.keep_root):
            result = self.delete()
        self.assertEqual(result.status_code, 400, result.text)
        self.assertTrue(self.root.is_dir()); self.assertTrue(self.keep_root.is_dir())

    def test_stale_writes_cannot_recreate_a_deleted_project(self):
        self.assertEqual(self.delete().status_code, 200)
        with ctx.as_user(self.uid):
            with self.assertRaises(FileNotFoundError): creation.cancel(self.p)
            with self.assertRaises(FileNotFoundError): store.document(self.p, creation.R, '# Stale response')
        self.assertFalse(self.root.exists())

    def test_favorite_voice_keeps_its_recipe_without_a_deleted_sample(self):
        favorite = {'name': 'Keep my voice', 'provider': 'openai', 'model': 'tts-1', 'voice': 'alloy',
                    'sample': {'creator': self.cid, 'project': self.p['id'], 'audio': 'audio/narration.wav', 'sha256': 'old-sample'}}
        with ctx.as_user(self.uid):
            store.save_memory(self.cid, {'voices': [favorite]})
        self.assertEqual(self.delete().status_code, 200)
        with ctx.as_user(self.uid):
            memory = store.memory(self.cid)
            self.assertEqual(memory['voices'][0]['voice'], 'alloy')
            self.assertNotIn('sample', memory['voices'][0])
            store.save_memory(self.cid, {'voices': memory['voices'] + [{'name': 'Another voice', 'provider': 'openai', 'model': 'tts-1', 'voice': 'echo'}]})

    def test_full_disk_is_freed_before_favorite_metadata_is_written(self):
        favorite = {'name': 'Keep voice', 'provider': 'openai', 'model': 'tts-1', 'voice': 'alloy',
                    'sample': {'creator': self.cid, 'project': self.p['id'], 'audio': 'audio/narration.wav', 'sha256': 'sample'}}
        with ctx.as_user(self.uid): store.save_memory(self.cid, {'voices': [favorite]})
        atomic = store.atomic
        def no_space(path, value):
            if Path(path).name == 'memory.json' and self.root.exists(): raise OSError('No space left')
            return atomic(path, value)
        with patch.object(store, 'atomic', side_effect=no_space): result = self.delete()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(self.root.exists())

    def test_failed_sample_cleanup_does_not_block_later_favorite_saves(self):
        favorite = {'name': 'Keep voice', 'provider': 'openai', 'model': 'tts-1', 'voice': 'alloy',
                    'sample': {'creator': self.cid, 'project': self.p['id'], 'audio': 'audio/narration.wav', 'sha256': 'sample'}}
        with ctx.as_user(self.uid): store.save_memory(self.cid, {'voices': [favorite]})
        with patch.object(store, 'atomic', side_effect=OSError('No space left')):
            result = self.delete()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertFalse(self.root.exists())
        with ctx.as_user(self.uid):
            voices = store.memory(self.cid)['voices']
            saved = store.save_memory(self.cid, {'voices': voices})
            self.assertNotIn('sample', saved['voices'][0])
            self.assertEqual(saved['voices'][0]['voice'], 'alloy')

    def test_partial_file_failure_remains_visible_and_can_be_retried(self):
        import shutil
        def locked(path):
            (Path(path)/'project.json').unlink()
            raise PermissionError('A file is open')
        with patch.object(shutil, 'rmtree', side_effect=locked):
            result = self.delete()
        self.assertEqual(result.status_code, 409, result.text)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.delete().status_code, 200)
        self.assertFalse(self.root.exists())


if __name__ == '__main__': unittest.main(verbosity=2)
