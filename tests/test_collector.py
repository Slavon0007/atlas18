import unittest
from backend.collector import parse_jsonld,parse_lab,deduplicate
SOURCE={'name':'Fixture','url':'https://example.com/','category':'club'}
class CollectorTests(unittest.TestCase):
 def test_event_requires_coordinate_address_and_date(self):
  html='<script type="application/ld+json">{"@type":"Event","name":"Evening","startDate":"2026-12-13","location":{"address":{"streetAddress":"Test 1","addressLocality":"Berlin"},"geo":{"latitude":52.5,"longitude":13.4}}}</script>'
  rows=parse_jsonld(html,SOURCE);self.assertEqual(len(rows),1);self.assertFalse(rows[0]['verified'])
  self.assertEqual(parse_jsonld(html.replace('2026-12-13','invalid'),SOURCE),[])
  self.assertEqual(parse_jsonld(html.replace('52.5','22.5'),SOURCE),[])
 def test_lab_uses_published_dates_and_ignores_closed(self):
  html='<div>13.12.2099 16:00</div><a>SPORTSWEAR</a><p>doors 16:00 to 18:00</p><div>14.12.2099</div><a>CLOSED</a>'
  rows=parse_lab(html,SOURCE);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['start_date'],'2099-12-13');self.assertEqual(rows[0]['time'],'16:00')
 def test_source_links_cannot_be_javascript(self):
  html='<script type="application/ld+json">{"@type":"NightClub","name":"X","url":"javascript:alert(1)","address":{"streetAddress":"X 1","addressLocality":"Berlin"},"geo":{"latitude":52.5,"longitude":13.4}}</script>'
  rows=parse_jsonld(html,SOURCE);self.assertEqual(rows[0]['source_url'],SOURCE['url']);self.assertEqual(len(deduplicate(rows+rows)),1)
if __name__=='__main__':unittest.main()
