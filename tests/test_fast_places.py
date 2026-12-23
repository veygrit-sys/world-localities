import csv,gzip,tempfile,unittest
from contextlib import closing
from pathlib import Path
from localities.fast_places import build,Engine,edit_one,bounds
class TestEngine(unittest.TestCase):
    def test_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'data.gz';db=root/'db.sqlite'
            with gzip.open(p,'wt',encoding='utf8') as stream:
                w=csv.writer(stream)
                w.writerow('id country_code name asciiname alternatenames latitude longitude parent_id address_candidate'.split())
                w.writerows([('gn:1','JP','札幌','Sapporo','ＳＡＰＰＯＲＯ',43,141,'gn:0',1),('gn:2','JP','別','Bet','Sapporo',42,140,'',1),('gn:3','JP','N','N','N',0,0,'',0)])
            build(db,[p],root)
            prior=db.read_bytes()
            with closing(Engine(db)) as e:
                self.assertEqual(len(e.search('jp','ＳＡＰＰＯＲＯ',exact=True)),2)
                self.assertEqual(len(e.search('JP','sap')),2)
                self.assertFalse(e.search('US','sap'))
                self.assertFalse(e.search('JP','n'))
                self.assertEqual(len(e.reverse_box('JP',140.9,42.9,141.1,43.1)),1)
                self.assertEqual(len(e.fuzzy('JP','saporro')['candidates']),0)
                self.assertEqual(len(e.fuzzy('JP','sappor')['candidates']),2)
                self.assertEqual(e.fuzzy('JP','sappor',budget=1)['status'],'scope_too_large')
                self.assertEqual(len(e.batch('JP',['sap','bet'])),2)
                self.assertFalse(e.search('JP','札幌')[0]['verified_address'])
            with self.assertRaises(ValueError):build(db,[p],root,{'data.gz':'0'*64})
            self.assertEqual(prior,db.read_bytes())
    def test_one_edit(self):
        self.assertTrue(edit_one('abc','ac'));self.assertFalse(edit_one('abc','cba'))
        self.assertEqual(bounds('abc'),'abd')
        self.assertIsNone(bounds('\U0010ffff'))
if __name__=='__main__':unittest.main()
