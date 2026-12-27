"""Merge catalogues while preserving venue identities and source provenance."""
import argparse, datetime as dt, json, math, re, unicodedata
from difflib import SequenceMatcher
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def norm(value):
 return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',str(value).casefold().replace('ß','ss')).encode('ascii','ignore').decode())

def venue_name(value):
 return norm(re.sub(r'\b(swingerclub|swinger|lifestyleclub|club|sexkino|erlebniskino|berlin)\b',' ',value,flags=re.I))

def distance(a,b):
 lat1,lat2=math.radians(a['lat']),math.radians(b['lat']);dlat=lat2-lat1;dlon=math.radians(b['lng']-a['lng'])
 h=math.sin(dlat/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
 return 6371008.8*2*math.asin(min(1,math.sqrt(h)))

def same_record(a,b):
 if a['id']==b['id']:return a['kind']==b['kind']
 if a['kind']!=b['kind'] or a['category']!=b['category']:return False
 if a.get('start_date','')!=b.get('start_date',''):return False
 if a['id']==b['id']:return True
 number_a=re.search(r'\b\d+[a-z]?',a['address'].split(',')[0],re.I);number_b=re.search(r'\b\d+[a-z]?',b['address'].split(',')[0],re.I)
 if number_a and number_b and number_a[0].casefold()!=number_b[0].casefold():return False
 name_a,name_b=venue_name(a['name']),venue_name(b['name'])
 if min(len(name_a),len(name_b))<4:return False
 similar=name_a==name_b or SequenceMatcher(None,name_a,name_b).ratio()>=.88
 # Same-brand locations at different addresses must remain distinct.
 street_a=norm(a['address'].split(',')[0]).replace('strasse','str')
 street_b=norm(b['address'].split(',')[0]).replace('strasse','str')
 same_address=bool(number_a and number_b) and street_a==street_b and norm(a['city'])==norm(b['city'])
 return similar and (distance(a,b)<=150 or (same_address and distance(a,b)<=1000))

def provenance(p):
 items=p.get('sources') or [{'name':p.get('source_name') or 'Первичный источник','url':p['source_url']}]
 return [x for x in items if isinstance(x,dict) and isinstance(x.get('url'),str) and x['url'].startswith('https://')]

def merge_records(current,incoming):
 result=list(current)
 for p in incoming:
  if not p.get('source_url','').startswith('https://'):continue
  if not all(isinstance(p.get(k),str) and p[k] for k in ('id','name','city','address')):continue
  if not (47<=p.get('lat',0)<=55.2 and 5.5<=p.get('lng',0)<=15.6):continue
  index=next((i for i,old in enumerate(result) if same_record(old,p)),None)
  if index is None:
   p=dict(p);p['sources']=provenance(p);result.append(p);continue
  old=result[index];combined=list({(x['name'],x['url']):x for x in provenance(old)+provenance(p)}.values())
  # Stable IDs preserve saved favourites. Published source coordinates can replace approximate geocodes.
  updated=dict(old)
  if old.get('precision')!='exact' and p.get('precision')=='exact':
   updated.update({k:p[k] for k in ('lat','lng','address','precision')})
  if old.get('source_url')==p.get('source_url'):
   updated.update({k:v for k,v in p.items() if k not in ('id','sources','verified')})
  updated['aliases']=list(dict.fromkeys(old.get('aliases',[])+p.get('aliases',[])+([p['id']] if old['id']!=p['id'] else [])))
  updated['checked_at']=max(old.get('checked_at',''),p.get('checked_at',''));updated['sources']=combined
  result[index]=updated
 return result

def main():
 parser=argparse.ArgumentParser();parser.add_argument('files',nargs='+');args=parser.parse_args()
 current=json.loads((ROOT/'dist/catalog.json').read_text(encoding='utf-8'))
 before=len(current)
 current=merge_records([],current)
 for name in args.files:
  rows=json.loads(Path(name).read_text(encoding='utf-8'))
  if not isinstance(rows,list):raise SystemExit('Ожидается список записей: '+name)
  current=merge_records(current,rows)
 from .descriptions import enrich
 current=enrich(current)
 ids=[p['id'] for p in current]
 if len(ids)!=len(set(ids)):raise SystemExit('Повторяющиеся ID; каталог не изменён')
 file=ROOT/'dist/catalog.json';temporary=file.with_suffix('.tmp');temporary.write_text(json.dumps(current,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(file)
 sources=json.loads((ROOT/'dist/sources.json').read_text(encoding='utf-8'))
 for s in sources:
  count=sum(any(x['name']==s['name'] for x in provenance(p)) for p in current)
  if count:s['status']=f'Импортировано: {count}';s['last_import']=dt.date.today().isoformat()
 (ROOT/'dist/sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')
 stats={'before':before,'total':len(current),'added':len(current)-before,'places':sum(p['kind']=='place' for p in current),'events':sum(p['kind']=='event' for p in current),'cities':len({p['city'] for p in current})}
 (ROOT/'dist/catalog-meta.json').write_text(json.dumps(dict(stats,updated_at=dt.datetime.now(dt.timezone.utc).isoformat()),ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(stats,ensure_ascii=False))
if __name__=='__main__':main()
