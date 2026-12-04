"""Creation follows the global AI without borrowing another service's credentials."""
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import httpx

os.environ['PEAKCUT_DATA'] = tempfile.mkdtemp(prefix='pc-global-review-')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import ai, config, ctx, creation, creation_store as store


class GlobalReview(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(creation, 'announce'))
        self.temp = tempfile.TemporaryDirectory(prefix='pc-greview-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.enterContext(patch.object(config, 'USERS_DIR', self.root/'users'))
        self.enterContext(patch.object(config, 'ACCOUNTS', True))
        self.enterContext(ctx.as_user('reviewtests01'))
        self.enterContext(patch.object(ai, 'ready', return_value=True))
        self.choice = {'provider':'codex', 'models':['subscription-model'], 'key':'', 'base_url':'', 'reasoning_effort':'high'}
        self.enterContext(patch.object(ai, 'current', side_effect=lambda: dict(self.choice)))
        self.audio = self.root/'sample.wav'
        with wave.open(str(self.audio), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            out.writeframes(b''.join(struct.pack('<h', int(8000*math.sin(i/8))) for i in range(16000)))

    def test_default_review_uses_subscription_without_a_separate_key(self):
        settings = store.settings(public=True)['review']
        self.assertEqual(settings['provider'], 'global')
        with patch('studio.transcribe.transcribe', return_value=[{'w':'Olá','s':0,'e':.4}]), \
             patch.object(ai.codex, 'run', return_value=('{"ok":true,"issues":[],"summary":"Conferido"}', 12, 5)) as run:
            report = ai.creation_review(settings, self.audio, 'Confira a fala esperada: Olá.')
        self.assertTrue(report['ok'])
        self.assertFalse(report['heard_audio'])
        self.assertEqual(report['method'], 'transcript_and_measurements')
        self.assertEqual(run.call_args.args[0], 'subscription-model')
        self.assertIn('Olá', run.call_args.args[1])
        self.assertIn('peak', run.call_args.args[1])
        self.assertEqual(run.call_args.kwargs['reasoning_effort'], 'high')

    def test_empty_or_failed_recognition_never_becomes_a_successful_review(self):
        for result in ([], RuntimeError('private failure')):
            with self.subTest(result=type(result).__name__), \
                 patch('studio.transcribe.transcribe', **({'side_effect':result} if isinstance(result, Exception) else {'return_value':result})), \
                 patch.object(ai.codex, 'run') as run:
                with self.assertRaises(ai.AIError) as error:
                    ai.creation_review({'provider':'global'}, self.audio, 'Confira a fala')
                self.assertNotIn('private failure', str(error.exception))
                run.assert_not_called()

    def test_another_service_uses_its_own_endpoint_key_and_model(self):
        response = httpx.Response(200, json={'choices':[{'message':{'content':'{"ok":false,"issues":["Fala incompleta"],"summary":"Revisar"}'}}]})
        with patch('studio.transcribe.transcribe', return_value=[{'w':'Olá','s':0,'e':.4}]), \
             patch.object(ai.httpx, 'post', return_value=response) as post, patch.object(ai.codex, 'run') as run:
            report = ai.creation_review({'provider':'custom','base_url':'https://review.example/v1',
                'model':'other-model','key':'other-private'}, self.audio, 'Confira a fala')
        self.assertFalse(report['ok'])
        self.assertEqual(post.call_args.args[0], 'https://review.example/v1/chat/completions')
        self.assertEqual(post.call_args.kwargs['headers']['Authorization'], 'Bearer other-private')
        self.assertEqual(post.call_args.kwargs['json']['model'], 'other-model')
        self.assertNotIn('other-private', post.call_args.kwargs['json']['messages'][0]['content'])
        run.assert_not_called()

    def test_global_gemini_sends_real_audio_without_local_recognition(self):
        self.choice.update(provider='gemini', key='global-gemini-private')
        response = httpx.Response(200, json={'candidates':[{'content':{'parts':[{'text':'{"ok":true,"issues":[],"summary":"Conferido"}'}]}}]})
        with patch.object(ai.httpx, 'post', return_value=response) as post, patch('studio.transcribe.transcribe') as recognize:
            report = ai.creation_review({'provider':'global'}, self.audio, 'Confira a fala')
        self.assertTrue(report['heard_audio'])
        self.assertEqual(post.call_args.kwargs['headers']['x-goog-api-key'], 'global-gemini-private')
        self.assertIn(post.call_args.kwargs['json']['contents'][0]['parts'][1]['inline_data']['mime_type'], ('audio/wav', 'audio/x-wav'))
        recognize.assert_not_called()

    def test_global_gemini_preserves_the_configured_endpoint(self):
        self.choice.update(provider='gemini', key='global-gemini-private', base_url='https://proxy.example/v1beta/models')
        response = httpx.Response(200, json={'candidates':[{'content':{'parts':[{'text':'{"ok":true,"issues":[],"summary":"Conferido"}'}]}}]})
        with patch.object(ai.httpx, 'post', return_value=response) as post:
            ai.creation_review({'provider':'global'}, self.audio, 'Confira a fala')
        self.assertEqual(post.call_args.args[0], 'https://proxy.example/v1beta/models/subscription-model:generateContent')

    def test_global_service_without_images_still_reviews_transcript_of_video(self):
        self.choice.update(provider='opencode', key='global-private', base_url='https://gateway.example/v1')
        response = httpx.Response(200, json={'choices':[{'message':{'content':'{"ok":true,"issues":[],"summary":"Conferido"}'}}]})
        with patch('studio.creation_review.evidence', return_value=({'transcript':'Olá','duration':1}, b'frames')), \
             patch.object(ai.httpx, 'post', return_value=response) as post:
            report = ai.creation_review({'provider':'global'}, self.audio, 'Confira o vídeo')
        self.assertTrue(report['ok'])
        self.assertFalse(report['sampled_frames'])
        self.assertIn('Sem revisão visual', ' '.join(report['limitations']))
        self.assertIn('Olá', str(post.call_args.kwargs['json']))

    def test_real_video_frames_are_sent_to_the_global_subscription(self):
        import io
        from PIL import Image
        from studio import media
        video = self.root/'sample.mp4'
        media.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','color=c=red:size=160x284:rate=10:d=1',
                   '-i',str(self.audio),'-c:v','libx264','-preset','ultrafast','-c:a','aac','-shortest',str(video)])
        with patch('studio.transcribe.transcribe', return_value=[{'w':'Olá','s':0,'e':.4}]), \
             patch.object(ai.codex, 'run', return_value=('{"ok":true,"issues":[],"summary":"Conferido"}', 12, 5)) as run:
            report = ai.creation_review({'provider':'global'}, video, 'Confira o vídeo')
        with Image.open(io.BytesIO(run.call_args.kwargs['image'])) as sheet:
            self.assertEqual(sheet.size, (960, 1800))
            red, green, blue = sheet.getpixel((100,100))
            self.assertGreater(red, 200)
            self.assertLess(green + blue, 50)
        self.assertTrue(report['sampled_frames'])
        self.assertFalse(report['heard_audio'])

    def test_invalid_report_is_rejected_and_api_errors_hide_credentials(self):
        with patch('studio.transcribe.transcribe', return_value=[{'w':'Olá','s':0,'e':.4}]), \
             patch.object(ai.codex, 'run', return_value=('{"ok":"true","issues":[]}', 0, 0)):
            with self.assertRaises(ai.AIError):
                ai.creation_review({'provider':'global'}, self.audio, 'Confira a fala')
        with patch('studio.transcribe.transcribe', return_value=[{'w':'Olá','s':0,'e':.4}]), \
             patch.object(ai.httpx, 'post', return_value=httpx.Response(401, text='other-private')):
            with self.assertRaises(ai.AIError) as error:
                ai.creation_review({'provider':'openai','model':'other','key':'other-private'}, self.audio, 'Confira a fala')
            self.assertNotIn('other-private', str(error.exception))

    def test_switching_review_services_does_not_reuse_keys_or_change_global_ai(self):
        store.save_settings({'review':{'provider':'gemini','model':'native-model','key':'gemini-private'}})
        changed = store.save_settings({'review':{'provider':'custom','base_url':'https://review.example/v1','model':'other-model'}})
        self.assertFalse(changed['review']['has_key'])
        self.assertNotIn('gemini-private', json.dumps(changed))
        store.save_settings({'review':{'provider':'global'}})
        self.assertEqual(ai.current()['provider'], 'codex')
        self.assertEqual(store.settings()['review']['provider'], 'global')

    def test_changing_custom_endpoint_clears_previous_endpoint_key(self):
        store.save_settings({'review':{'provider':'custom','base_url':'https://first.example/v1','model':'other','key':'first-private'}})
        changed = store.save_settings({'review':{'base_url':'https://second.example/v1'}})
        self.assertFalse(changed['review']['has_key'])

    def test_unknown_service_and_invalid_address_are_rejected(self):
        for change in ({'provider':'invented'}, {'provider':'custom','base_url':'file:///tmp/private'}):
            with self.assertRaises(ValueError):
                store.save_settings({'review':change})

    def test_global_review_cache_changes_when_global_provider_changes(self):
        project = {'id':'test','creator':'channel','theme':'Teste'}
        def render(command, **kwargs):
            Path(command[-1]).write_bytes(b'actual-part')
        with patch.object(store, 'settings', return_value={'review':{'provider':'global'}}), \
             patch.object(store, 'folder', return_value=self.root), patch.object(creation, 'snapshot', return_value=('Check',{},self.root/'audit.json')), \
             patch.object(creation.movie, 'audio_duration', return_value=1), patch.object(creation.media, 'run', side_effect=render), \
             patch.object(ai, 'creation_review', side_effect=lambda *args: {'ok':True,'issues':[],'summary':'Checked'}) as review, \
             patch.object(creation.usage, 'record'):
            first = creation.review_media(project, 3, self.audio, {})
            creation.review_media(project, 3, self.audio, {})
            self.assertEqual(review.call_count, 1)
            self.choice['provider'] = 'openai'
            self.choice['key'] = 'global-private'
            second = creation.review_media(project, 3, self.audio, {})
            self.assertEqual(review.call_count, 2)
            self.assertEqual(first['parts'][0]['provider'], 'codex')
            self.assertEqual(second['parts'][0]['provider'], 'openai')
        self.assertNotIn('global-private', ''.join(p.read_text() for p in self.root.rglob('*.json')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
