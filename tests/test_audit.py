import json,unittest
from backend.additional import parse_adult_lifestyle
from backend.audit import collection_status,official_venue
from backend.publish_catalog import merge_records
class AuditRegressionTests(unittest.TestCase):
 def test_partial_pages_are_not_reported_as_success(self):
  self.assertEqual(collection_status([{}],[],{'skipped':2}),'partial');self.assertEqual(collection_status([], [{'error':'HTTP 403'}],{}),'blocked');self.assertEqual(collection_status([],[],{}),'empty')
 def test_adult_locality_is_read_from_visible_address(self):
  data={'@type':'LocalBusiness','name':'Example','address':{'streetAddress':'Example Str. 58','addressCountry':'DE','addressLocality':''},'geo':{'latitude':52.44,'longitude':7.06}}
  html='<script type="application/ld+json">'+json.dumps(data)+'</script><span class="drts-location-address">Example Str. 58, 48529 Nordhorn, Deutschland</span>'
  rows=parse_adult_lifestyle(html,{'name':'Adult Lifestyle','url':'https://example.com','category':'club'});self.assertEqual(rows[0]['city'],'Nordhorn');self.assertEqual(rows[0]['postal_code'],'48529')
 def test_same_address_with_drifting_coordinates_preserves_alias(self):
  a={'id':'saved','name':'INSOMNIA','address':'Alt Tempelhof 17-19, 12099','city':'Berlin','lat':52.4657,'lng':13.3883,'kind':'place','category':'club','source_url':'https://one.example','source_name':'One'}
  b=dict(a,id='duplicate',name='INSOMNIA Berlin',address='Alt-Tempelhof 17-19, 12099 Berlin',lng=13.386)
  rows=merge_records([a],[b]);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['id'],'saved');self.assertIn('duplicate',rows[0]['aliases'])
 def test_official_source_requires_matching_address(self):
  class Client:
   def get(self,url):return '<h1>Different address</h1>'
  source={'name':'Official','url':'https://example.com','category':'club','venue_seed':{'name':'Club','city':'Berlin','address':'Example 1, 10115','lat':52.5,'lng':13.4}}
  with self.assertRaises(ValueError):official_venue(Client(),source)
if __name__=='__main__':unittest.main()
