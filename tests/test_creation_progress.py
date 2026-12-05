"""Progress follows recorded work and never completes on elapsed time alone."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import creation_store as store

class Progress(unittest.TestCase):
    def test_media_progress_counts_only_available_files_and_reports_bytes(self):
        import tempfile
        from unittest.mock import patch
        from studio import creation_media_progress as media
        with tempfile.TemporaryDirectory() as temp:
            file=Path(temp)/'clip.mp4';file.write_bytes(b'clip')
            p={'stage':4,'status':'running','integrated':{'scenes':[{'media_id':'A'},{'media_id':'B'}]},
               'media_catalog':[{'id':'A','path':'clip.mp4'},{'id':'B'}]}
            with patch.object(store,'save'),patch.object(store,'artifact',return_value=file),patch.object(media.ctx,'bind',side_effect=lambda fn:fn):
                media.update(p,'searching',current=2,attempt=3)
                self.assertEqual(p['media_progress']['ready'],1)
                self.assertEqual(p['media_progress']['total'],2)
                media.download_callback(p)({'status':'finished','downloaded_bytes':1024,'total_bytes':2048})
                self.assertEqual(p['media_progress']['downloaded_bytes'],1024)
                self.assertEqual(p['media_progress']['phase'],'preparing')
                self.assertEqual(store.public(p)['media_progress']['current'],2)

    def test_render_completion_explains_that_review_is_still_pending(self):
        from unittest.mock import patch
        from studio import creation
        p=self.project(4)
        with patch.object(creation,'check'),patch.object(store,'save'):
            creation.render_progress(p)({'phase':'complete','progress':1})
        self.assertIn('revisão',p['message'])
        self.assertNotIn('100%',p['message'])

    def project(self,stage=1,status='running',**extra):
        return {'stage':stage,'status':status,'revision':2,'documents':{},**extra}

    def test_sources_and_documents_advance_without_a_timer(self):
        self.assertEqual(store.public(self.project())['progress']['percent'],0)
        self.assertEqual(store.public(self.project(source_count=10))['progress']['percent'],7)
        self.assertEqual(store.public(self.project(source_count=25))['progress']['percent'],14)
        self.assertEqual(store.public(self.project(2))['progress']['percent'],20)

    def test_only_reviewed_speech_counts_as_completed(self):
        p=self.project(3,documents={'03_direcao_narracao.md':{}},narration={'lines':[
            {'audio':'a.mp3','review':{'ok':True}}, {'audio':'b.mp3'}]})
        self.assertEqual(store.public(p)['progress']['percent'],52)

    def test_render_progress_belongs_to_current_stage_and_revision(self):
        event={'stage':4,'revision':2,'phase':'visual','progress':.5}
        self.assertEqual(store.public(self.project(4,render_progress=event))['progress']['percent'],69)
        self.assertEqual(store.public(self.project(5,render_progress=event))['progress']['percent'],80)
        self.assertEqual(store.public(self.project(4,revision=3,render_progress=event))['progress']['percent'],60)

    def test_approval_and_final_review_are_required_for_completion(self):
        self.assertEqual(store.public(self.project(4,'waiting_feedback'))['progress']['percent'],80)
        event={'stage':5,'revision':2,'phase':'complete','progress':1}
        self.assertEqual(store.public(self.project(5,render_progress=event))['progress']['percent'],98)
        self.assertEqual(store.public(self.project(5,'done',render_progress=event))['progress']['percent'],100)
        self.assertEqual(store.public(self.project(1,'waiting_niche'))['progress']['percent'],0)

if __name__=='__main__':unittest.main()
