import importlib.util, json, tempfile, unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/'src'/'catalog_export.py'
S=importlib.util.spec_from_file_location('fast_catalog_export',P)
exporter=importlib.util.module_from_spec(S); S.loader.exec_module(exporter)
class FastCatalogExportTests(unittest.TestCase):
    def test_only_verified_authorized_hls_is_exported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'catalog.json'; src=root/'sources'
            db.write_text(json.dumps({'schema_version':1,'records':[{'provider':'plex','provider_channel_id':'id-1','name':'Canal Uno','countries':['CL'],'languages':['es'],'genres':['News'],'logo_url':'https://cdn.example/logo.png','playback_sources':[
                {'url':'https://cdn.example/good.m3u8','format':'hls','status':'verified','authorization':'public_official','source_url':'https://owner.example'},
                {'url':'https://cdn.example/pending.m3u8','format':'hls','status':'candidate','authorization':'public_official','source_url':'https://owner.example'},
                {'url':'https://cdn.example/unknown.m3u8','format':'hls','status':'verified','authorization':'unknown','source_url':'https://owner.example'},
                {'url':'https://cdn.example/private.m3u8?token=secret','format':'hls','status':'verified','authorization':'public_official','source_url':'https://owner.example'}]}]}),encoding='utf-8')
            count,providers=exporter.export(db,src)
            rows=json.loads((src/'plex'/'channels.json').read_text(encoding='utf-8'))
            self.assertEqual((count,providers),(1,1)); self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['url'],'https://cdn.example/good.m3u8')
    def test_stale_projection_is_cleared_when_no_approved_links_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'catalog.json'; src=root/'sources'; old=src/'plex'/'channels.json'
            old.parent.mkdir(parents=True); old.write_text('[{"name":"old"}]',encoding='utf-8')
            db.write_text(json.dumps({'schema_version':1,'records':[]}),encoding='utf-8')
            exporter.export(db,src); self.assertEqual(json.loads(old.read_text(encoding='utf-8')),[])
if __name__=='__main__': unittest.main()
