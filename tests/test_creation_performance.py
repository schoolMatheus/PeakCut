"""Manual results stay private and never change production approvals."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-perf-'), DATABASE_URL='', PEAKCUT_FETCH_MODEL='0', PEAKCUT_UPDATE_CHECK='0')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import ctx, creators, creation_store as store
from studio import creation_performance as perf


class Performance(unittest.TestCase):
    def setUp(self):
        self.user = ctx.as_user('perfowner01')
        self.user.__enter__()
        self.cid = creators.create({'name': 'Results'})['id']
        self.p = store.create(self.cid, {'theme': 'A question'})

    def tearDown(self):
        self.user.__exit__(None, None, None)

    def record(self, **changes):
        return {'window_hours': 20, 'duration_seconds': 73, 'source': 'YouTube Studio',
                'group': 'GTA mechanics', 'metrics': {'views': 251, 'engaged_views': 125,
                'likes': 11, 'stayed_pct': 54.1, 'avg_view_seconds': 38}, **changes}

    def test_missing_zero_and_percentage_over_100(self):
        row = perf.observe(self.cid, self.p['id'], self.record(metrics={'comments': 0, 'avg_view_pct': 120}))
        self.assertEqual(row['metrics']['comments'], 0)
        self.assertIsNone(row['metrics']['views'])
        self.assertEqual(row['metrics']['avg_view_pct'], 120)

    def test_invalid_numbers_and_unknown_fields(self):
        for value in [True, -1, float('nan'), float('inf'), '12']:
            with self.assertRaises(ValueError):
                perf.observe(self.cid, self.p['id'], self.record(metrics={'views': value}))
        with self.assertRaises(ValueError):
            perf.observe(self.cid, self.p['id'], self.record(metrics={'stayed_pct': 101}))
        with self.assertRaises(ValueError):
            perf.observe(self.cid, self.p['id'], self.record(metrics={'views': 2.5}))

    def test_experiment_is_versioned_and_approvals_survive(self):
        before = store.get(self.cid, self.p['id'])
        perf.experiment(self.cid, self.p['id'], {'variable': 'opening', 'hypothesis': 'Immediate question', 'variant': 'Question'})
        first = perf.observe(self.cid, self.p['id'], self.record())
        perf.experiment(self.cid, self.p['id'], {'variable': 'duration', 'hypothesis': 'Shorter explanation', 'variant': '45s'})
        data = perf.report(self.cid, self.p['id'])
        self.assertEqual(data['observations'][0]['experiment']['variable'], 'opening')
        self.assertEqual(first['ratios']['likes_per_engaged_views_pct'], 8.8)
        self.assertEqual(store.get(self.cid, self.p['id']), before)

    def test_comparison_requires_equal_window_platform_and_group(self):
        other = store.create(self.cid, {'theme': 'Other'})
        perf.observe(self.cid, other['id'], self.record(window_hours=24))
        perf.observe(self.cid, self.p['id'], self.record())
        self.assertEqual(perf.report(self.cid, self.p['id'])['comparisons'], [])
        perf.observe(self.cid, other['id'], self.record(group='Another topic'))
        self.assertEqual(perf.report(self.cid, self.p['id'])['comparisons'], [])
        other['platform'] = 'Another platform';store.save(other)
        perf.observe(self.cid, other['id'], self.record())
        self.assertEqual(perf.report(self.cid, self.p['id'])['comparisons'], [])
        other['platform'] = self.p['platform'];store.save(other)
        perf.observe(self.cid, other['id'], self.record())
        self.assertEqual(len(perf.report(self.cid, self.p['id'])['comparisons']), 1)

    def test_learning_needs_explicit_confirmation_and_account_isolation(self):
        row = perf.observe(self.cid, self.p['id'], self.record())
        with self.assertRaises(ValueError):
            perf.confirm(self.cid, self.p['id'], {'text': 'Prefer questions', 'observation_ids': [row['id']]})
        perf.confirm(self.cid, self.p['id'], {'text': 'Prefer questions', 'observation_ids': [row['id']], 'confirm': True})
        self.assertEqual(store.memory(self.cid)['preferences'][-1]['status'], 'confirmed')
        with ctx.as_user('perfother01'):
            with self.assertRaises(FileNotFoundError):
                perf.report(self.cid, self.p['id'])

    def test_opening_card_requires_real_references_and_scene_ids(self):
        from studio.creation_opening import validate
        from studio.creation_prompts import Pending
        card = {'alternatives': [{'speech': 'Por quê?', 'visual': 'Trecho contextual', 'reason': 'Pergunta',
                 'references': ['REF-1']} for _ in range(3)], 'selected': 0, 'selection_reason': 'Clareza',
                 'payoff_scene_id': 'CENA-001', 'cta': '', 'cta_scene_id': '', 'hypothesis': 'Testar pergunta'}
        import copy
        for changes in [None, {'selected': 3}, {'selected': True}, {'payoff_scene_id': 'missing'},
                        {'cta': 'Comente', 'cta_scene_id': 'missing'}, {'alternatives': []}]:
            with self.assertRaises(Pending):
                validate(None if changes is None else {**card, **changes}, [{'id': 'CENA-001'}], {'REF-1'})
        bad = copy.deepcopy(card); bad['alternatives'][0]['references'] = ['fake']
        with self.assertRaises(Pending):
            validate(bad, [{'id': 'CENA-001'}], {'REF-1'})
        self.assertEqual(validate(card, [{'id': 'CENA-001'}], {'REF-1'})['selected'], 0)

    def test_routes_validate_input_csrf_and_owner(self):
        from fastapi.testclient import TestClient
        from studio import server, config, auth
        with patch.object(config, 'ACCOUNTS', False), TestClient(server.app, base_url='http://localhost') as client:
            with ctx.as_user(auth.local_user().id):
                cid = creators.create({'name': 'API results'})['id']
                p = store.create(cid, {'theme': 'API'})
            url = f'/api/creation/projects/{cid}/{p["id"]}/performance'
            self.assertEqual(client.get(url).status_code, 200)
            self.assertEqual(client.post(url+'/observe', json=self.record(), headers={'Origin': 'https://foreign.example'}).status_code, 403)
            response = client.post(url+'/observe', json=self.record(), headers={'Origin': 'http://localhost'})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(len(client.get(url).json()['observations']), 1)
            self.assertEqual(client.get(f'/api/creation/projects/{self.cid}/{self.p["id"]}/performance').status_code, 404)
            self.assertEqual(client.post(url+'/observe', json=self.record(metrics={'views': -2}), headers={'Origin': 'http://localhost'}).status_code, 400)


if __name__ == '__main__':
    unittest.main()
