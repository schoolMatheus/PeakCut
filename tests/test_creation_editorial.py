"""Editorial gates count time, preserve scenes, and require the user's meme."""
import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import creation_editorial as editorial, creation_store as store


class Editorial(unittest.TestCase):
    def fixture(self, context=60):
        p={'editorial_policy':editorial.POLICY,'integrated':{'scenes':[
            {'id':'A','footage_role':'context','context_reason':'Shows the narrated event'},
            {'id':'B','footage_role':'gameplay','context_reason':'Gameplay of the referenced game'}]}}
        timeline={'format':{'durationInFrames':100,'fps':30},'assets':[{'id':'V','kind':'video'}],
            'tracks':[{'type':'video','clips':[
                {'id':'ONE','sceneId':'A','assetId':'V','startFrame':0,'durationInFrames':context},
                {'id':'TWO','sceneId':'B','assetId':'V','startFrame':context,'durationInFrames':100-context}]}]}
        return p,timeline

    def test_sixty_percent_of_real_time_is_required(self):
        p,t=self.fixture();editorial.coverage(p,t)
        self.assertEqual(p['footage_coverage']['ratio'],.6)
        p,t=self.fixture(59)
        with self.assertRaisesRegex(store.Pending,'60%'):editorial.coverage(p,t)

    def test_overlaps_do_not_inflate_coverage(self):
        p,t=self.fixture(40)
        t['tracks'][0]['clips'].append(copy.deepcopy(t['tracks'][0]['clips'][0]))
        with self.assertRaises(store.Pending):editorial.coverage(p,t)
        self.assertEqual(p['footage_coverage']['ratio'],.4)

    def test_images_and_missing_context_are_rejected(self):
        p,t=self.fixture();t['assets'][0]['kind']='image'
        with self.assertRaises(store.Pending):editorial.coverage(p,t)
        p,t=self.fixture();p['integrated']['scenes'][0]['context_reason']=''
        with self.assertRaises(store.Pending):editorial.coverage(p,t)

    def test_meme_handoff_is_bound_to_a_short_script_scene(self):
        p={'editorial_policy':editorial.POLICY}
        result={'scenes':[{'id':'CENA-001','duration':2,'footage_role':'meme','context_reason':'Doubt at the claim'}],
            'meme_request':{'scene_id':'CENA-001','excerpt':'Será?','emotion':'dúvida','context':'React to the uncertain claim'}}
        editorial.plan(p,result)
        self.assertTrue(editorial.meme_pending(p))
        p['meme_asset']='uploaded-video'
        self.assertFalse(editorial.meme_pending(p))
        result['scenes'][0]['duration']=10
        with self.assertRaises(store.Pending):editorial.plan(p,result)

    def test_meme_insert_splits_only_visual_clip_and_keeps_audio(self):
        p,t=self.fixture(90)
        t['format']['durationInFrames']=300
        t['tracks'][0]['clips']=[{'id':'ORIGINAL','sceneId':'A','assetId':'V','startFrame':0,'durationInFrames':300}]
        t['tracks'].append({'type':'audio','clips':[{'id':'VOICE','durationInFrames':300}]});t['transitions']=[]
        original=copy.deepcopy(t)
        result=editorial.insert_meme(t,{'scene_id':'A','file':'assets/meme.mp4','max_duration':2})
        self.assertEqual(t,original)
        self.assertEqual(result['tracks'][1],t['tracks'][1])
        self.assertEqual(sum(c['durationInFrames'] for c in result['tracks'][0]['clips']),300)
        self.assertEqual(result['tracks'][0]['clips'][1]['durationInFrames'],60)
        self.assertEqual({c['sceneId'] for c in result['tracks'][0]['clips']},{'A'})

    def test_legacy_projects_are_not_silently_rewritten(self):
        p,t=self.fixture(0);p.pop('editorial_policy')
        editorial.coverage(p,t)
        self.assertNotIn('footage_coverage',p)


if __name__=='__main__':unittest.main()
