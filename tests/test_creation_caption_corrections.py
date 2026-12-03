"""Caption edits keep their measured times, original voice and native templates."""
import copy
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import creation_captions as captions, creation_timeline as contract, creation_remotion as renderer, render

APPEARANCE = {'ink': '#123456', 'accent': '#ABCDEF', 'outline': '#654321', 'size': 125, 'y': .4}


class CaptionCorrections(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='pc-cap-fix-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new('RGB', (18, 32), '#284a72').save(self.root/'scene.png')
        with wave.open(str(self.root/'voice.wav'), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', ''))
            out.writeframes(b'\0\0' * 16000 * 24)
        self.words = [{'w': 'ola', 's': .1, 'e': .4}, {'w': 'mundo', 's': .5, 'e': .9}]
        self.timeline = {'aspect': '9:16', 'caption_appearance': copy.deepcopy(APPEARANCE),
            'scenes': [{'id': 'CENA-1', 'duration': 2., 'media': 'scene.png', 'audio': 'voice.wav', 'caption': 'Olá mundo!'}], 'tracks': []}

    def prepared(self, timeline=None):
        with patch.object(captions, '_recognize', return_value=self.words):
            return captions.prepare(timeline or self.timeline, self.root, 'clean')

    def override(self, timeline):
        scene = timeline['scenes'][0]
        original = scene['caption_words']
        timeline['caption_overrides'] = {'CENA-1': {
            'audio_sha256': scene['caption_alignment']['audio_sha256'],
            'source_words_sha256': hashlib.sha256(json.dumps(original, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            'words': [dict(w, w='Terra!' if i else w['w']) for i, w in enumerate(original)]}}
        return timeline['caption_overrides']['CENA-1']

    def test_override_survives_prepare_again_with_original_times_and_appearance(self):
        timeline = self.prepared()
        edit = self.override(timeline)
        result = self.prepared(timeline)
        self.assertEqual(result['scenes'][0]['caption_words'], [{'w': 'Olá', 's': .1, 'e': .4}, {'w': 'Terra!', 's': .5, 'e': .9}])
        self.assertEqual(result['scenes'][0]['caption_alignment']['source_words_sha256'], edit['source_words_sha256'])
        self.assertEqual(self.prepared(result)['scenes'][0]['caption_words'], result['scenes'][0]['caption_words'])
        self.assertEqual(result['caption_appearance'], APPEARANCE)

    def test_stale_hashes_changed_times_and_invalid_text_are_rejected(self):
        for change in ('audio', 'source', 'time', 'count', 'empty', 'long', 'type', 'bool-time'):
            timeline = self.prepared()
            edit = self.override(timeline)
            if change == 'audio': edit['audio_sha256'] = '0'*64
            if change == 'source': edit['source_words_sha256'] = '0'*64
            if change == 'time': edit['words'][0]['e'] += .001
            if change == 'count': edit['words'].pop()
            if change == 'empty': edit['words'][0]['w'] = '  '
            if change == 'long': edit['words'][0]['w'] = 'a'*101
            if change == 'type': edit['words'][0]['w'] = 2
            if change == 'bool-time': edit['words'][0]['s'] = False
            with self.subTest(change=change), self.assertRaises(ValueError): self.prepared(timeline)

    def test_default_export_preserves_pre_feature_canonical_bytes_and_hash(self):
        # A saved canonical timeline from the version before appearance controls.
        saved = {
            'schemaVersion': '2.0',
            'format': {'width': 1080, 'height': 1920, 'fps': 30, 'durationInFrames': 60,
                       'safeAreaProfile': 'shorts-default-v1', 'captionStyle': 'segment_v1'},
            'assets': [{'id': 'MID-001', 'kind': 'image', 'file': 'scene.png'}],
            'tracks': [{'id': 'visual', 'type': 'video', 'layer': 0, 'role': None, 'duckUnder': None, 'clips': [{
                'id': 'CLIP-001', 'sceneId': 'CENA-1', 'assetId': 'MID-001', 'startFrame': 0, 'durationInFrames': 60,
                'sourceInSeconds': 0.0, 'sourceOutSeconds': None, 'audioStartSeconds': None, 'audioDurationSeconds': None,
                'fit': 'cover', 'focus': {'x': .5, 'y': .5}, 'motion': {'id': 'none', 'scaleFrom': 1.0, 'scaleTo': 1.08},
                'templateId': 'title_pop_v1', 'text': '', 'position': {'x': .5, 'y': .2}, 'styleId': 'segment_v1',
                'words': [], 'gainDb': 0.0, 'fadeInFrames': 0, 'fadeOutFrames': 0, 'loop': False,
                'opacity': 1.0, 'fadeVisualFrames': 0}]}], 'transitions': []}
        legacy = {'aspect': '9:16', 'scenes': [{'id': 'CENA-1', 'duration': 2., 'media': 'scene.png'}]}
        explicit_null = copy.deepcopy(saved); explicit_null['format']['captionAppearance'] = None
        for data in (saved, explicit_null, legacy, {**legacy, 'caption_appearance': None}):
            actual = contract.validate(data, self.root)
            self.assertEqual(json.dumps(actual, sort_keys=True), json.dumps(saved, sort_keys=True))
            self.assertEqual(contract.fingerprint(actual), 'e1b4aa95378ac657da4f5d1b89b6367b8e588baf2c954679d283581eba79a6cf')
        for data in (saved, explicit_null):
            self.assertEqual(contract.Timeline.model_validate(data).model_dump(mode='json'), saved)
        script = "import {timelineSchema} from './src/peakcut/schema.mjs'; let raw=''; for await (const b of process.stdin) raw+=b; console.log(JSON.stringify(JSON.parse(raw).map(v=>timelineSchema.parse(v))));"
        result = subprocess.run(['node', '--input-type=module', '-e', script], cwd=Path(__file__).resolve().parent.parent/'my-video',
            input=json.dumps([saved, explicit_null]), text=True, capture_output=True, check=True)
        for parsed in json.loads(result.stdout): self.assertEqual(parsed, saved)

    def test_python_node_appearance_contract_matches_and_ass_uses_overrides(self):
        canonical = contract.validate(self.prepared(), self.root)
        self.assertEqual(canonical['format']['captionAppearance'], APPEARANCE)
        cases = [APPEARANCE, None, {}, {**APPEARANCE, 'size': 49}, {**APPEARANCE, 'size': 201},
            {**APPEARANCE, 'y': .09}, {**APPEARANCE, 'y': .91}, {**APPEARANCE, 'ink': 'red'},
            {**APPEARANCE, 'outline': '#12345678'}, {**APPEARANCE, 'accent': '#abcdef'},
            {**APPEARANCE, 'size': '125'}, {**APPEARANCE, 'size': True}, {**APPEARANCE, 'y': False},
            {**APPEARANCE, 'extra': 2}, {**APPEARANCE, 'size': 50, 'y': .1}, {**APPEARANCE, 'size': 200, 'y': .9}]
        expected = [True, True, False, False, False, False, False, False, False, True, False, False, False, False, True, True]
        actual = []
        for value in cases:
            data = copy.deepcopy(canonical); data['format']['captionAppearance'] = value
            try: contract.Timeline.model_validate(data); actual.append(True)
            except ValueError: actual.append(False)
        self.assertEqual(actual, expected)
        script = "import {timelineSchema} from './src/peakcut/schema.mjs'; let raw=''; for await (const b of process.stdin) raw+=b; const {base,cases}=JSON.parse(raw); console.log(JSON.stringify(cases.map(v=>timelineSchema.safeParse({...base,format:{...base.format,captionAppearance:v}}).success)));"
        result = subprocess.run(['node', '--input-type=module', '-e', script], cwd=Path(__file__).resolve().parent.parent/'my-video', input=json.dumps({'base':canonical,'cases':cases}), text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout), expected)
        before = copy.deepcopy(render.STYLES)
        renderer._caption_ass(canonical, self.root)
        ass = (self.root/'captions.ass').read_text(encoding='utf-8')
        self.assertIn('Poppins ExtraBold,125,&H00563412', ass)
        self.assertIn('&H00214365', ass)
        self.assertIn('\\c&HEFCDAB&', ass)
        self.assertIn('\\pos(', ass)
        canonical['format']['captionAppearance']['y'] = .6
        renderer._caption_ass(canonical, self.root)
        moved = (self.root/'captions.ass').read_text(encoding='utf-8')
        first_y = int(re.search(r'\\pos\(\d+,(\d+)\)', ass).group(1))
        moved_y = int(re.search(r'\\pos\(\d+,(\d+)\)', moved).group(1))
        self.assertEqual(moved_y-first_y, 384)
        self.assertNotEqual(ass, render.build_ass(self.words, 0, 2, '', 'clean', [], 0, 1382.4))
        self.assertEqual(render.STYLES, before)

    def test_targeted_preview_uses_correct_master_excerpt_and_preserves_original(self):
        timeline = self.timeline
        timeline['narration_audio'] = 'voice.wav'
        timeline['scenes'][0]['duration'] = 12.
        timeline['scenes'].append({**timeline['scenes'][0], 'id': 'CENA-2', 'timeline_start': 12.})
        timeline['caption_preview_target'] = {'scene_id': 'CENA-2', 'word_index': 2}
        raw = [{'w': 'a', 's': 1., 'e': 1.5}, {'w': 'b', 's': 12.5, 'e': 13.},
               {'w': 'antes', 's': 18.5, 'e': 19.}, {'w': 'c', 's': 22., 'e': 22.5}]
        signal = np.arange(16000*24)
        frequencies = np.where(signal < 18*16000, 240, 880)
        samples = (np.sin(signal*2*np.pi*frequencies/16000)*6000).astype('<i2')
        with wave.open(str(self.root/'voice.wav'), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', '')); out.writeframes(samples.tobytes())
        original_audio = (self.root/'voice.wav').read_bytes()
        saved = copy.deepcopy(timeline)
        captured = []
        still_times = []
        def fake_render(canonical, root, output, **kwargs):
            captured.append(canonical); Path(output).write_bytes(b'video')
            return {'manifest': {'timeline_sha256': 'a'*64}}
        def fake_ffmpeg(args, *a, **kw):
            still_times.append(float(args[1])); Path(args[-1]).write_bytes(b'image')
        with patch.object(captions, '_recognize', return_value=raw), patch.object(renderer, 'render', side_effect=fake_render), patch.object(renderer, '_ffmpeg', side_effect=fake_ffmpeg):
            result = captions.preview(timeline, self.root, self.root/'preview.mp4', 'clean')
        canonical = captured[0]
        voice = next(t for t in canonical['tracks'] if t.get('role') == 'narration')['clips'][0]
        self.assertEqual(voice['audioStartSeconds'], 0)
        self.assertEqual(voice['sourceInSeconds'], 18.)
        self.assertEqual(voice['audioDurationSeconds'], 6.)
        self.assertEqual(next(t for t in canonical['tracks'] if t['type']=='video')['clips'][0]['sceneId'], 'CENA-2')
        aligned = next(t for t in canonical['tracks'] if t['type']=='captions')['clips'][0]['words']
        self.assertEqual(aligned, [{'text': 'antes', 'startFrame': 15, 'endFrame': 30}, {'text': 'c', 'startFrame': 120, 'endFrame': 135}])
        self.assertAlmostEqual(still_times[0], 4.12)
        self.assertEqual(result['scene_id'], 'CENA-2')
        self.assertEqual(result['appearance'], APPEARANCE)
        self.assertEqual(timeline, saved)
        from studio import tools
        if tools.setup(): self.skipTest('FFmpeg is not installed')
        output = renderer._mix(canonical, self.root, self.root, None)
        with wave.open(str(output), 'rb') as audio:
            data = np.frombuffer(audio.readframes(audio.getnframes()), dtype='<i2').reshape((-1,2))[:,0]
        self.assertEqual(len(data), 6*48000)
        chunk = data[48000:96000]
        dominant = np.argmax(np.abs(np.fft.rfft(chunk)))
        self.assertEqual(dominant, 880)
        self.assertEqual((self.root/'voice.wav').read_bytes(), original_audio)


if __name__ == '__main__': unittest.main(verbosity=2)
