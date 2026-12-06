import json,unittest,tempfile,hashlib
from pathlib import Path
from backend.additional import parse_poppen,cache_safe_poppen,usable_public_place
class PoppenTests(unittest.TestCase):
 def html(self,kind='place',category='parkplatzsex',status='open'):
  place={'cms_id':'12','cms_type':kind,'profile_url':'/germany/berlin/locations/public-sex/parkplatzsex/park/12','status_string':status,'name':'Public Park','category':{'category_url_name':category,'category_name':'Parkplatzsex'},'geo_location':{'country_iso':'DE','city':'Berlin','zipcode':'10115','lat':52.52,'lon':13.405},'raw_location':{'location_street':'Example 1'},'creator':{'nickname':'DO_NOT_PUBLISH','email':'personal@example.invalid','geo_location':{'lat':48.1,'lon':11.5}},'preview_image':{'owner':{'nickname':'DO_NOT_PUBLISH'}}}
  payload={'locations':[place],'page_url':'/locations/public-sex/parkplatzsex','page':1,'limit':24,'total':1};state={'queries':[{'state':{'data':payload}}]}
  return '<script>Object.assign(window,'+json.dumps({'__QUERY_STATE__':state})+');</script>'
 def test_place_geo_is_used_not_creator_geo(self):
  rows,_=parse_poppen(self.html());self.assertEqual(rows[0]['lat'],52.52);self.assertEqual(rows[0]['source_name'],'Poppen.de');self.assertNotIn('DO_NOT_PUBLISH',json.dumps(rows));self.assertNotIn('personal@example',json.dumps(rows))
 def test_business_cards_and_case_are_supported(self):
  rows,_=parse_poppen(self.html('club','Swingerclub'));self.assertEqual(rows[0]['category'],'club')
 def test_vague_or_inconsistent_locations_are_rejected(self):
  self.assertFalse(usable_public_place('72336 Balingen und Umgebung','Überall in der Nähe','88410'));self.assertFalse(usable_public_place('Private Wohnung','Example 1','10115'));self.assertTrue(usable_public_place('Seepark Parkplatz','Uferstraße 2','10115'))
 def test_closed_places_are_skipped(self):self.assertEqual(parse_poppen(self.html(status='closed'))[0],[])
 def test_cache_removes_member_objects_and_still_parses(self):
  with tempfile.TemporaryDirectory() as d:
   class Client:pass
   client=Client();client.cache=Path(d);url='https://www.poppen.de/locations/public-sex/parkplatzsex';cache_safe_poppen(client,url,self.html());text=(Path(d)/(hashlib.sha256(url.encode()).hexdigest()+'.txt')).read_text(encoding='utf-8');self.assertNotIn('creator',text);self.assertNotIn('DO_NOT_PUBLISH',text);self.assertEqual(len(parse_poppen(text)[0]),1)
if __name__=='__main__':unittest.main()
