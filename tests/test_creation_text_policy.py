"""Creation never adds a second subtitle or commentary box."""
import copy
import os
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ['PEAKCUT_DATA']=tempfile.mkdtemp(prefix='pc-text-rule-')
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import creation

class TextPolicy(unittest.TestCase):
    def test_script_discards_ai_comment_boxes_but_keeps_title_and_narration(self):
        scene={'text':'Título','template_id':'lower_third_v1','overlays':[{'text':'Comentário','template_id':'lower_third_v1'}],
            'references':['REF-1'],'motion':'none','transition':'cut','fit':'contain','duration':5,'narration_plan':'Fala aprovada'}
        result={'document':'Roteiro','scenes':[scene],'tracks':[], 'opening_card': {
            'alternatives':[{'speech':'Fala aprovada','visual':'Trecho contextual','reason':'Pergunta concreta','references':['REF-1']} for _ in range(3)],
            'selected':0,'selection_reason':'Contextual','payoff_scene_id':'CENA-001','cta':'','cta_scene_id':'','hypothesis':'Testar abertura'}}
        p={'research_review':{'claims':[{'status':'confirmed','evidence':[{'reference':'REF-1'}]}]},'research_review_fingerprint':'review'}
        with patch.object(creation,'announce'),patch.object(creation,'ask',return_value=result),patch.object(creation.store,'document'),patch.object(creation.store,'save'):
            creation.script(p)
        saved=p['script']['scenes'][0]
        self.assertFalse(saved.get('overlays'))
        self.assertEqual(saved['template_id'],'title_pop_v1')
        self.assertEqual(saved['narration_plan'],'Fala aprovada')

    def test_policy_cleans_legacy_and_canonical_without_changing_audio(self):
        from studio.creation_policy import clean_text_layers
        legacy={'scenes':[{'text':'Título','overlays':[{'text':'Comentário'}],'audio':'voice.mp3'}]}
        before=copy.deepcopy(legacy)
        cleaned=clean_text_layers(legacy)
        self.assertFalse(cleaned['scenes'][0].get('overlays'));self.assertEqual(legacy,before)
        canonical={'tracks':[{'type':'text','clips':[{'id':'TITLE-1','templateId':'title_pop_v1','text':'Título'},
            {'id':'OVERLAY-1-2','templateId':'lower_third_v1','text':'Comentário'}]},
            {'type':'captions','clips':[{'text':'Fala'}]},{'type':'audio','clips':[{'assetId':'voice'}]}]}
        cleaned=clean_text_layers(canonical)
        self.assertEqual(len(cleaned['tracks'][0]['clips']),1)
        self.assertEqual(cleaned['tracks'][1:],canonical['tracks'][1:])

    def test_preview_gate_also_cleans_default_caption_style(self):
        from studio import creation_previews
        timeline={'scenes':[{'text':'Título','overlays':[{'text':'Comentário'}]}]}
        result=creation_previews.prepare_captions({'caption_style':'segment_v1'},timeline)
        self.assertFalse(result['scenes'][0].get('overlays'))
        self.assertTrue(timeline['scenes'][0]['overlays'])

    def test_export_rejects_previously_approved_commentary_layer(self):
        timeline={'tracks':[{'type':'text','clips':[{'id':'OVERLAY-1-2','text':'Comentário'}]}]}
        with patch.object(creation.movie,'render') as renderer:
            with self.assertRaisesRegex(creation.store.Pending,'caixa de texto extra'):
                creation.finalize({'timeline':timeline,'revision':1,'approved_revision':1})
            renderer.assert_not_called()

if __name__=='__main__':unittest.main()
