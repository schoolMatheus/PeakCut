"""A saved voice recipe must reproduce supported request options without credentials."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import ai
from studio.creation_voice import clean_recipe


class VoiceRecipes(unittest.TestCase):
    def recipe(self, provider='gemini', **changes):
        return {'provider': provider, 'model': 'gemini-2.5-flash-preview-tts' if provider=='gemini' else 'voice-model',
                'voice': 'Kore' if provider=='gemini' else 'voice-one', 'speed': 1, 'direction': 'Natural e clara.', **changes}

    def test_json_roundtrip_preserves_nested_controls_without_mutating_input(self):
        raw=self.recipe(request_config={'generationConfig':{'temperature':.7,'topP':.9,'topK':40,'seed':42}})
        result=clean_recipe(json.dumps(raw))
        self.assertEqual(result['request_config'],raw['request_config'])
        self.assertEqual(clean_recipe(result),result)
        result['request_config']['generationConfig']['seed']=7
        self.assertEqual(raw['request_config']['generationConfig']['seed'],42)
        self.assertEqual(clean_recipe({'provider':'gemini'})['voice'],'')

    def test_rejects_unknown_secret_or_nonfinite_fields_at_any_depth(self):
        for changes in ({'api_key':'private'}, {'has_key':True}, {'surprise':2},
                        {'request_config':{'generationConfig':{'temperature':float('nan')}}},
                        {'request_config':{'generationConfig':{'x-goog-api-key':'private'}}},
                        {'request_config':{'headers':{'Authorization':'private'}}},
                        {'request_config':{'generationConfig':{'speechConfig':{'voiceConfig':{'voiceName':'other'}}}}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                clean_recipe(self.recipe(**changes))
        with self.assertRaises(ValueError):clean_recipe('{"provider":"gemini","provider":"openai"}')

    def test_provider_controls_cannot_cross_company_boundaries(self):
        for provider, controls in [('openai',{'generationConfig':{'temperature':1}}),
                                   ('gemini',{'voice_settings':{'stability':.5}}),
                                   ('elevenlabs',{'instructions':'Read calmly'})]:
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                clean_recipe(self.recipe(provider,request_config=controls))
        with self.assertRaises(ValueError):clean_recipe(self.recipe('gemini',stability=.5))

    def test_aliases_have_one_effective_value_and_conflicts_are_rejected(self):
        value=clean_recipe({'provider':'openai','request_config':{'instructions':'Calm','speed':.8}})
        self.assertEqual(value['direction'],'Calm')
        self.assertEqual(value['speed'],.8)
        self.assertEqual(value['request_config'],{})
        with self.assertRaises(ValueError):clean_recipe(self.recipe('openai',request_config={'speed':.8}))

    def test_numeric_bounds_and_booleans_are_checked(self):
        for request in ({'generationConfig':{'temperature':3}}, {'generationConfig':{'seed':True}},
                        {'generationConfig':{'topK':0}}, {'generationConfig':{'topP':1.5}}):
            with self.assertRaises(ValueError):clean_recipe(self.recipe(request_config=request))
        with self.assertRaises(ValueError):clean_recipe(self.recipe('elevenlabs',use_speaker_boost='yes'))
        with self.assertRaises(ValueError):clean_recipe(self.recipe('gemini',speed=True))

    def test_gemini_sends_only_supported_sampling_controls_and_records_recipe(self):
        settings=self.recipe(request_config={'generationConfig':{'temperature':.7,'topP':.9,'topK':40,'seed':42}})
        settings['key']='private-key'
        response=httpx.Response(200,json={'candidates':[{'content':{'parts':[{'inlineData':{
            'mimeType':'audio/L16;codec=pcm;rate=24000','data':base64.b64encode(b'\x00\x01'*2400).decode()}}]}}]})
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx,'post',return_value=response) as post:
            result=ai.creation_speech(settings,'O céu é azul.','Uma pergunta curiosa.',Path(tmp)/'speech.wav')
        body=post.call_args.kwargs['json']
        self.assertEqual(body['generationConfig']['seed'],42)
        self.assertEqual(body['generationConfig']['speechConfig']['voiceConfig']['prebuiltVoiceConfig']['voiceName'],'Kore')
        self.assertNotIn('key',result['voice_config'])
        self.assertNotIn('private-key',json.dumps(result))
        self.assertEqual(result['voice_config']['request_config'],settings['request_config'])
        self.assertEqual(result['applied_direction'],'Uma pergunta curiosa.')

    def test_elevenlabs_preserves_every_voice_setting_and_seed(self):
        settings=self.recipe('elevenlabs',request_config={'voice_settings':{'stability':.7,'similarity_boost':.8,
                    'style':.2,'use_speaker_boost':False},'seed':123,'language_code':'pt','apply_text_normalization':'on'})
        settings['key']='private-key'
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx,'post',return_value=httpx.Response(200,content=b'mp3',headers={'content-type':'audio/mpeg'})) as post:
            result=ai.creation_speech(settings,'Olá.','Curiosa.',Path(tmp)/'voice.mp3')
        body=post.call_args.kwargs['json']
        self.assertEqual(body['voice_settings'],{'stability':.7,'similarity_boost':.8,'style':.2,'use_speaker_boost':False,'speed':1.0})
        self.assertEqual(body['seed'],123)
        self.assertEqual(body['language_code'],'pt')
        self.assertEqual(result['voice_config']['stability'],.7)
        self.assertFalse(result['voice_config']['use_speaker_boost'])

    def test_openai_json_direction_is_applied_and_unsupported_overrides_fail_before_io(self):
        settings={'provider':'openai','model':'gpt-4o-mini-tts','voice':'coral','key':'private-key',
                  'request_config':{'speed':.8,'instructions':'Calm and clear.'}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx,'post',return_value=httpx.Response(200,content=b'mp3',headers={'content-type':'audio/mpeg'})) as post:
            result=ai.creation_speech(settings,'Olá.','',Path(tmp)/'voice.mp3')
        self.assertEqual(post.call_args.kwargs['json']['instructions'],'Calm and clear.')
        self.assertEqual(post.call_args.kwargs['json']['speed'],.8)
        self.assertEqual(result['voice_config']['direction'],'Calm and clear.')
        settings['request_config']={'voice':'other'}
        with patch.object(ai.httpx,'post',side_effect=AssertionError('Must reject before network')), self.assertRaises(ValueError):
            ai.creation_speech(settings,'Olá.','',Path('unused.mp3'))


if __name__=='__main__':unittest.main(verbosity=2)
