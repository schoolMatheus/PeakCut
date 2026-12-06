"""Channel learning uses recorded outcomes, not assumed success."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest.mock import patch

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-learn-'), DATABASE_URL='')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio import config, ctx, creators, creation, creation_store as store
from studio import creation_learning as learning


class Learning(unittest.TestCase):
    def test_learning_interface(self):
        result = subprocess.run(['node', 'tests/test_creation_learning_ui.js'], cwd=Path(__file__).resolve().parent.parent,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def setUp(self):
        config._kept.clear()
        self.scope = ctx.as_user('learningowner'); self.scope.__enter__()
        self.cid = creators.create({'name': 'Learning channel'})['id']
        store.save_memory(self.cid, {'niche': 'Games', 'confirmed': True})
        self.p = store.create(self.cid, {'theme': 'Test', 'duration': 60})

    def tearDown(self):
        self.scope.__exit__(None, None, None)

    def test_attempt_only_becomes_validated_for_the_exact_cycle(self):
        learning.note(self.p, 4, 'repair', 'Texto duplicado', 'Remover camada extra', cycle=2)
        learning.validate(self.p, 4, 'validated', cycle=1)
        self.assertEqual(self.p['learning_events'][0]['status'], 'attempted')
        learning.validate(self.p, 4, 'validated', cycle=2)
        self.assertEqual(self.p['learning_events'][0]['status'], 'validated')
        learning.validate(self.p, 4, 'approved', cycle=2)
        learning.sync(self.p)
        self.assertEqual(learning.read(self.cid)[0]['status'], 'approved')

    def test_duplicate_events_and_cross_project_lessons_consolidate(self):
        for _ in range(2):
            learning.note(self.p, 2, 'request', 'Abertura lenta', 'Abrir com ação')
            learning.sync(self.p)
        other = store.create(self.cid, {'theme': 'Other', 'duration': 60})
        learning.note(other, 2, 'request', 'Abertura lenta', 'Abrir com ação')
        learning.sync(other)
        rows = learning.read(self.cid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['occurrences'], 2)
        self.assertEqual(len(rows[0]['evidence']), 2)

    def test_current_context_is_stage_specific_bounded_and_does_not_rebind_research(self):
        original = copy.deepcopy(self.p['memory'])
        before, _, _ = creation.snapshot(self.p, 1, 'Plan')
        self.assertNotIn('Buscar fonte primária', before)
        learning.note(self.p, 1, 'research', 'Faltou confirmação', 'Buscar fonte primária', status='validated')
        learning.note(self.p, 4, 'repair', 'Texto extra', 'Remover camada')
        learning.sync(self.p)
        prompt, _, _ = creation.snapshot(self.p, 1, 'Plan')
        self.assertIn('Buscar fonte primária', prompt)
        self.assertNotIn('Remover camada', prompt)
        self.assertEqual(self.p['memory'], original)
        self.assertLessEqual(len(json.dumps(learning.context(self.cid, 1), ensure_ascii=False)), 14000)

    def test_stage_revisions_are_audited_and_recovery_is_stable(self):
        for stage, name in [(1, creation.R), (2, creation.S), (3, creation.N), (4, creation.P), (5, creation.F)]:
            store.document(self.p, name, creation._json_doc('Primeira versão', {}))
            store.document(self.p, name, creation._json_doc('Melhoria documentada', {}))
        self.assertEqual({r['stage'] for r in learning.read(self.cid)}, {1, 2, 3, 4, 5})
        self.assertTrue(all(r['status'] == 'observed' for r in learning.read(self.cid)))
        learning.recover(self.cid)
        path = store.channel_dir(self.cid) / 'learning.json'
        content = path.read_bytes()
        self.assertTrue(any(e['documents'].get(creation.S, {}).get('revision') == 1
                            for r in learning.read(self.cid) for e in r['evidence']))
        learning.recover(self.cid)
        self.assertEqual(content, path.read_bytes())

    def test_preferences_deduplicate_and_validation_does_not_promote_old_attempts(self):
        preference = {'key': 'feedback', 'value': 'Abertura mais rápida', 'status': 'declared'}
        store.save_memory(self.cid, {'preferences': [preference, preference]})
        self.assertEqual(len(store.memory(self.cid)['preferences']), 1)
        learning.note(self.p, 4, 'repair', 'Problema', 'Primeira tentativa', cycle=1)
        learning.supersede(self.p, 4)
        learning.note(self.p, 4, 'repair', 'Problema', 'Segunda tentativa', cycle=2)
        learning.validate(self.p, 4, 'approved', cycle=2)
        self.assertEqual([v['status'] for v in self.p['learning_events']], ['superseded', 'approved'])

    def test_context_budget_with_many_large_lessons(self):
        for n in range(30):
            learning.note(self.p, 1, 'test', str(n) + 'a' * 1000, 'b' * 2000, status='validated')
        learning.sync(self.p)
        selected = learning.context(self.cid, 1)
        self.assertLessEqual(len(json.dumps(selected, ensure_ascii=False)), 14000)
        self.assertLessEqual(len(selected['lessons']), 8)

    def test_memory_saves_preserve_learning_and_other_channels_do_not_see_it(self):
        learning.note(self.p, 3, 'voice', 'Voz inadequada', 'Nova interpretação')
        learning.sync(self.p)
        store.save_memory(self.cid, {'preferences': []})
        self.assertTrue(store.memory(self.cid)['learnings'])
        other = creators.create({'name': 'Other'})['id']
        self.assertEqual(learning.read(other), [])
        with ctx.as_user('someoneelse'):
            with self.assertRaises(FileNotFoundError):
                learning.read(self.cid)

    def test_historical_feedback_recovery_is_idempotent_and_never_assumes_approval(self):
        self.p['feedback'] = [{'text': 'Melhorar abertura', 'revision': 1, 'at': 123}]
        store.save(self.p)
        learning.recover(self.cid); learning.recover(self.cid)
        rows = learning.read(self.cid)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'observed')
        self.assertTrue(rows[0]['evidence'][0]['historical'])
        self.p.update(revision=10, voice_take=7)
        store.save(self.p)
        learning.recover(self.cid)
        self.assertEqual(len(learning.read(self.cid)), 1)

    def test_script_validation_does_not_approve_earlier_generation(self):
        learning.note(self.p, 2, 'feedback', 'Abertura fraca', 'Primeira tentativa', cycle=1)
        creation.invalidate(self.p, 2)
        creation.invalidate(self.p, 2)
        learning.note(self.p, 2, 'feedback', 'Abertura fraca', 'Nova proposta', cycle=2)
        learning.validate(self.p, 2, 'validated')
        self.assertEqual([v['status'] for v in self.p['learning_events']], ['attempted', 'validated'])

    def test_second_repair_before_render_does_not_validate_the_first(self):
        self.p.update(integrated={'scenes': [{'id': 'CENA-001', 'description': 'Original'}], 'tracks': []})
        fixes = [{'document': 'Primeira correção', 'scenes': [{'id': 'CENA-001', 'description': 'A'}]},
                 {'document': 'Primeira correção', 'scenes': [{'id': 'CENA-001', 'description': 'A'}]}]
        with patch.object(creation, 'ask', side_effect=fixes):
            creation.repair_render(self.p, {'code': 'timeline_invalid'})
            creation.repair_render(self.p, {'code': 'timeline_invalid'})
        self.p['revision'] += 1
        learning.validate(self.p, 4, 'validated')
        self.assertEqual([v['status'] for v in self.p['learning_events'] if v['kind'] == 'repair'],
                         ['superseded', 'validated'])

    def test_identical_archived_revisions_keep_both_sources(self):
        text = creation._json_doc('Mesma revisão', {'audiovisual': {'ok': True, 'parts': []}})
        store.document(self.p, creation.P, text)
        store.document(self.p, creation.P, text)
        learning.recover(self.cid)
        reviews = [r for r in learning.read(self.cid) if r['kind'] == 'historical_review']
        self.assertEqual(len(reviews), 1)
        self.assertEqual({e['documents'][creation.P]['revision'] for e in reviews[0]['evidence']}, {1, 2})
        self.assertEqual(reviews[0]['status'], 'validated')

    def test_replacement_feedback_before_new_render_supersedes_the_old_attempt(self):
        self.p.update(status='waiting_feedback', timeline={'scenes': []}, integrated={'scenes': [], 'tracks': []})
        with patch.object(creation, 'ask', return_value={'needs_clarification': False, 'restart_stage': 4, 'changes': 'Ajustar imagem'}), \
             patch.object(creation, 'apply_visual_changes'):
            creation.feedback(self.p, 'Primeiro pedido')
            self.p['status'] = 'pending'
            creation.feedback(self.p, 'Pedido substituto')
        self.p['revision'] += 1
        learning.validate(self.p, 4, 'approved')
        self.assertEqual([v['status'] for v in self.p['learning_events'] if v['kind'] == 'feedback'],
                         ['superseded', 'approved'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
