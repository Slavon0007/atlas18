import json,unittest
from backend.publish_catalog import merge_records
from backend.expand import parse_gayszene

def p(id='a',name='Saphir',address='Westringstraße 200, 04435',lat=51.35029,lng=12.20079,**kw):
 return dict(id=id,name=name,address=address,lat=lat,lng=lng,kind='place',category='club',city='Schkeuditz',source_url='https://one.example/place',source_name='One',precision='exact',**kw)
class ExpansionTests(unittest.TestCase):
 def test_merge_preserves_favourite_id_and_both_sources(self):
  first=p();second=p('b',name='Swingerclub Saphir');second['source_url']='https://two.example/place';second['source_name']='Two'
  rows=merge_records([first],[second]);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['id'],'a');self.assertEqual({s['name'] for s in rows[0]['sources']},{'One','Two'})
 def test_adjacent_brand_branches_are_not_merged(self):
  self.assertEqual(len(merge_records([p()],[p('b',address='Westringstraße 202, 04435',lat=51.3504)])),2)
 def test_events_on_different_dates_are_kept(self):
  a=p();b=p('b');a.update(kind='event',start_date='2027-01-01');b.update(kind='event',start_date='2027-01-02')
  self.assertEqual(len(merge_records([a],[b])),2)
 def test_cruising_import_ignores_forum_and_requires_map(self):
  html='<title>Park - Gay Cruising in Berlin</title><div id="pagecontent"><h1>Park</h1><div class="para"> D-10115 Berlin - Beispielweg </div><a href="https://www.openstreetmap.org/?mlat=52.52&amp;mlon=13.40">Map</a><div id="forum">private-person@example.com PRIVATE COMMENT</div>'
  rows=parse_gayszene(html,'https://gay-szene.net/park/123/eintrag.html');self.assertEqual(len(rows),1);self.assertNotIn('private-person',json.dumps(rows));self.assertNotIn('PRIVATE COMMENT',json.dumps(rows));self.assertEqual(parse_gayszene(html.replace('mlat=52.52','latitude=52.52'),'https://gay-szene.net/park/123/eintrag.html'),[])
 def test_unsafe_source_is_not_published(self):
  bad=p();bad['source_url']='javascript:alert(1)';self.assertEqual(merge_records([],[bad]),[])
if __name__=='__main__':unittest.main()
