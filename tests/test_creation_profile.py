"""Channel setup is explicit, resumable, private, and inherited by new projects."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-profile-'), DATABASE_URL='')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import config, ctx, creators, creation_store as store
from studio import creation_profile as profile


def complete_profile():
    return {'step': 3, 'niche': 'Divulgação científica', 'niche_confirmed': True,
            'audience': 'Pessoas curiosas', 'reference_channels': ['https://www.youtube.com/@example'],
            'reference_notes': 'Explicações calmas e dicção clara.', 'voice_direction': 'Tom curioso, claro e natural.',
            'script_style': 'Gancho seguido de explicação e conclusão.', 'editing_style': 'Trechos reais e gráficos legíveis.',
            'caption_style': 'clean', 'default_duration': 45, 'review_narration': True, 'review_captions': True,
            'voice_config': {'provider': 'gemini', 'model': 'gemini-2.5-flash-preview-tts', 'voice': 'Kore', 'speed': 1}}


class Profile(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.scope = ctx.as_user('profiletests01'); self.scope.__enter__()
        self.cid = creators.create({'name': 'Profile test'})['id']

    def tearDown(self): self.scope.__exit__(None, None, None)

    def test_profile_interface_and_first_access_flow(self):
        import subprocess
        result=subprocess.run(['node','--test','tests/test_creation_profile_ui.js','tests/test_creation_first_access_ui.js'],
                              cwd=Path(__file__).resolve().parent.parent,capture_output=True,text=True,encoding='utf-8',timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_first_access_and_draft_resume_do_not_silently_complete_setup(self):
        self.assertFalse(store.memory(self.cid)['creation_profile']['completed'])
        saved = profile.save(self.cid, {'niche': 'Science', 'step': 2}, complete=False)
        self.assertEqual(saved['creation_profile']['step'], 2)
        self.assertFalse(saved['creation_profile']['completed'])
        with self.assertRaises(ValueError): profile.require_complete(self.cid)

    def test_completion_requires_user_information_and_confirmation(self):
        for key, value in [('reference_channels', []), ('reference_notes', ''), ('voice_direction', ''), ('audience', ''), ('niche_confirmed', False)]:
            draft = complete_profile(); draft[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): profile.save(self.cid, draft, complete=True)
        self.assertFalse(store.memory(self.cid)['creation_profile']['completed'])

    def test_channel_defaults_include_full_voice_recipe_but_never_a_key(self):
        recipe = complete_profile()
        profile.save(self.cid, recipe, complete=True)
        store.save_settings({'voice': {**recipe['voice_config'], 'key': 'private-profile-test'}})
        p = store.create(self.cid, {'theme': 'Light'})
        self.assertEqual(p['duration'], 45)
        self.assertEqual(p['caption_style'], 'clean')
        self.assertEqual(p['voice_config']['voice'], 'Kore')
        self.assertIn(recipe['voice_direction'], p['voice_config']['direction'])
        self.assertEqual(p['memory']['creation_profile']['reference_channels'], recipe['reference_channels'])
        self.assertNotIn('private-profile-test', json.dumps(p))

    def test_video_overrides_and_existing_projects_survive_profile_edits(self):
        recipe = complete_profile(); profile.save(self.cid, recipe, complete=True)
        custom = {'provider': 'openai', 'model': 'tts-test', 'voice': 'coral', 'direction': 'Energia alta'}
        p = store.create(self.cid, {'theme': 'Light', 'duration': 20, 'caption_style': 'hype', 'voice_config': custom})
        before = copy.deepcopy(p['voice_config'])
        recipe['voice_direction'] = 'Mais calma'; profile.save(self.cid, recipe, complete=True)
        self.assertEqual(p['duration'], 20); self.assertEqual(p['caption_style'], 'hype')
        self.assertEqual(store.get(self.cid, p['id'])['voice_config'], before)

    def test_service_voice_is_saved_per_channel_without_copying_its_key(self):
        value=complete_profile();value['voice_config']=None
        store.save_settings({'voice':{'provider':'gemini','model':'gemini-2.5-flash-preview-tts','voice':'Kore','key':'private-key'}})
        saved=profile.save(self.cid,value,complete=True)
        store.save_settings({'voice':{'provider':'openai','model':'tts-test','voice':'coral','key':'another-key'}})
        project=store.create(self.cid,{'theme':'Light'})
        self.assertEqual(project['voice_config']['voice'],'Kore')
        self.assertNotIn('private-key',json.dumps(saved))

    def test_sample_and_video_use_the_same_automatic_voice(self):
        from studio import creation_previews
        value = complete_profile()
        value['voice_config'] = None
        store.save_settings({'voice': {'provider': 'gemini', 'model': 'gemini-3.8-flash-tts',
                                       'voice': '', 'key': 'private-sample-test'}})
        with tempfile.TemporaryDirectory() as tmp, patch.object(profile, '_ask', return_value={'voice': 'Puck'}) as choose, \
             patch.object(profile.ai, 'creation_speech', return_value={'voice': 'Puck'}) as speak:
            profile.sample(self.cid, value, Path(tmp) / 'sample.mp3')
            settings, _, direction, _ = speak.call_args.args
            self.assertEqual((settings['voice'], direction), ('Puck', value['voice_direction']))
            self.assertIn(value['voice_direction'], str(choose.call_args))
            self.assertNotIn('private-sample-test', str(choose.call_args))
            self.assertFalse(store.memory(self.cid)['creation_profile']['completed'])
            profile.save(self.cid, value, complete=True)
            project = store.create(self.cid, {'theme': 'Uma pergunta'})
            self.assertEqual(creation_previews.voice_settings(project)['voice'], 'Puck')
            choose.assert_called_once()
            self.assertEqual(store.settings()['voice']['voice'], '')

    def test_sample_rejects_an_automatic_voice_outside_the_model_catalog(self):
        value = complete_profile()
        value['voice_config'] = None
        store.save_settings({'voice': {'provider': 'openai', 'model': 'tts-1',
                                       'voice': '', 'key': 'private-sample-test'}})
        with patch.object(profile, '_ask', return_value={'voice': 'cedar'}), patch.object(profile.ai, 'creation_speech') as speak:
            with self.assertRaisesRegex(ValueError, 'disponível'):
                profile.sample(self.cid, value, Path('unused.mp3'))
            speak.assert_not_called()

    def test_profile_is_owned_by_the_channel_and_rejects_secret_recipe_fields(self):
        draft = complete_profile(); draft['voice_config']['key'] = 'private'
        with self.assertRaises(ValueError): profile.save(self.cid, draft, complete=True)
        profile.save(self.cid, complete_profile(), complete=True)
        with ctx.as_user('profiletests02'):
            with self.assertRaises(FileNotFoundError): profile.require_complete(self.cid)

    def test_favorites_and_memory_edits_preserve_profile_but_unconfirmed_niche_blocks_new_setup(self):
        profile.save(self.cid, complete_profile(), complete=True)
        store.save_memory(self.cid, {'preferences': [{'key': 'editing', 'value': 'Clear'}]})
        self.assertTrue(profile.require_complete(self.cid)['completed'])
        store.save_memory(self.cid, {'niche': 'Another niche', 'confirmed': False})
        with self.assertRaises(ValueError): profile.require_complete(self.cid)

    def test_text_only_voice_proposal_never_claims_to_have_heard_references(self):
        with patch.object(profile, '_ask', return_value={'direction': 'Fala clara e tranquila.', 'reason': 'Preferência descrita.'}), \
             patch.object(profile.web, 'channel_evidence', return_value={'status': 'available', 'title': 'Science'}), \
             patch.object(store, 'settings', return_value={'review': {}, 'voice': {}, 'max_context_chars': 240000}):
            proposal = profile.suggest_voice(self.cid, complete_profile())
        self.assertEqual(proposal['basis'], 'user_description_and_public_text')
        self.assertFalse(proposal['heard_audio'])
        self.assertIn('clara', proposal['direction'])

    def test_empty_channel_requires_manual_niche_and_never_confirms_it(self):
        with patch.object(profile.web, 'channel_evidence', return_value={'status': 'empty'}), patch.object(profile, '_ask') as ask:
            result = profile.suggest_niche(self.cid)
        ask.assert_not_called()
        self.assertFalse(store.memory(self.cid)['confirmed'])
        self.assertEqual(result['niche'], '')

    def test_audio_based_proposal_records_real_sample_coverage_and_is_not_adopted_automatically(self):
        with tempfile.TemporaryDirectory(prefix='pc-profile-proof-') as temp:
            audio=Path(temp)/'sample.mp3';audio.write_bytes(b'audio fixture')
            review={'ok':True,'issues':[], 'voice_profile':{'direction':'Tom calmo e pausas breves.','reason':'Padrão ouvido na amostra.'}}
            with patch.object(profile,'_reference_audio',return_value=(audio,{'url':'https://www.youtube.com/watch?v=abcdefghijk','start':0,'end':30})), \
                 patch.object(profile.ai,'creation_review',return_value=review), patch.object(profile.usage,'record'), \
                 patch.object(store,'settings',return_value={'review':{'key':'private-review-test','model':'review-model'},'max_context_chars':240000}):
                proposal=profile.suggest_voice(self.cid,complete_profile())
        self.assertTrue(proposal['heard_audio'])
        self.assertEqual(proposal['evidence']['end'],30)
        self.assertFalse(store.memory(self.cid)['creation_profile']['completed'])
        self.assertNotIn('private-review-test',json.dumps(proposal))


if __name__ == '__main__': unittest.main(verbosity=2)
