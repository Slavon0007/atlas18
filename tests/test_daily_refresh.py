import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from backend.daily_refresh import SOURCES, run as _run, safe_candidates, write_json
from contextlib import redirect_stdout
from io import StringIO

def run(*args, **kwargs):
 with redirect_stdout(StringIO()):return _run(*args, **kwargs)

class DailyRefreshTests(unittest.TestCase):
 def setup_root(self, folder):
  root=Path(folder)
  sources=[{'name':name,'enabled':True,'adapter':adapter,'url':'https://example.test/'} for name,adapter in SOURCES.items()]
  write_json(root/'dist/sources.json',sources)
  old={'id':'saved','name':'Existing FKK lake','kind':'place','category':'fkk','city':'Berlin','address':'Lake 1','lat':52.5,'lng':13.4,'source_url':'https://example.test/lake','source_name':'FKK-Karte'}
  write_json(root/'dist/catalog.json',[old])
  write_json(root/'dist/source-health.json',{'sources':[{'name':'Other source','status':'ok','checked_at':'2026-01-01'}]})
  return root
 def reports(self,status='error'):
  return [{'name':name,'status':status,'records':0,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat()} for name in SOURCES]
 def test_source_failure_keeps_catalogue_and_other_health(self):
  with tempfile.TemporaryDirectory() as folder:
   root=self.setup_root(folder)
   result=run(root,runner=lambda *a,**k:(self.reports(),[]))
   self.assertEqual(result['status'],'partial')
   self.assertEqual(len(json.loads((root/'dist/catalog.json').read_text(encoding='utf-8'))),1)
   health=json.loads((root/'dist/source-health.json').read_text(encoding='utf-8'))
   self.assertIn('Other source',[s['name'] for s in health['sources']])
 def test_only_selected_sources_can_be_scheduled(self):
  with self.assertRaises(ValueError):safe_candidates([{'source_name':'Other','category':'community','kind':'event'}])
  with self.assertRaises(ValueError):safe_candidates([{'source_name':'BiNe','category':'club','kind':'event'}])
 def test_new_records_merge_and_private_fields_do_not_export(self):
  with tempfile.TemporaryDirectory() as folder:
   root=self.setup_root(folder)
   row={'id':'new','name':'Bi+ social meeting','kind':'event','category':'community','city':'Berlin','address':'Other 2','lat':52.55,'lng':13.44,'source_url':'https://biberlin.de/event/new/','source_name':'BiBerlin — общественные встречи','start_date':'2099-01-01','end_date':'2099-01-01','email':'personal@example.test','organizer':{'name':'Person'}}
   reports=self.reports('ok')
   result=run(root,runner=lambda *a,**k:(reports,[row]))
   raw=(root/'dist/catalog.json').read_text(encoding='utf-8')
   self.assertEqual(result['added'],1);self.assertEqual(len(json.loads(raw)),2)
   self.assertNotIn('personal@',raw);self.assertNotIn('organizer',raw)
 def test_changed_adapter_stops_before_collection(self):
  with tempfile.TemporaryDirectory() as folder:
   root=self.setup_root(folder);path=root/'dist/sources.json'
   rows=json.loads(path.read_text(encoding='utf-8'));rows[0]['adapter']='unexpected';write_json(path,rows)
   with self.assertRaises(ValueError):run(root,runner=lambda *a,**k:self.fail('Collector must not run'))

if __name__=='__main__':unittest.main()
