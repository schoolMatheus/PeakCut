"""Gemini TTS returns raw PCM, which must become a real audio file."""
import base64
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import ai


class GeminiVoice(unittest.TestCase):
    settings = {'provider': 'gemini', 'key': 'private-test', 'model': 'gemini-2.5-flash-preview-tts',
                'voice': 'Kore', 'speed': 1.0}

    def response(self, raw=b'\x01\x02' * 2400, mime='audio/L16;codec=pcm;rate=24000'):
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [
            {'inlineData': {'mimeType': mime, 'data': base64.b64encode(raw).decode()}}]}}]})

    def test_pcm_becomes_wave_and_style_is_separate_from_transcript(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx, 'post', return_value=self.response()) as post:
            out = Path(tmp) / 'speech.wav'
            result = ai.creation_speech(self.settings, 'O céu é azul.', 'Tom curioso e claro.', out)
            with wave.open(str(out), 'rb') as audio:
                self.assertEqual(audio.getframerate(), 24000)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getnframes(), 2400)
            request = post.call_args.kwargs
            self.assertEqual(request['headers']['x-goog-api-key'], 'private-test')
            self.assertNotIn('private-test', post.call_args.args[0])
            parts = request['json']['contents'][0]['parts']
            self.assertEqual(parts[-1]['text'], 'O céu é azul.')
            self.assertIn('Tom curioso', parts[0]['text'])
            self.assertTrue(result['direction_supported'])

    def test_bad_and_missing_audio_is_rejected_without_output(self):
        for response in (self.response(raw=b'odd'), self.response(mime='text/plain'), httpx.Response(200, json={'candidates': []})):
            with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx, 'post', return_value=response):
                out = Path(tmp) / 'speech.wav'
                with self.assertRaises(ai.AIError):
                    ai.creation_speech(self.settings, 'Olá.', '', out)
                self.assertFalse(out.exists())

    def test_provider_failure_does_not_disclose_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx, 'post', return_value=httpx.Response(429, text='private-test')):
            with self.assertRaises(ai.AIError) as failure:
                ai.creation_speech(self.settings, 'Olá.', '', Path(tmp) / 'speech.wav')
            self.assertNotIn('private-test', str(failure.exception))

    def test_38_model_keeps_direction_out_of_spoken_text(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ai.httpx, 'post', return_value=self.response()) as post:
            ai.creation_speech({**self.settings, 'model': 'gemini-3.8-flash-tts'}, 'Olá.', 'Tom curioso.', Path(tmp) / 'speech.wav')
            parts = post.call_args.kwargs['json']['contents'][0]['parts']
            self.assertEqual([part['text'] for part in parts], ['Olá.'])
            self.assertIn('Tom curioso.', parts[0]['speechMetadata']['style'])

    def test_supported_prebuilt_voices_include_kore(self):
        with patch.object(ai.httpx, 'get', side_effect=AssertionError('Gemini must not query ElevenLabs')):
            names = {v['id'] for v in ai.creation_voices(self.settings)}
        self.assertIn('Kore', names)
        self.assertIn('Puck', names)


if __name__ == '__main__':
    unittest.main(verbosity=2)
