"""Render caches reuse only the parts whose inputs still match."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import creation_remotion as render


class RenderCache(unittest.TestCase):
    def fixture(self):
        return {'schemaVersion': '1.0', 'format': {'fps': 30, 'durationInFrames': 180,
            'width': 1080, 'height': 1920, 'captionStyle': 'bounce', 'captionAppearance': {'size': 100}},
            'assets': [{'id': 'v', 'file': 'v.mp4', 'kind': 'video'}, {'id': 'a', 'file': 'a.wav', 'kind': 'audio'}],
            'tracks': [{'id': 'v', 'type': 'video', 'clips': [{'id': 'v1', 'assetId': 'v', 'startFrame': 0}]},
                {'id': 'a', 'type': 'audio', 'clips': [{'id': 'a1', 'assetId': 'a', 'gainDb': 0}]},
                {'id': 'c', 'type': 'captions', 'clips': [{'text': 'Uma frase', 'words': []}]}], 'transitions': []}

    def key(self, stage, data=None, height=960, hashes=None, engine='1', code='code'):
        identity = {'templates_sha256': code, 'assets_sha256': hashes or {'v': 'video', 'a': 'audio'}}
        return render._stage_key(stage, data or self.fixture(), identity, height, {'ffmpeg': engine})

    def test_external_caption_changes_reuse_visual_and_audio(self):
        original = self.fixture(); before = copy.deepcopy(original)
        render._visual_timeline(original)
        self.assertEqual(original, before)
        changed = self.fixture()
        changed['format'].update(captionStyle='clean', captionAppearance={'size': 80})
        changed['tracks'][2]['clips'][0]['text'] = 'Outra frase'
        for stage in ('visual', 'audio'):
            self.assertEqual(self.key(stage), self.key(stage, changed))
        self.assertEqual(self.fixture()['format']['captionStyle'], 'bounce')

    def test_segment_captions_are_part_of_visual_but_not_audio(self):
        original = self.fixture(); original['format']['captionStyle'] = 'segment_v1'
        changed = copy.deepcopy(original); changed['tracks'][2]['clips'][0]['text'] = 'Outra frase'
        self.assertNotEqual(self.key('visual', original), self.key('visual', changed))
        self.assertEqual(self.key('audio', original), self.key('audio', changed))

    def test_media_resolution_audio_edits_and_versions_invalidate_relevant_stage(self):
        self.assertNotEqual(self.key('visual'), self.key('visual', height=1920))
        self.assertEqual(self.key('audio'), self.key('audio', height=1920))
        changed = self.fixture(); changed['tracks'][1]['clips'][0]['gainDb'] = -6
        self.assertEqual(self.key('visual'), self.key('visual', changed))
        self.assertNotEqual(self.key('audio'), self.key('audio', changed))
        changed = self.fixture(); changed['tracks'][0]['clips'][0]['sourceInSeconds'] = 2
        self.assertNotEqual(self.key('visual'), self.key('visual', changed))
        for stage, asset in [('visual', 'v'), ('audio', 'a')]:
            hashes = {'v': 'video', 'a': 'audio'}; hashes[asset] = 'new bytes'
            self.assertNotEqual(self.key(stage), self.key(stage, hashes=hashes))
            self.assertNotEqual(self.key(stage), self.key(stage, engine='2'))
            self.assertNotEqual(self.key(stage), self.key(stage, code='new code'))

    def test_bundle_contains_code_only_and_can_be_reused_between_projects(self):
        self.assertEqual(render._bundle_dir(Path('one'), 'a'*64), render._bundle_dir(Path('two'), 'a'*64))
        self.assertNotEqual(render._bundle_dir(Path('one'), 'a'*64), render._bundle_dir(Path('one'), 'b'*64))

    def test_receipt_rejects_missing_corrupt_or_modified_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root/'work.mp4'; target = root/'cached.mp4'
            source.write_bytes(b'complete movie')
            self.assertFalse(render._cache_valid(target, None))
            render._cache_publish(source, target, None)
            self.assertTrue(render._cache_valid(target, None))
            target.write_bytes(b'corrupt')
            self.assertFalse(render._cache_valid(target, None))
            render._cache_publish(source, target, None)
            target.with_suffix('.mp4.json').write_text('{}')
            self.assertFalse(render._cache_valid(target, None))

    def test_cancelled_cache_publish_keeps_previous_complete_entry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); source = root/'work.wav'; target = root/'cached.wav'
            source.write_bytes(b'first'); render._cache_publish(source, target, None)
            source.write_bytes(b'new')
            def cancel(): raise InterruptedError('cancelled')
            with self.assertRaises(InterruptedError):render._cache_publish(source, target, cancel)
            self.assertEqual(target.read_bytes(), b'first')
            self.assertTrue(render._cache_valid(target, None))
            self.assertFalse(list(root.glob('*.pending')))

    def test_long_windows_cache_paths_use_short_cancellable_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); work = root/'work'; work.mkdir()
            directory = root/('p'*100); directory.mkdir()
            source = directory/('visual-'+'a'*64+'.mp4'); source.write_bytes(b'cached movie')
            with patch.object(render.os, 'name', 'nt'):
                result = render._cache_input(source, work, 'visual.mp4', None)
                self.assertEqual(result, work/'visual.mp4')
                self.assertEqual(result.read_bytes(), source.read_bytes())
                self.assertLess(len(str(result)), 180)
                def cancel(): raise InterruptedError('cancelled')
                with self.assertRaises(InterruptedError):
                    render._cache_input(source, work, 'mix.wav', cancel)


if __name__ == '__main__':
    unittest.main(verbosity=2)
