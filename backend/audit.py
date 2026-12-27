"""Live source audit. Separates catalogue inventory from the latest collection result."""
import argparse,datetime as dt,json,re,time
from pathlib import Path
from backend.expand import PublicClient,clean
from backend.collector import deduplicate,parse_jsonld,parse_lab,crawl_joy
ROOT=Path(__file__).resolve().parents[1]

def official_venue(client,source):
 from backend.publish_catalog import norm
 from backend.expand import record
 seed=source['venue_seed'];html=client.get(source.get('verification_url') or source['url']);text=norm(clean(html))
 street=seed['address'].split(',')[0];zipcode=re.search(r'\b\d{5}\b',seed['address'])
 if norm(street) not in text or (zipcode and zipcode[0] not in text):
  raise ValueError('Адрес на официальной странице не совпадает с зарегистрированным адресом')
 row=record(seed['name'],seed['city'],seed['address'],seed['lat'],seed['lng'],source['category'],source.get('verification_url') or source['url'],source['name'],'Название и адрес сверены с официальной контактной страницей. Координаты взяты из существующей записи каталога; программу и правила входа проверяйте у заведения.')
 row['precision']='approximate';row['verified']=True
 return [row]

def collection_status(rows,errors,metrics):
 if not rows and errors:
  return 'blocked' if any(re.search(r'robots|403|401|429',str(e),re.I) for e in errors) else 'error'
 if rows and (errors or metrics.get('skipped',0)):return 'partial'
 return 'ok' if rows else 'empty'

def collect(source,client,limit):
 adapter=source.get('adapter')
 if adapter=='community':
  from backend.community import collect as collect_community
  return collect_community(client,source,limit)
 if adapter=='extras':
  from backend.extras import ADAPTERS
  return ADAPTERS[source['name']](client,limit)
 if adapter=='additional':
  from backend.additional import ADAPTERS
  return ADAPTERS[source['name']](client,limit)
 if adapter=='expanded':
  from backend.expand import ADAPTERS
  return ADAPTERS[source['name']](client,limit)
 if adapter=='official_venue':
  client.metrics['limited']=False
  return official_venue(client,source)
 if adapter=='joy':return crawl_joy(source,ROOT/'.cache',limit,client=client)
 html=client.get(source['url'])
 if adapter=='lab':
  client.metrics['limited']=False
  return parse_lab(html,source)
 if adapter=='jsonld':return parse_jsonld(html,source)
 raise ValueError('Адаптер не подключён')

def audit(sources,limit=12,fresh=True):
 results=[];candidates=[];client=PublicClient(max_age=0 if fresh else 86400)
 for source in sources:
  client.metrics={}
  start=time.monotonic();error_start=len(client.errors);requests=client.requests;cached=client.cache_hits
  result={'name':source['name'],'url':source['url'],'enabled':bool(source.get('enabled')),'adapter':source.get('adapter'),'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'limit':limit}
  try:
   if source.get('enabled'):
    rows=deduplicate(collect(source,client,limit));candidates.extend(rows)
    errors=client.errors[error_start:];result.update(status=collection_status(rows,errors,client.metrics),records=len(rows),errors=errors,limited=client.metrics.get('limited',len(rows)>=limit))
   else:
    html=client.get(source['url']);result.update(status='not_connected',reachable=True,records=0,limited=False)
  except Exception as exc:
   message=str(exc)[:240]
   result.update(status='blocked' if re.search(r'robots|403|401|429',message,re.I) else 'error',records=0,message=message,errors=client.errors[error_start:])
  result.update(requests=client.requests-requests,cache_hits=client.cache_hits-cached,duration_seconds=round(time.monotonic()-start,2),metrics=client.metrics)
  results.append(result);print(json.dumps({k:result.get(k) for k in ('name','status','records','requests','message')},ensure_ascii=False),flush=True)
 return results,deduplicate(candidates)

def main():
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=12);p.add_argument('--source',action='append');p.add_argument('--cached',action='store_true');p.add_argument('--active-only',action='store_true');args=p.parse_args()
 sources=json.loads((ROOT/'dist/sources.json').read_text(encoding='utf-8'));sources=[s for s in sources if (not args.source or s['name'] in args.source) and (not args.active_only or s.get('enabled'))]
 if not sources:raise SystemExit('Нет выбранных источников')
 results,rows=audit(sources,args.limit,not args.cached);stamp=dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-audit';out=ROOT/'data/review';out.mkdir(parents=True,exist_ok=True)
 (out/(stamp+'.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 report={'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'fresh':not args.cached,'sources':results,'sample_limit':args.limit}
 (out/(stamp+'-report.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'report':str(out/(stamp+'-report.json')),'data':str(out/(stamp+'.json')),'records':len(rows)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
