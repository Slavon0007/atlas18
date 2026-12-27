import datetime as dt
import json
import unittest
from backend.community import parse_biberlin, parse_municipal, windows_municipal_get

class CommunityTests(unittest.TestCase):
 def event(self, **updates):
  event={'@type':'Event','name':'International Bi+ Meet Up','startDate':'2099-01-03T19:30:00+01:00','endDate':'2099-01-03T23:00:00+01:00','location':{'address':{'streetAddress':'Example 17','addressLocality':'Berlin','postalCode':'13347','addressCountry':'Germany'}},'organizer':{'email':'private@example.test','name':'Personal name'}}
  event.update(updates)
  return '<script type="application/ld+json">'+json.dumps(event)+'</script>'
 def client(self):
  class Client:
   def geocode(self,query):return {'city':'Berlin','lat':52.55,'lng':13.36}
  return Client()
 def test_dated_social_event_has_no_organizer_data(self):
  rows=parse_biberlin(self.event(),'https://biberlin.de/event/example/',self.client())
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['start_date'],'2099-01-03');self.assertEqual(rows[0]['category'],'community');self.assertNotIn('private@',json.dumps(rows));self.assertNotIn('Personal name',json.dumps(rows))
 def test_online_cancelled_past_and_other_topics_excluded(self):
  cases=[{'eventAttendanceMode':'https://schema.org/OnlineEventAttendanceMode'},{'eventStatus':'https://schema.org/EventCancelled'},{'startDate':'2000-01-03','endDate':'2000-01-03'},{'name':'Sexparty Meet Up'},{'name':'Youth Meet Up'}]
  for case in cases:
   with self.subTest(case=case):self.assertEqual(parse_biberlin(self.event(**case),'https://biberlin.de/event/example/',self.client()),[])
 def test_missing_public_address_is_not_guessed(self):
  self.assertEqual(parse_biberlin(self.event(location={'name':'Private venue'}),'https://biberlin.de/event/example/',self.client()),[])
 def test_municipal_seed_requires_live_name(self):
  seeds=[{'id':'one','name':'Schönfeldwiese — FKK','precision':'approximate'},{'id':'two','name':'Missing — FKK'}]
  rows=parse_municipal('<p>Schönfeldwiese</p>',seeds)
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['id'],'one');self.assertFalse(rows[0]['verified'])
 def test_native_transport_is_restricted(self):
  with self.assertRaises(ValueError):windows_municipal_get('https://unrelated.example/')

if __name__=='__main__':unittest.main()
