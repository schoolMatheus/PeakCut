"""Narration settings keep each provider's credentials separate."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ['PEAKCUT_DATA'] = tempfile.mkdtemp(prefix='pc-gemini-settings-')
os.environ['DATABASE_URL'] = ''
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import config, ctx, creation_store as store


class GeminiSettings(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='pc-voice-settings-')
        self.addCleanup(self.directory.cleanup)
        self.enterContext(patch.object(config, 'USERS_DIR', Path(self.directory.name)))
        self.enterContext(patch.object(config, 'ACCOUNTS', False))
        variables = ('PEAKCUT_CREATION_GEMINI_KEY', 'PEAKCUT_CREATION_OPENAI_KEY',
                     'PEAKCUT_ELEVENLABS_KEY', 'PEAKCUT_SEARCH_KEY', 'PEAKCUT_REVIEW_KEY')
        self.enterContext(patch.dict(os.environ, {name + suffix: '' for name in variables for suffix in ('', '_FILE')}))
        self.enterContext(ctx.as_user('geminivoice'))
        config._kept.clear()
        self.addCleanup(config._kept.clear)

    def test_gemini_save_hides_key_and_empty_key_preserves_it(self):
        public = store.save_settings({'voice': {'provider': 'gemini', 'model': 'gemini-2.5-flash-preview-tts',
            'voice': 'Kore', 'key': 'gemini-test-secret'}})
        self.assertTrue(public['voice']['has_key'])
        self.assertNotIn('gemini-test-secret', json.dumps(public))
        store.save_settings({'voice': {'key': '', 'direction': 'Speak calmly'}})
        self.assertEqual(store.settings()['voice']['key'], 'gemini-test-secret')
        self.assertEqual(store.settings()['voice']['direction'], 'Speak calmly')

    def test_gemini_environment_key_is_never_copied_to_saved_settings(self):
        with patch.dict(os.environ, {'PEAKCUT_CREATION_GEMINI_KEY': 'gemini-env-secret',
                                    'PEAKCUT_ELEVENLABS_KEY': 'eleven-env-secret'}):
            store.save_settings({'voice': {'provider': 'gemini', 'model': 'gemini-2.5-flash-preview-tts', 'voice': 'Kore'}})
            store.save_settings({'voice': {'speed': 1.1}})
            self.assertEqual(store.settings()['voice']['key'], 'gemini-env-secret')
            persisted = store.read(config.user_dir(ctx.uid()) / 'creation-settings.json')
            self.assertEqual(persisted['voice']['key'], '')

    def test_gemini_file_key_is_only_used_in_local_mode(self):
        key_file = Path(self.directory.name) / 'test-key.txt'
        key_file.write_text('gemini-file-test-secret', encoding='utf-8')
        with patch.dict(os.environ, {'PEAKCUT_CREATION_GEMINI_KEY_FILE': str(key_file)}):
            store.save_settings({'voice': {'provider': 'gemini'}})
            self.assertEqual(store.settings()['voice']['key'], 'gemini-file-test-secret')
            with patch.object(config, 'ACCOUNTS', True):
                self.assertFalse(store.settings()['voice']['key'])

    def test_gemini_never_falls_back_to_another_providers_environment_key(self):
        with patch.dict(os.environ, {'PEAKCUT_ELEVENLABS_KEY': 'eleven-env-secret',
                                    'PEAKCUT_CREATION_OPENAI_KEY': 'openai-env-secret'}):
            store.save_settings({'voice': {'provider': 'gemini'}})
            self.assertFalse(store.settings(public=True)['voice']['has_key'])
            self.assertEqual(store.settings()['voice']['key'], '')

    def test_switching_providers_drops_the_previous_saved_key(self):
        store.save_settings({'voice': {'provider': 'openai', 'key': 'openai-test-secret'}})
        store.save_settings({'voice': {'provider': 'gemini', 'key': ''}})
        self.assertEqual(store.settings()['voice']['key'], '')
        store.save_settings({'voice': {'key': 'gemini-test-secret'}})
        store.save_settings({'voice': {'provider': 'elevenlabs'}})
        self.assertEqual(store.settings()['voice']['key'], '')


if __name__ == '__main__':
    unittest.main(verbosity=2)
