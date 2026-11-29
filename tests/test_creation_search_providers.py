"""Provider credentials stay separate and all search results use one contract."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import httpx

os.environ.update(PEAKCUT_DATA=tempfile.mkdtemp(prefix='pc-search-'),DATABASE_URL='')
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from studio import config,ctx,creation_store as store,creation_web as web

class SearchProviders(unittest.TestCase):
    def setUp(self):
        config._kept.clear()
        self.temp=tempfile.TemporaryDirectory(prefix='pc-search-settings-');self.addCleanup(self.temp.cleanup)
        self.enterContext(patch.object(config,'USERS_DIR',Path(self.temp.name)))
        self.enterContext(patch.object(config,'ACCOUNTS',False))
        self.enterContext(ctx.as_user('searchtests01'))
        self.enterContext(patch.dict(os.environ,{name+suffix:'' for name in ('PEAKCUT_SEARCH_KEY','PEAKCUT_SERPAPI_KEY','PEAKCUT_TAVILY_KEY','PEAKCUT_SCRAPEDO_KEY') for suffix in ('','_FILE')}))

    def test_each_service_retains_its_own_key_without_public_exposure(self):
        for provider in ('serpapi','tavily','scrapedo'):
            store.save_settings({'search':{'provider':provider,'key':provider+'-private'}})
        for provider in ('serpapi','tavily','scrapedo'):
            public=store.save_settings({'search':{'provider':provider,'key':''}})
            self.assertEqual(store.settings()['search']['key'],provider+'-private')
            self.assertTrue(public['search']['providers'][provider]['has_key'])
            self.assertNotIn('-private',json.dumps(public))

    def test_switching_to_unconfigured_service_never_borrows_another_key(self):
        store.save_settings({'search':{'key':'serp-private'}})
        store.save_settings({'search':{'provider':'tavily'}})
        self.assertFalse(store.settings()['search']['key'])
        with patch.dict(os.environ,{'PEAKCUT_SEARCH_KEY':'legacy-serp-env'}):
            self.assertFalse(store.settings()['search']['key'])
            store.save_settings({'search':{'provider':'serpapi'}})
            self.assertEqual(store.settings()['search']['key'],'serp-private')

    def test_legacy_key_migrates_and_environment_keys_are_not_persisted(self):
        path=config.user_dir(ctx.uid())/'creation-settings.json'
        store.atomic(path,{'search':{'key':'legacy-stored'}})
        store.save_settings({'search':{'provider':'tavily','key':'tavily-stored'}})
        store.save_settings({'search':{'provider':'serpapi'}})
        self.assertEqual(store.settings()['search']['key'],'legacy-stored')
        with patch.dict(os.environ,{'PEAKCUT_SCRAPEDO_KEY':'environment-only'}):
            config._kept.clear()
            result=store.save_settings({'search':{'provider':'scrapedo'}})
            self.assertTrue(result['search']['has_key'])
            self.assertNotIn('environment-only',path.read_text(encoding='utf-8'))

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(ValueError):store.save_settings({'search':{'provider':'unknown'}})

    def test_tavily_pages_and_images_use_bearer_auth(self):
        response=httpx.Response(200,json={'results':[{'url':'https://example.com/page','title':'Page','content':'Evidence'}],
                                         'images':[{'url':'https://example.com/image.jpg','description':'Sky'}]})
        with patch.object(web.httpx,'post',return_value=response) as post:
            result=web.search_google('sky',{'provider':'tavily','key':'tavily-private'})
            self.assertEqual(result,[{'url':'https://example.com/page','title':'Page','snippet':'Evidence'}])
            images=web.search_google('sky',{'provider':'tavily','key':'tavily-private'},images=True)
        self.assertEqual(post.call_args.args[0],'https://api.tavily.com/search')
        self.assertEqual(post.call_args.kwargs['headers']['Authorization'],'Bearer tavily-private')
        self.assertTrue(post.call_args.kwargs['json']['include_images'])
        self.assertEqual(images[0]['kind'],'image');self.assertEqual(images[0]['url'],'https://example.com/image.jpg')

    def test_scrapedo_uses_documented_serp_and_inline_images(self):
        response=httpx.Response(200,json={'organic_results':[{'link':'https://example.com','title':'Page','snippet':'Evidence'}],
            'inline_images':[{'source':'https://example.com/page','original':'https://example.com/image.jpg','title':'Sky'}]})
        with patch.object(web.httpx,'get',return_value=response) as get:
            pages=web.search_google('sky',{'provider':'scrapedo','key':'scrape-private'})
            images=web.search_google('sky',{'provider':'scrapedo','key':'scrape-private'},images=True)
        self.assertEqual(get.call_args.args[0],'https://api.scrape.do/plugin/google/search')
        self.assertEqual(get.call_args.kwargs['params']['token'],'scrape-private')
        self.assertEqual(pages[0]['url'],'https://example.com')
        self.assertEqual(images[0]['source'],'https://example.com/page')
        with patch.object(web.httpx,'get',return_value=httpx.Response(200,json={'organic_results':[]})):
            self.assertEqual(web.search_google('sky',{'provider':'scrapedo','key':'x'},images=True),[])

    def test_bad_responses_do_not_expose_keys(self):
        for provider in ('serpapi','tavily','scrapedo'):
            for response in (httpx.Response(401,text='private-secret'),httpx.Response(200,text='not-json'),httpx.Response(200,json=[])):
                with patch.object(web.httpx,'get',return_value=response),patch.object(web.httpx,'post',return_value=response):
                    with self.assertRaises(store.Pending) as error:web.search_google('query',{'provider':provider,'key':'private-secret'})
                self.assertNotIn('private-secret',str(error.exception))

    def test_invalid_links_and_credentials_are_not_returned_as_evidence(self):
        response=httpx.Response(200,json={'results':[
            {'url':'https://[','title':'Broken'}, {'url':'javascript:alert(1)'},
            {'url':'https://user:password@example.com'},
            {'url':'https://example.com','content':'private-secret'}]})
        with patch.object(web.httpx,'post',return_value=response):
            self.assertEqual(web.search_google('q',{'provider':'tavily','key':'private-secret'}),[])

    def test_changing_service_does_not_reuse_another_services_cache(self):
        from studio import creators,creation
        cid=creators.create({'name':'Search cache'})['id'];p=store.create(cid,{'theme':'Science'})
        with patch.object(web,'search_google',side_effect=lambda query,settings,**kw:[{'url':'https://example.com/'+settings['provider']}]) as search:
            first=creation.google_results(p,'same query')
            store.save_settings({'search':{'provider':'tavily'}})
            second=creation.google_results(p,'same query')
            store.save_settings({'search':{'provider':'serpapi'}})
            self.assertEqual(creation.google_results(p,'same query'),first)
        self.assertNotEqual(first,second);self.assertEqual(search.call_count,2)
        p['search_cache']['0:pages:legacy']=[{'url':'https://example.com/legacy'}]
        with patch.object(web,'search_google',side_effect=AssertionError('Legacy SerpAPI cache must remain usable')):
            self.assertEqual(creation.google_results(p,'legacy'),p['search_cache']['0:pages:legacy'])

if __name__=='__main__':unittest.main()
