import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import creation,creation_review_recovery as recovery,creation_store as store

class Recovery(unittest.TestCase):
    def test_spelling_changes_words_without_touching_voice_or_timing(self):
        words=[{'w':'mesmo','s':0,'e':1},{'w':'humor','s':1,'e':2}]
        p={'single_narration':{'sha256':'voice'},'caption_timeline':{'scenes':[{'id':'A','caption':'mesmo rumor','caption_words':words,
            'caption_alignment':{'audio_sha256':'voice','source_words_sha256':'source'}}]}}
        self.assertTrue(recovery.fix_spelling(p))
        fixed=p['caption_overrides']['A']['words']
        self.assertEqual(fixed[1],{'w':'rumor','s':1,'e':2})
        self.assertEqual(p['single_narration'],{'sha256':'voice'})
        self.assertEqual(words[1]['w'],'humor')

    def test_resume_repairs_saved_report_before_rendering(self):
        p={'integrated':{'scenes':[]},'failed_pilot_review':{'parts':[{'issues':['Wrong clip']} ]}}
        def repair(project,issue):
            self.assertEqual(issue['code'],'saved_audiovisual_review')
            project['integrated']['scenes']=[{'id':'A'}]
        with patch.object(creation,'announce'),patch.object(creation,'repair_render',side_effect=repair),patch.object(store,'save'):
            self.assertTrue(recovery.recover(p))
        self.assertNotIn('failed_pilot_review',p)

    def test_unchanged_repair_does_not_start_another_identical_render(self):
        p={'integrated':{'scenes':[{'id':'A','media_id':'SAME'}]},'failed_pilot_review':{'parts':[]}}
        def metadata_only(project,issue):project['integrated']['scenes'][0]['description']='Different explanation, same video'
        with patch.object(creation,'announce'),patch.object(creation,'repair_render',side_effect=metadata_only):
            with self.assertRaisesRegex(store.Pending,'não foi renderizado novamente'):recovery.recover(p)

if __name__=='__main__':unittest.main()
