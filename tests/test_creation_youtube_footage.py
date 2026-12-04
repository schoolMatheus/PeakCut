"""YouTube footage is discoverable without counting it as factual research."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-footage-'), DATABASE_URL='')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import config, ctx, creators, creation, creation_store as store, creation_timeline, tools

from creation_fixtures import coverage, bind_review

VIDEO = 'https://www.youtube.com/watch?v=abcdefghijk'


class Footage(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.scope = ctx.as_user('footagetests01'); self.scope.__enter__()
        self.cid = creators.create({'name': 'Footage tests'})['id']
        store.save_memory(self.cid, {'niche': 'Science', 'confirmed': True})
        self.p = store.create(self.cid, {'theme': 'Clouds'})

    def tearDown(self):
        self.scope.__exit__(None, None, None)

    def test_video_search_preserves_authorship_and_reuses_results_until_deepening(self):
        found = [{'url': VIDEO, 'title': 'Clouds in motion', 'author': 'Example creator', 'duration': 30}]
        with patch.object(creation.web, 'search_youtube', return_value=found) as search:
            first = creation.youtube_results(self.p, 'clouds footage')
            self.assertEqual(creation.youtube_results(self.p, 'clouds footage'), first)
            self.assertEqual(search.call_count, 1)
            self.p['research_round'] = 1
            creation.youtube_results(self.p, 'clouds footage')
            self.assertEqual(search.call_count, 2)
        video = self.p['media_catalog'][0]
        self.assertEqual(video['kind'], 'video')
        self.assertEqual(video['author'], 'Example creator')
        self.assertEqual(video['usage'], 'unverified')
        self.assertEqual(len(self.p.get('sources', [])), 0)

    def test_visual_footage_survives_missing_transcript_without_becoming_a_reference(self):
        self.p['references'] = ['https://example.com/research']
        def model(project, stage, operation, *args, **kwargs):
            if operation.startswith('Planejar'):
                return {'queries': ['clouds', 'atmosphere', 'light'], 'media_queries': ['cloud timelapse']}
            if operation.startswith('Resumir'):
                return {'relevant': True, 'summary': 'One factual source', 'facts': ['A documented fact.'], 'limitations': ''}
            return coverage()
        def source(url):
            if 'youtube.com' in url: raise ValueError('No public transcript')
            return {'url': url, 'title': 'Research', 'text': 'Documented evidence', 'content_hash': 'research', 'images': [], 'access': 'page_text'}
        with patch.object(creation, 'ask', side_effect=model), patch.object(creation.web, 'search_google', return_value=[]), \
             patch.object(creation.web, 'search_youtube', return_value=[{'url': VIDEO, 'title': 'Cloud timelapse', 'author': 'Creator'}]) as search, \
             patch.object(creation.web, 'read_source', side_effect=source):
            creation.research(self.p)
        self.assertEqual(len(self.p['sources']), 1)
        self.assertEqual(self.p['status'], 'running')
        self.assertEqual(self.p['media_catalog'][0]['url'], VIDEO)
        self.assertIn('cloud timelapse', [call.args[0] for call in search.call_args_list])

    def test_configured_search_can_discover_videos_when_direct_youtube_is_unavailable(self):
        with patch.object(creation.web, 'search_youtube', side_effect=ValueError('Unavailable')), \
             patch.object(creation.web, 'search_google', return_value=[{'url': VIDEO, 'title': 'Found by search service'},
                                                                      {'url': 'https://example.com/article', 'title': 'Not a video'}]) as search:
            found = creation.youtube_results(self.p, 'cloud footage')
        self.assertEqual([v['url'] for v in found], [VIDEO])
        self.assertEqual(search.call_args.args[0], 'site:youtube.com/watch cloud footage')
        self.assertTrue(self.p['research_notes'])

    def test_failed_video_search_preserves_images_as_a_fallback(self):
        self.p['media_catalog'] = [{'id': 'MID-001', 'url': 'https://example.com/one.jpg', 'kind': 'image'}]
        with patch.object(creation.web, 'search_youtube', side_effect=ValueError('Unavailable')), \
             patch.object(creation.web, 'search_google', side_effect=store.Pending('No search key')):
            self.assertEqual(creation.youtube_results(self.p, 'clouds'), [])
        self.assertEqual(len(self.p['media_catalog']), 1)
        self.assertEqual(self.p['media_catalog'][0]['kind'], 'image')

    def test_scene_search_still_looks_for_videos_when_image_catalog_is_full(self):
        self.p['media_catalog'] = [{'id': f'MID-{i:03d}', 'url': f'https://example.com/{i}.jpg', 'kind': 'image'} for i in range(1, 4)]
        def download(url, output, **kwargs):
            output.parent.mkdir(parents=True, exist_ok=True); output.write_bytes(b'video fixture'); return output
        with patch.object(creation.web, 'search_youtube', return_value=[{'url': VIDEO, 'title': 'Cloud video'}]) as search, \
             patch.object(creation.web, 'search_google', return_value=[]), patch.object(creation.web, 'search_commons', return_value=[]), \
             patch.object(creation, 'ask', return_value={'media_id': 'MID-004', 'reason': 'Relevant moving footage'}), \
             patch.object(creation, 'snapshot'), patch.object(creation.web, 'download_asset', side_effect=download), \
             patch.object(creation.movie, 'validate_asset', return_value={'format': {'duration': '30'}, 'streams': [{'codec_type': 'video'}]}):
            chosen = creation.choose_asset(self.p, {'visual_query': 'clouds moving'})
        self.assertEqual(search.call_count, 1)
        self.assertEqual(chosen['kind'], 'video')
        self.assertEqual(chosen['url'], VIDEO)

    def test_footage_ledger_uses_rendered_source_times_and_does_not_change_narration(self):
        tools.setup()
        video = store.artifact(self.p, 'assets/source.mp4'); video.parent.mkdir(parents=True, exist_ok=True)
        creation.media.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=blue:s=108x192:r=30',
                            '-t', '3', '-an', '-c:v', 'libx264', str(video)])
        self.p['media_catalog'] = [{'id': 'MID-001', 'url': VIDEO, 'source': VIDEO, 'author': 'Example creator',
                                   'path': 'assets/source.mp4', 'kind': 'video', 'usage': 'unverified'}]
        self.p['sources'] = [{'id': f'REF-{i}', 'url': f'https://example.com/{i}'} for i in range(20)]
        for doc in (creation.R, creation.S, creation.N, creation.I): store.document(self.p, doc, '# Base document')
        bind_review(self.p)
        timeline = {'aspect': '9:16', 'scenes': [{'id': 'CENA-001', 'media': 'assets/source.mp4', 'start': 1.5, 'duration': 1.2}], 'tracks': []}
        canonical = creation_timeline.validate(timeline, store.folder(self.p))
        before = json.dumps(canonical, sort_keys=True)
        creation.record_footage(self.p, canonical)
        record = self.p['footage_usage'][0]
        self.assertEqual(record['source_url'], VIDEO)
        self.assertEqual(record['author'], 'Example creator')
        self.assertEqual(record['source_start'], 1.5)
        self.assertAlmostEqual(record['source_end'], 2.7)
        self.assertEqual(record['scene_id'], 'CENA-001')
        self.assertEqual(json.dumps(canonical, sort_keys=True), before)
        self.assertIn('04_trechos_utilizados.md', self.p['documents'])


    def test_resume_skips_previously_failed_source_and_searches_alternatives(self):
        p=self.p
        local=store.artifact(p,'assets/replacement.mp4');local.parent.mkdir(parents=True,exist_ok=True);local.write_bytes(b'video')
        p['media_catalog']=[{'id':'BAD','kind':'video','url':VIDEO},
            {'id':'GOOD','kind':'video','url':'upload://clip','path':'assets/replacement.mp4'}]
        p['substitutions']=[{'media_id':'BAD','reason':'download failed'}]
        def ask(project,stage,operation,schema,*args,**kwargs):
            return {'queries':['GTA VI analysis alternative']} if 'queries' in schema['properties'] else {'media_id':'GOOD','reason':'Related analysis'}
        with patch.object(creation,'ask',side_effect=ask),patch.object(creation,'youtube_results') as search,patch.object(creation.web,'download_asset') as download:
            chosen=creation.choose_asset(p,{'media_id':'BAD','visual_query':'GTA VI analysis'})
        self.assertEqual(chosen['id'],'GOOD');download.assert_not_called();self.assertTrue(search.called)
        self.assertGreater(p['footage_search_round'],0)


if __name__ == '__main__': unittest.main(verbosity=2)
