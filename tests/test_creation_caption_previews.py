"""Real caption composition with fixed ASR fixtures; no simulated pilot approval."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import creation_captions as captions, creation_timeline as contract, creation_remotion as renderer, render


class CaptionPreviews(unittest.TestCase):
    words = [{'w': 'o', 's': .1, 'e': .3}, {'w': 'céu', 's': .35, 'e': .6}, {'w': 'azul', 's': .65, 'e': 1.05}]

    def fixture(self, root):
        Image.new('RGB', (180, 320), '#284a72').save(root/'scene.png')
        raw=(np.sin(np.arange(19200)*2*np.pi*240/16000)*6000).astype('<i2')
        with wave.open(str(root/'voice.wav'),'wb') as out:
            out.setparams((1,2,16000,0,'NONE',''));out.writeframes(raw.tobytes())
        return {'aspect':'9:16','scenes':[{'id':'CENA-1','duration':1.2,'media':'scene.png','audio':'voice.wav',
                 'caption':'O céu azul.', 'captions':[{'text':'O céu azul.','start':0,'end':1.1}]}], 'tracks':[]}

    def test_alignment_cache_reuses_audio_across_styles_and_preserves_exact_matching_text(self):
        with tempfile.TemporaryDirectory(prefix='pc-cap-test-') as temp:
            root=Path(temp);timeline=self.fixture(root)
            with patch.object(captions,'_recognize',return_value=self.words) as recognize:
                first=captions.prepare(timeline,root,'bounce')
                second=captions.prepare(timeline,root,'clean')
                self.assertEqual(recognize.call_count,1)
            self.assertNotIn('caption_style',timeline)
            self.assertEqual(first['caption_style'],'bounce')
            self.assertEqual(second['scenes'][0]['caption_words'][0]['w'],'O')
            self.assertEqual(second['scenes'][0]['caption_words'][-1]['w'],'azul.')
            model=contract.validate(first,root)
            self.assertEqual(model['format']['captionStyle'],'bounce')
            track=next(t for t in model['tracks'] if t['type']=='captions')
            self.assertTrue(track['clips'][0]['words'])
            work=root/'ass-test';work.mkdir()
            renderer._caption_ass(model,work)
            aligned=[{'w':w['text'],'s':w['startFrame']/30,'e':w['endFrame']/30} for w in track['clips'][0]['words']]
            expected=render.build_ass(aligned,0,model['format']['durationInFrames']/30,'','bounce',[],0,1920*.72)
            self.assertEqual((work/'captions.ass').read_text(encoding='utf-8'),expected)

    def test_preview_keeps_the_single_master_voice_and_only_trims_the_excerpt(self):
        with tempfile.TemporaryDirectory(prefix='pc-cap-master-') as temp:
            root=Path(temp);timeline=self.fixture(root)
            timeline['narration_audio']='voice.wav'
            with patch.object(captions,'_recognize',return_value=self.words):
                result=captions.preview(timeline,root,root/'master-preview.mp4','bounce')
            canonical=json.loads((root/'master-preview.timeline.json').read_text(encoding='utf-8'))
            voice=next(t for t in canonical['tracks'] if t.get('role')=='narration')['clips']
            self.assertEqual(len(voice),1)
            self.assertEqual(voice[0]['id'],'VOICE-MASTER')
            self.assertTrue((root/result['video']).is_file())

    def test_changed_audio_realigns_and_empty_recognition_never_invents_words(self):
        with tempfile.TemporaryDirectory(prefix='pc-cap-test-') as temp:
            root=Path(temp);timeline=self.fixture(root)
            with patch.object(captions,'_recognize',return_value=self.words) as recognize:
                captions.prepare(timeline,root,'bounce')
                with (root/'voice.wav').open('ab') as out:out.write(b'changed')
                captions.prepare(timeline,root,'bounce')
                self.assertEqual(recognize.call_count,2)
            for file in (root/'.caption-cache').glob('*.json'):file.unlink()
            with patch.object(captions,'_recognize',return_value=[]):
                with self.assertRaises(ValueError):captions.prepare(timeline,root,'bounce')

    def test_native_styles_require_alignment_and_legacy_default_stays_unchanged(self):
        with tempfile.TemporaryDirectory(prefix='pc-cap-test-') as temp:
            root=Path(temp);timeline=self.fixture(root)
            self.assertEqual(contract.validate(timeline,root)['format']['captionStyle'],'segment_v1')
            timeline['caption_style']='bounce'
            with self.assertRaises(ValueError):contract.validate(timeline,root)

    def test_actual_preview_video_and_still_use_same_existing_ass_templates(self):
        with tempfile.TemporaryDirectory(prefix='pc-cap-test-') as temp:
            root=Path(temp);timeline=self.fixture(root);frames=[]
            for style in ('bounce','hype','clean'):
                with patch.object(captions,'_recognize',return_value=self.words), \
                     patch.object(renderer,'_ffmpeg',wraps=renderer._ffmpeg) as ffmpeg:
                    result=captions.preview(timeline,root,root/f'{style}.mp4',style)
                if sys.platform == 'win32':
                    for call in ffmpeg.call_args_list:
                        arguments = call.args[0]
                        if Path(arguments[-1]).name == 'finished.mp4':
                            for i, argument in enumerate(arguments[:-1]):
                                if argument == '-i':
                                    self.assertLessEqual(len(str(arguments[i+1])),180)
                video=root/result['video'];image=root/result['image']
                self.assertTrue(video.is_file());self.assertTrue(image.is_file())
                self.assertEqual(result['style'],style)
                self.assertEqual(len(result['sha256']),64)
                with Image.open(image) as still:
                    self.assertEqual(still.size,(540,960));frames.append(np.asarray(still.convert('RGB'),dtype=float))
                manifest=json.loads(video.with_suffix('.manifest.json').read_text(encoding='utf-8'))
                self.assertEqual(manifest['captionStyle'],style)
                self.assertTrue(manifest['verification']['fullDecode'])
                self.assertEqual(manifest['cacheHits']['visual'], len(frames) > 1)
                self.assertEqual(manifest['cacheHits']['audio'], len(frames) > 1)
            self.assertGreater(np.mean(np.abs(frames[0]-frames[1])),.1)
            self.assertGreater(np.mean(np.abs(frames[1]-frames[2])),.1)

if __name__=='__main__':unittest.main(verbosity=2)
