"""Research coverage and compact prompts, without paid services."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-research-'), DATABASE_URL='')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import ctx, config, creators, creation, creation_store as store


def evidence(ref='REF-001', url='https://primary.example/report'):
    return {'id': ref, 'url': url, 'title': 'Cloud evidence', 'summary': 'Clouds reflect light.',
            'facts': ['Clouds reflect light.'], 'limitations': '', 'images': [], 'content_hash': ref,
            'access': 'page_text', 'read_characters': 100, 'available_characters': 100}


def review(status='confirmed', primary=True, queries=None):
    return {'questions': [{'question': 'Why are clouds white?', 'claims': ['CLAIM-001']}],
            'claims': [{'id': 'CLAIM-001', 'text': 'Clouds reflect light.', 'status': status,
                        'evidence': [{'reference': 'REF-001', 'origin': 'Original study', 'primary': primary}],
                        'reason': 'Direct observation.'}], 'queries': queries or []}


class ResearchContext(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.scope = ctx.as_user('researchcontext'); self.scope.__enter__()
        cid = creators.create({'name': 'Research context'})['id']
        store.save_memory(cid, {'niche': 'Science', 'confirmed': True})
        self.p = store.create(cid, {'theme': 'Why are clouds white?', 'duration': 70})
        self.p['sources'] = [evidence()]

    def tearDown(self):
        self.scope.__exit__(None, None, None)

    def test_public_research_activity_has_counts_without_source_content(self):
        self.p['research_progress'] = {'extra_rounds': 1, 'attempted': ['https://private.example/a'],
            'batches': [{'queries': ['one', 'two'], 'searched': ['one'], 'complete': True},
                        {'queries': ['three'], 'searched': []}]}
        activity = store.public(self.p)['research_activity']
        self.assertEqual(activity, {'queries_done': 1, 'queries_total': 3, 'sources_checked': 1,
                                    'sources_kept': 1, 'round': 2})
        self.assertNotIn('https://', json.dumps(activity))
        self.p.pop('research_progress')
        self.assertEqual(store.public(self.p)['research_activity']['queries_total'], 0)

    def test_large_archive_is_preserved_but_not_sent_to_script_or_narration(self):
        p = self.p
        p['media_catalog'] = [{'id': f'MID-{i:03}', 'url': f'https://example.com/{i}.png',
                               'description': 'Unrelated promotional banner ' + 'x' * 500, 'kind': 'image'} for i in range(1000)]
        p['media_catalog'].append({'id': 'MID-1001', 'url': 'https://example.com/cloud.mp4',
                                   'description': 'Cloud evidence', 'kind': 'video', 'author': 'Weather lab'})
        p['sources'][0]['images'] = copy.deepcopy(p['media_catalog'][:300])
        original = creation._json_doc('# Research\nClouds reflect light.', {'references': p['sources'], 'media': p['media_catalog']})
        item = store.document(p, creation.R, original)
        before = copy.deepcopy(p)
        with patch.object(creation, 'require_research'):
            prompt, meta, _ = creation.snapshot(p, 2, 'Write script')
        self.assertLess(len(prompt), 65000)
        self.assertIn('Clouds reflect light', prompt)
        self.assertIn('MID-1001', prompt)
        self.assertEqual(p, before)
        self.assertEqual(store.artifact(p, item['path']).read_text(encoding='utf8'), original)
        self.assertEqual(meta['input_revisions'][creation.R]['sha256'], item['sha256'])
        store.document(p, creation.S, creation._json_doc('Speak calmly.', {'scenes': [{'id': 'CENA-001', 'references': ['REF-001']}]}))
        with patch.object(creation, 'require_research'):
            spoken, _, _ = creation.snapshot(p, 3, 'Narrate')
        self.assertNotIn('MID-1001', spoken)
        self.assertIn('Speak calmly', spoken)

    def test_asset_selection_sends_relevant_options_and_preserves_catalog(self):
        p = self.p
        store.document(p, creation.R, '# Research')
        store.document(p, creation.S, '# Script')
        store.document(p, creation.N, '# Narration')
        store.document(p, creation.I, '# Integrated')
        options = [{'id': f'MID-{i:03}', 'url': f'https://example.com/{i}', 'description': 'Unrelated banner', 'kind': 'image'} for i in range(500)]
        options.append({'id': 'MID-501', 'url': 'https://example.com/clouds', 'description': 'Clouds reflecting light', 'kind': 'video'})
        with patch.object(creation, 'require_research'):
            prompt, _, _ = creation.snapshot(p, 4, 'Select media', {'specification': {'visual_query': 'clouds reflecting light'}, 'options': options})
        self.assertLess(len(prompt), 50000)
        self.assertIn('MID-501', prompt)
        self.assertEqual(len(options), 501)

    def test_review_requires_real_ids_and_independent_origins(self):
        from studio import creation_research as research
        invalid = review(); invalid['claims'][0]['evidence'][0]['reference'] = 'REF-999'
        with self.assertRaises(store.Pending): research.validate_review(self.p, invalid)
        weak = research.validate_review(self.p, review(primary=False))
        self.assertEqual(weak['claims'][0]['status'], 'uncertain')
        self.p['sources'].append(evidence('REF-002', 'https://secondary.example/reprint'))
        copied = review(primary=False)
        copied['claims'][0]['evidence'].append({'reference': 'REF-002', 'origin': 'Original study', 'primary': False})
        self.assertEqual(research.validate_review(self.p, copied)['claims'][0]['status'], 'uncertain')
        copied['claims'][0]['evidence'][1]['origin'] = 'Independent report'
        self.assertEqual(research.validate_review(self.p, copied)['claims'][0]['status'], 'confirmed')

    def test_few_sources_can_advance_without_user_decision(self):
        def ask(p, stage, operation, schema, extra=None):
            if operation.startswith('Planejar'): return {'queries': ['cloud science'], 'media_queries': []}
            if operation.startswith('Revisar cobertura'): return review()
            raise AssertionError(operation)
        with patch.object(creation, 'ask', side_effect=ask), patch.object(creation.web, 'search_google', return_value=[]), patch.object(creation.web, 'search_youtube', return_value=[]):
            creation.research(self.p)
        self.assertEqual(self.p['stage'], 2)
        self.assertEqual(self.p['status'], 'running')
        creation.require_research(self.p)
        self.assertEqual(len(self.p['sources']), 1)
        saved = store.read_documents(self.p, [creation.R])[creation.R]
        self.assertIn('CLAIM-001', saved)
        # Replacing the current research document invalidates the review.
        store.document(self.p, creation.R, '# Changed research')
        with self.assertRaises(store.Pending): creation.require_research(self.p)

    def test_missing_evidence_triggers_only_two_rounds_even_after_resume(self):
        calls = []
        def ask(p, stage, operation, schema, extra=None):
            if operation.startswith('Planejar'): return {'queries': ['initial'], 'media_queries': []}
            if operation.startswith('Revisar cobertura'):
                calls.append(operation)
                return review(status='uncertain', primary=False, queries=['targeted gap'])
            raise AssertionError(operation)
        with patch.object(creation, 'ask', side_effect=ask), patch.object(creation.web, 'search_google', return_value=[]) as search, patch.object(creation.web, 'search_youtube', return_value=[]):
            creation.research(self.p)
            self.assertEqual(self.p['stage'], 2)
            self.assertEqual(self.p['research_review']['claims'][0]['status'], 'uncertain')
            before = search.call_count
            creation.research(store.get(self.p['creator'], self.p['id']))
            self.assertEqual(search.call_count, before)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.p['research_progress']['extra_rounds'], 2)

    def test_review_context_is_bounded_and_finds_a_relevant_late_fact(self):
        from studio import creation_context as views
        sources = []
        for i in range(20):
            src = evidence(f'REF-{i:03}', f'https://example.com/{i}')
            src.update(summary='s' * 2000, limitations='l' * 1600,
                       facts=['Peripheral ' + 'f' * 790 for _ in range(12)] + ['Clouds are white because they scatter light.'])
            sources.append(src)
        self.p['sources'] = sources
        prompt, _, _ = creation.snapshot(self.p, 1, 'Revisar cobertura', {'consulted_sources': sources})
        self.assertLess(len(prompt), 200000)
        self.assertIn('Clouds are white because they scatter light', prompt)
        self.assertEqual(len(self.p['sources'][0]['facts']), 13)

    def test_total_source_context_stays_bounded_with_a_large_legacy_archive(self):
        sources = []
        for i in range(100):
            src = evidence(f'REF-{i:03}', f'https://example.com/{i}/' + 'q' * 1900)
            src.update(title='t' * 400, author='a' * 300, summary='s' * 2000,
                       limitations='l' * 1600, facts=['Fact ' + 'f' * 800] * 20)
            sources.append(src)
        prompt, _, _ = creation.snapshot(self.p, 1, 'Revisar cobertura', {'consulted_sources': sources})
        self.assertLess(len(prompt), 200000)
        self.assertEqual(len(sources), 100)

    def test_malformed_review_is_a_technical_pending_state(self):
        from studio import creation_research as research
        for field in ('claims', 'questions'):
            invalid = review(); invalid[field] = ['Not an object']
            with self.assertRaises(store.Pending): research.validate_review(self.p, invalid)

    def test_failed_complementary_search_retries_same_round_after_resume(self):
        def ask(p, stage, operation, schema, extra=None):
            return review(status='uncertain', primary=False, queries=['targeted'])
        calls = []
        def search(query, settings, **kw):
            calls.append(query)
            if len(calls) == 1: raise store.Pending('Search temporarily offline')
            return []
        with patch.object(creation, 'ask', side_effect=ask), patch.object(creation.web, 'search_google', side_effect=search), patch.object(creation.web, 'search_youtube', return_value=[]):
            with self.assertRaises(store.Pending): creation.research(self.p)
            resumed = store.get(self.p['creator'], self.p['id'])
            self.assertEqual(resumed['research_progress']['extra_rounds'], 1)
            creation.research(resumed)
        self.assertEqual(resumed['stage'], 2)
        self.assertEqual(calls.count('targeted'), 2)  # successful identical queries use the real cache
        self.assertEqual(resumed['research_progress']['extra_rounds'], 2)

    def test_new_review_restarts_old_narration_at_script_before_using_old_claims(self):
        p = self.p
        for name in (creation.R, creation.S): store.document(p, name, '# Old claims')
        p.update(stage=3, status='ready')
        store.save(p)
        visited = []
        def reviewed(project, advance=True):
            from creation_fixtures import bind_review
            bind_review(project)
            store.save(project)
        def script(project):
            visited.append('script')
            project['status'] = 'pending'
        with patch.object(creation.evidence, 'research', side_effect=reviewed), patch.object(creation, 'script', side_effect=script), patch.object(creation, 'narration', side_effect=AssertionError('Old narration reused')):
            creation.run(p['creator'], p['id'])
        self.assertEqual(visited, ['script'])
        self.assertEqual(store.get(p['creator'], p['id'])['stage'], 2)

    def test_interrupted_re_review_never_becomes_current_with_old_document(self):
        from studio import creation_research as research
        from creation_fixtures import bind_review
        p = self.p
        store.document(p, creation.R, '# Previous research')
        bind_review(p)
        p['sources'].append(evidence('REF-002', 'https://example.com/new'))
        store.save(p)
        with patch.object(creation, 'ask', return_value=review(status='uncertain', primary=False, queries=['gap'])), patch.object(creation.web, 'search_google', side_effect=store.Pending('Offline')):
            with self.assertRaises(store.Pending): creation.research(p)
        resumed = store.get(p['creator'], p['id'])
        self.assertFalse(research.current(resumed))

    def test_current_new_review_cannot_reuse_script_bound_to_previous_evidence(self):
        from creation_fixtures import bind_review
        p = self.p
        for name in (creation.R, creation.S): store.document(p, name, '# Old claims')
        bind_review(p)
        p.update(stage=3, status='ready', script_research_fingerprint='older-evidence')
        store.save(p)
        visited = []
        def script(project):
            visited.append('script'); project['status'] = 'pending'
        with patch.object(creation, 'script', side_effect=script), patch.object(creation, 'narration', side_effect=AssertionError('Old narration reused')):
            creation.run(p['creator'], p['id'])
        self.assertEqual(visited, ['script'])

    def test_color_preview_preserves_script_and_voice_after_instruction_update(self):
        from creation_fixtures import bind_review
        from studio import creation_research as research
        p = self.p
        store.document(p, creation.R, '# Approved research')
        bind_review(p)
        p.update(stage=4, status='ready', script_research_fingerprint=p['research_review_fingerprint'],
                 narration={'lines': [{'text': 'Approved voice'}]}, single_narration={'sha256': 'approved-audio'})
        store.save(p)
        visited=[]
        def pilot(project):
            visited.append('pilot'); project['status']='waiting_captions'
        with patch.object(research,'current',return_value=False), patch.object(research,'research',side_effect=AssertionError('Research repeated')), patch.object(creation,'snapshot'), patch.object(creation,'pilot',side_effect=pilot):
            creation.run(p['creator'],p['id'])
        saved=store.get(p['creator'],p['id'])
        self.assertEqual(visited,['pilot'])
        self.assertEqual(saved['single_narration'],p['single_narration'])
        self.assertEqual(saved['stage'],4)

    def test_source_collection_stops_at_the_saved_budget_for_each_round(self):
        p = self.p; p['sources'] = []
        reviews = []
        def ask(project, stage, operation, schema, extra=None):
            if operation.startswith('Planejar'): return {'queries': ['initial'], 'media_queries': []}
            if operation.startswith('Resumir'):
                return {'relevant': True, 'summary': 'Cloud evidence', 'facts': ['Clouds scatter light.'], 'limitations': ''}
            reviews.append(operation)
            return review(status='uncertain', primary=False, queries=[f'gap-{len(reviews)}'])
        def search(query, settings, **kw):
            return [{'url': f'https://example.com/{query}/{i}'} for i in range(40)]
        def read(url):
            return {'url': url, 'title': 'Clouds', 'text': 'Clouds scatter light.', 'access': 'page_text',
                    'content_hash': creation.instructions.digest(url), 'images': []}
        with patch.object(creation, 'ask', side_effect=ask), patch.object(creation.web, 'search_google', side_effect=search), patch.object(creation.web, 'search_youtube', return_value=[]), patch.object(creation.web, 'read_source', side_effect=read):
            creation.research(p)
        self.assertEqual(len(p['sources']), 20)
        self.assertEqual([b['added'] for b in p['research_progress']['batches']], [8, 6, 6])
        self.assertEqual(p['status'], 'running')
        self.assertTrue(all(store.artifact(p, source['raw_path']).is_file() for source in p['sources']))

    def test_user_video_reference_is_preserved_as_media_without_a_transcript(self):
        p = self.p; p['sources'] = []
        video = 'https://www.youtube.com/watch?v=abcdefghijk'
        p['references'] = [video, 'https://example.com/report']
        def ask(project, stage, operation, schema, extra=None):
            if operation.startswith('Planejar'): return {'queries': ['initial'], 'media_queries': []}
            if operation.startswith('Resumir'):
                return {'relevant': True, 'summary': 'Clouds scatter light.', 'facts': ['Clouds scatter light.'], 'limitations': ''}
            return review()
        def read(url):
            if 'youtube.com' in url: raise ValueError('No transcript')
            return {'url': url, 'title': 'Clouds', 'text': 'Clouds scatter light.', 'access': 'page_text',
                    'content_hash': 'report', 'images': []}
        with patch.object(creation, 'ask', side_effect=ask), patch.object(creation.web, 'search_google', return_value=[]), patch.object(creation.web, 'search_youtube', return_value=[]), patch.object(creation.web, 'read_source', side_effect=read):
            creation.research(p)
        self.assertEqual(len(p['sources']), 1)
        self.assertTrue(p.get('media_catalog'), 'The video reference must remain available as media')
        self.assertEqual(p['media_catalog'][0]['url'], video)
        self.assertEqual(p['media_catalog'][0]['kind'], 'video')

    def test_invalid_review_never_silently_approves(self):
        with patch.object(creation, 'ask', return_value={'document': 'Not a review'}), patch.object(creation.web, 'search_google', return_value=[]), patch.object(creation.web, 'search_youtube', return_value=[]):
            with self.assertRaises(store.Pending): creation.research(self.p)
        self.assertNotIn('research_review', self.p)


if __name__ == '__main__':
    unittest.main(verbosity=2)
