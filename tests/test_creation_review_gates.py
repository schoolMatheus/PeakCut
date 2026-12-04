"""Preview approvals bind real media and complete voice recipes to a project."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-gates-'),DATABASE_URL='')
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import config,ctx,creators,creation,creation_store as store,creation_previews as previews

from creation_fixtures import bind_review

class Gates(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.scope=ctx.as_user('previewtests01');self.scope.__enter__()
        self.cid=creators.create({'name':'Preview tests'})['id']
        store.save_memory(self.cid,{'niche':'Science','confirmed':True})
        self.recipe={'provider':'gemini','model':'gemini-2.5-flash-preview-tts','voice':'Kore',
                     'direction':'Fala clara','speed':1,'request_config':{'generationConfig':{'temperature':.3}}}
        store.save_settings({'voice':{**self.recipe,'key':'private-test-key'}})
        self.p=store.create(self.cid,{'theme':'Science','voice_config':self.recipe})

    def tearDown(self):self.scope.__exit__(None,None,None)

    def spoken_project(self):
        p=self.p
        p.update(stage=3,status='running',sources=[{'id':f'REF-{i}','url':f'https://example.com/{i}'} for i in range(20)],
                 script={'scenes':[{'id':'CENA-001'}]},script_fingerprint='fp',narration_script='fp',
                 narration={'document':'Voice directions','lines':[{'id':'FALA-001','scene_id':'CENA-001','text':'O céu é azul.',
                                                                  'direction':'Tom curioso','pause_after':.1}]})
        for name in (creation.R,creation.S,creation.N):store.document(p,name,'# '+name)
        bind_review(p)
        return p

    def synth(self,settings,text,direction,path):
        path.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(path),'wb') as f:
            f.setparams((1,2,24000,0,'NONE',''));f.writeframes(b'\x00\x00'*12000)
        return {'voice_config':copy.deepcopy(self.recipe),'applied_direction':direction,'direction_supported':True}

    def generate(self):
        p=self.spoken_project()
        with patch.object(creation.ai,'creation_speech',side_effect=self.synth),patch.object(creation,'review_media',return_value={'ok':True,'parts':[]}),patch.object(creation.movie,'render') as renderer:
            creation.narration(p)
            renderer.assert_not_called()
        return p

    def caption_project(self):
        from PIL import Image
        p=self.generate();previews.approve_narration(p,p['narration_preview']['sha256'])
        image=store.artifact(p,'assets/picture.png');image.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(108,192),'blue').save(image)
        timeline=copy.deepcopy(p['integrated']);scene=timeline['scenes'][0];scene['media']='assets/picture.png'
        words=[{'w':'O','s':0,'e':.1},{'w':'céu','s':.1,'e':.2},{'w':'é','s':.2,'e':.3},{'w':'azul.','s':.3,'e':.5}]
        scene['caption_words']=words
        scene['caption_alignment']={'audio_sha256':p['single_narration']['sha256'],
            'source_words_sha256':store.digest(json.dumps(words,ensure_ascii=False,sort_keys=True))}
        p['integrated']['scenes'][0]['media']='assets/picture.png'
        p['caption_timeline']=timeline
        video=store.artifact(p,'previews/captions.mp4');video.parent.mkdir(parents=True,exist_ok=True);video.write_bytes(b'preview')
        still=video.with_suffix('.jpg');still.write_bytes(b'still')
        p['captions_preview']={'video':'previews/captions.mp4','image':'previews/captions.jpg',
            'sha256':'caption-hash','style':'bounce','identity':previews._caption_identity(p,timeline),
            'video_sha256':creation._file_hash(video),'image_sha256':creation._file_hash(still)}
        store.document(p,previews.CAPTIONS_DOC,'# Prévia das legendas')
        p.update(status='waiting_captions',stage=4);store.save(p)
        return p

    def test_identical_caption_preview_reuses_original_approval(self):
        p=self.caption_project();preview=p['captions_preview']
        sha=store.digest(preview['video_sha256']+preview['image_sha256']+preview['style'])
        preview['sha256']=sha
        p['captions_approval']={'sha256':sha,'identity':'previous-document','at':123}
        voice=copy.deepcopy(p['single_narration'])
        self.assertTrue(previews.reuse_caption_approval(p,preview))
        self.assertEqual(p['captions_approval']['identity'],preview['identity'])
        self.assertEqual(p['captions_approval']['at'],123)
        self.assertEqual(p['single_narration'],voice)
        preview['sha256']='different-preview'
        self.assertFalse(previews.reuse_caption_approval(p,preview))

    def test_visual_invalidation_keeps_only_caption_content_approval(self):
        p=self.caption_project();previews.approve_captions(p,'caption-hash')
        signature=p['caption_content_approval']['signature']
        creation.invalidate(p,4)
        self.assertEqual(p['caption_content_approval']['signature'],signature)
        self.assertNotIn('captions_preview',p)
        timeline=copy.deepcopy(p['integrated'])
        timeline['scenes'][0]['media']='assets/picture.png'
        timeline['scenes'][0]['text']='A different visual headline'
        self.assertEqual(previews.caption_content_signature(p,timeline),previews.caption_content_signature(p,p.get('caption_timeline',timeline)))
        creation.invalidate(p,3)
        self.assertNotIn('caption_content_approval',p)

    def test_caption_text_correction_preserves_narration_and_invalidates_old_preview(self):
        p=self.caption_project();voice=copy.deepcopy(p['single_narration']);approval=copy.deepcopy(p['narration_approval'])
        result={'edits':[{'scene_id':'CENA-001','word_index':1,'original':'céu','replacement':'mundo'}],'summary':'Palavra corrigida.'}
        with patch.object(creation,'ask',return_value=result):
            self.assertTrue(previews.correct_captions(p,'Troque céu por mundo','caption-hash','bounce',operation_id='request-one'))
        override=p['caption_overrides']['CENA-001']
        self.assertEqual([w['w'] for w in override['words']],['O','mundo','é','azul.'])
        self.assertEqual((override['words'][1]['s'],override['words'][1]['e']),(.1,.2))
        self.assertEqual(p['single_narration'],voice);self.assertEqual(p['narration_approval'],approval)
        self.assertNotIn('captions_approval',p);self.assertNotIn('captions_preview',p)
        self.assertEqual(p['caption_preview_target'],{'scene_id':'CENA-001','word_index':1})

    def test_invalid_caption_edits_have_no_partial_effect(self):
        p=self.caption_project();before=copy.deepcopy(p)
        for edit in ({'scene_id':'missing','word_index':1,'original':'céu','replacement':'mundo'},
                     {'scene_id':'CENA-001','word_index':1,'original':'wrong','replacement':'mundo'},
                     {'scene_id':'CENA-001','word_index':1,'original':'céu','replacement':''}):
            edits=[{'scene_id':'CENA-001','word_index':0,'original':'O','replacement':'Um'},edit]
            with patch.object(creation,'ask',return_value={'edits':edits,'summary':'Pedido'}):
                with self.assertRaises(ValueError):previews.correct_captions(p,'Corrigir','caption-hash','bounce')
            self.assertEqual(p.get('caption_overrides'),before.get('caption_overrides'))
            self.assertEqual(p['captions_preview'],before['captions_preview'])

    def test_caption_correction_queue_rejects_empty_requests_and_stale_previews(self):
        p=self.caption_project()
        with patch.object(creation.jobs,'submit_user') as submit:
            for text,sha in (('','caption-hash'),('a'*5001,'caption-hash'),('Corrigir','old-hash')):
                with self.assertRaises(ValueError):creation.queue_caption_correction(p,text,sha,'bounce')
            submit.assert_not_called()

    def test_caption_correction_retry_does_not_repeat_the_ai_edit(self):
        p=self.caption_project()
        result={'edits':[{'scene_id':'CENA-001','word_index':1,'original':'céu','replacement':'mundo'}],'summary':'Corrigido'}
        with patch.object(creation.jobs,'submit_user'):
            creation.queue_caption_correction(p,'Troque céu por mundo','caption-hash','bounce')
        attempts=[]
        def resume(cid,pid,**kwargs):
            latest=store.get(cid,pid);attempts.append(1)
            latest['status']='pending' if len(attempts)==1 else 'waiting_captions';store.save(latest)
        try:
            with patch.object(creation,'ask',return_value=result) as ask,patch.object(creation,'run',side_effect=resume):
                creation._execute_request(self.cid,p['id'])
                after=store.get(self.cid,p['id']);self.assertEqual(after['pending_operation']['phase'],'applied')
                creation._execute_request(self.cid,p['id'])
                self.assertEqual(ask.call_count,1)
            self.assertNotIn('pending_operation',store.get(self.cid,p['id']))
        finally:
            creation._active.pop(creation.key(p),None)

    def test_caption_correction_can_move_or_remove_overlapping_scene_text(self):
        p=self.caption_project();voice=copy.deepcopy(p['single_narration']);approval=copy.deepcopy(p['narration_approval'])
        overlays=[{'text':'Comentário','template_id':'lower_third_v1','at':0,'duration':.5,'x':.5,'y':.75},
                  {'text':'Nota','template_id':'lower_third_v1','at':0,'duration':.5,'x':.5,'y':.8}]
        for timeline in (p['integrated'],p['caption_timeline']):timeline['scenes'][0]['overlays']=copy.deepcopy(overlays)
        result={'edits':[],'summary':'Caixa removida e nota reposicionada.','visual_edits':[
            {'scene_id':'CENA-001','overlay_index':0,'original_text':'Comentário','action':'remove','x':.5,'y':.75},
            {'scene_id':'CENA-001','overlay_index':1,'original_text':'Nota','action':'move','x':.5,'y':.45}]}
        with patch.object(creation,'ask',return_value=result):
            self.assertTrue(previews.correct_captions(p,'Tire a caixa e suba a nota','caption-hash','bounce'))
        self.assertEqual(p['integrated']['scenes'][0]['overlays'],[{**overlays[1],'y':.45}])
        self.assertEqual(p['single_narration'],voice);self.assertEqual(p['narration_approval'],approval)
        self.assertNotIn('captions_preview',p)

    def test_no_change_correction_recovers_review_state_after_restart(self):
        p=self.caption_project();p.update(status='queued',caption_correction_message='Use Estilo personalizado.',
            pending_operation={'kind':'caption_correction','id':'noop','phase':'applied','changed':False})
        store.save(p)
        with patch.object(creation,'run') as run,patch.object(creation,'ask') as ask:
            creation._execute_request(self.cid,p['id'])
        final=store.get(self.cid,p['id'])
        self.assertEqual(final['status'],'waiting_captions');self.assertNotIn('pending_operation',final)
        run.assert_not_called();ask.assert_not_called()

    def test_new_projects_store_explicit_review_options_and_safe_json(self):
        self.assertTrue(self.p['review_narration']);self.assertTrue(self.p['review_captions'])
        self.assertEqual(self.p['voice_config']['request_config'],self.recipe['request_config'])
        self.assertEqual(self.p['caption_style'],'bounce')
        self.assertNotIn('private-test-key',json.dumps(store.public(self.p)))

    def test_actual_narration_stops_before_assembly_and_saves_approved_recipe(self):
        p=self.generate()
        self.assertEqual((p['stage'],p['status']),(3,'waiting_narration'))
        preview=p['narration_preview'];self.assertGreater(creation.movie.audio_duration(store.artifact(p,preview['audio'])),.4)
        with self.assertRaises(ValueError):previews.approve_narration(p,'wrong-hash')
        previews.approve_narration(p,preview['sha256'],save_favorite=True,name='My voice')
        self.assertEqual((p['stage'],p['status']),(4,'ready'))
        favorite=store.memory(self.cid)['voices'][0]
        self.assertEqual(favorite['voice_config']['request_config'],self.recipe['request_config'])
        self.assertIn('Tom curioso',favorite['direction_examples'][0]['direction'])
        self.assertNotIn('private-test-key',json.dumps(favorite))

    def test_changed_audio_or_documents_cannot_be_approved(self):
        p=self.generate();preview=p['narration_preview']
        store.document(p,creation.N,'# Updated voice direction')
        with self.assertRaises(ValueError):previews.approve_narration(p,preview['sha256'])
        path=store.artifact(p,preview['audio']);path.write_bytes(b'changed-audio')
        with self.assertRaises(ValueError):previews.approve_narration(p,preview['sha256'])

    def test_provider_key_is_not_taken_from_another_provider(self):
        p=self.p;p['voice_config']={'provider':'openai','model':'tts','voice':'coral'}
        with patch.object(config,'_secret',return_value=''):
            with self.assertRaises(store.Pending):previews.voice_settings(p)

    def test_retrying_same_recipe_generates_a_new_take(self):
        p=self.generate();first=p['single_narration']['audio']
        previews.select_voice(p,p['voice_config'])
        with patch.object(creation.ai,'creation_speech',side_effect=self.synth) as synth,patch.object(creation,'review_media',return_value={'ok':True,'parts':[]}):
            creation.narration(p)
        self.assertEqual(synth.call_count,1)
        self.assertNotEqual(first,p['single_narration']['audio'])
        self.assertEqual(p['status'],'waiting_narration')

    def test_all_scenes_share_one_request_and_the_preview_is_the_original_audio(self):
        p=self.spoken_project()
        p['script']['scenes'].append({'id':'CENA-002'})
        p['narration']['lines'].append({'id':'FALA-002','scene_id':'CENA-002',
            'text':'A luz se espalha no ar.','direction':'Explicação tranquila','pause_after':.2})
        with patch.object(creation.ai,'creation_speech',side_effect=self.synth) as speech,patch.object(creation,'review_media',return_value={'ok':False,'parts':[]}):
            creation.narration(p)
        self.assertEqual(speech.call_count,1)
        self.assertEqual(speech.call_args.args[1],'O céu é azul.\n\nA luz se espalha no ar.')
        self.assertEqual(speech.call_args.args[0]['voice'],'Kore')
        self.assertEqual(p['single_narration']['policy'],'single_request_v1')
        self.assertEqual(p['narration_preview']['audio'],p['single_narration']['audio'])
        self.assertEqual(p['narration_preview']['sha256'],p['single_narration']['sha256'])
        self.assertFalse(any(store.folder(p).glob('audio/FALA-*')))
        self.assertFalse(any(store.folder(p).glob('audio/CENA-*')))
        self.assertEqual(p['status'],'waiting_narration')

    def test_unknown_result_does_not_retry_or_stitch_fragments_on_resume(self):
        p=self.spoken_project()
        with patch.object(creation.ai,'creation_speech',side_effect=ValueError('Connection interrupted')) as speech:
            with self.assertRaises(store.Pending):creation.narration(p)
            with self.assertRaises(store.Pending):creation.narration(p)
        self.assertEqual(speech.call_count,1)
        previews.select_voice(p,p['voice_config'])
        with patch.object(creation.ai,'creation_speech',side_effect=self.synth) as speech,patch.object(creation,'review_media',return_value={'ok':True,'parts':[]}):
            creation.narration(p)
        self.assertEqual(speech.call_count,1)

    def test_scene_alignment_and_render_keep_one_continuous_voice_clip(self):
        from PIL import Image
        from studio import creation_narration, creation_captions, creation_timeline
        p=self.spoken_project()
        p['script']['scenes'].append({'id':'CENA-002'})
        p['narration']['lines'].append({'id':'FALA-002','scene_id':'CENA-002',
            'text':'A luz se espalha no ar.','direction':'Clara','pause_after':0})
        with patch.object(creation.ai,'creation_speech',side_effect=self.synth),patch.object(creation,'review_media',return_value={'ok':True,'parts':[]}):
            creation.narration(p)
        text='O céu é azul. A luz se espalha no ar.'.split()
        raw=[{'w':w,'s':i*.045,'e':(i+1)*.045} for i,w in enumerate(text)]
        with patch.object(creation_captions,'_recognize',return_value=raw) as recognize:
            creation_narration.ensure_aligned(p)
            timeline=creation_captions.prepare(p['integrated'],store.folder(p),'bounce')
            self.assertEqual(recognize.call_count,1)
        image=store.artifact(p,'assets/picture.png');image.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(108,192),'blue').save(image)
        for scene in timeline['scenes']:scene['media']='assets/picture.png'
        canonical=creation_timeline.validate(timeline,store.folder(p))
        voice=next(t for t in canonical['tracks'] if t.get('role')=='narration')['clips']
        self.assertEqual(len(voice),1)
        self.assertEqual(voice[0]['audioStartSeconds'],0)
        self.assertEqual(voice[0]['audioDurationSeconds'],p['single_narration']['duration'])
        self.assertEqual(canonical['format']['width']/canonical['format']['height'],9/16)
        self.assertEqual(timeline['scenes'][1]['caption_words'][0]['w'],'A')

    def test_full_text_over_limit_stops_instead_of_splitting(self):
        p=self.spoken_project();p['narration']['lines'][0]['text']='a'*4097
        with patch.object(creation.ai,'creation_speech') as speech:
            with self.assertRaises(store.Pending):creation.narration(p)
        speech.assert_not_called()

    def test_old_stitched_preview_cannot_be_approved(self):
        p=self.generate();p.pop('single_narration')
        with self.assertRaises(ValueError):previews.approve_narration(p,p['narration_preview']['sha256'])

    def test_meme_request_stops_before_speech_synthesis(self):
        p=self.spoken_project()
        p['meme_request']={'scene_id':'CENA-001','excerpt':'Será?','emotion':'dúvida','context':'Uncertain claim'}
        store.save(p)
        with patch.object(creation.ai,'creation_speech') as speech:
            creation.run(p['creator'],p['id'])
            speech.assert_not_called()
        saved=store.get(p['creator'],p['id'])
        self.assertEqual(saved['status'],'pending')
        self.assertIn('meme',saved['message'])
        self.assertEqual(saved['stage'],3)

    def test_caption_review_resume_preserves_selected_assets(self):
        p=self.generate();p.pop('editorial_policy',None);previews.approve_narration(p,p['narration_preview']['sha256'])
        seen=[]
        def choose(project,specification):
            seen.append(specification.get('media_id'))
            return {'id':'MID-999','path':'assets/picture.png'}
        with patch.object(creation,'choose_asset',side_effect=choose),patch.object(previews,'prepare_captions',return_value=None),patch.object(creation.movie,'render') as render:
            creation.pilot(p);creation.pilot(p)
            render.assert_not_called()
        self.assertEqual(seen,[None,'MID-999'])

    def test_replacing_a_favorite_drops_omitted_controls_but_keeps_its_service_key(self):
        store.save_settings({'voice':{'provider':'elevenlabs','voice':'one','model':'eleven_multilingual_v2','key':'eleven-key',
                                     'stability':.9,'similarity_boost':.7,'use_speaker_boost':False}})
        store.save_settings({'replace_voice':True,'voice':{'provider':'elevenlabs','voice':'two','model':'eleven_multilingual_v2'}})
        result=store.settings()['voice']
        self.assertNotIn('stability',result);self.assertNotIn('similarity_boost',result)
        self.assertNotIn('use_speaker_boost',result);self.assertEqual(result['key'],'eleven-key')

    def test_caption_approval_rejects_changed_style_and_preview_bytes(self):
        from PIL import Image
        from studio import creation_captions
        p=self.generate();previews.approve_narration(p,p['narration_preview']['sha256'])
        image=store.artifact(p,'assets/picture.png');image.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(108,192),'blue').save(image)
        timeline=copy.deepcopy(p['integrated']);timeline['scenes'][0]['media']='assets/picture.png'
        def prepare(value,folder,style,**kwargs):
            result=copy.deepcopy(value);result['caption_style']=style
            result['scenes'][0]['caption_words']=[{'w':'O','s':0,'e':.1},{'w':'céu','s':.1,'e':.2},{'w':'é','s':.2,'e':.3},{'w':'azul.','s':.3,'e':.5}]
            return result
        def preview(value,folder,output,style,**kwargs):
            output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(b'video fixture')
            output.with_suffix('.jpg').write_bytes(b'image fixture')
            return {'video':output.relative_to(folder).as_posix(),'image':output.with_suffix('.jpg').relative_to(folder).as_posix(),
                    'style':style,'sha256':'preview-fixture'}
        with patch.object(creation_captions,'prepare',side_effect=prepare),patch.object(creation_captions,'preview',side_effect=preview):
            self.assertIsNone(previews.prepare_captions(p,timeline))
        self.assertEqual(p['status'],'waiting_captions')
        p['caption_style']='clean'
        with self.assertRaises(ValueError):previews.approve_captions(p,'preview-fixture')
        p['caption_style']='bounce'
        store.artifact(p,p['captions_preview']['image']).write_bytes(b'changed')
        with self.assertRaises(ValueError):previews.approve_captions(p,'preview-fixture')

    def test_restart_invalidates_both_preview_approvals(self):
        p=self.p;p.update(narration_preview={},narration_approval={},captions_preview={},captions_approval={})
        creation.invalidate(p,3)
        for key in ('narration_preview','narration_approval','captions_preview','captions_approval'):self.assertNotIn(key,p)

if __name__=='__main__':unittest.main()
