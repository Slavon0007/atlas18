"""Additional thematic directories, including public Poppen.de venue lists."""
import argparse, datetime as dt, hashlib, json, re
from pathlib import Path
from urllib.parse import urljoin,urlparse
from backend.collector import walk,parse_jsonld,deduplicate
from backend.expand import ROOT,PublicClient,clean,links,record

POPPEN_CATEGORIES={
 'swingerclub':('club','/locations/sex/swingerclub'),
 'pornokinos-sex-shops':('cinema','/locations/sex/pornokinos-sex-shops'),
 'parkplatzsex':('outdoor','/locations/public-sex/parkplatzsex'),
 'fkk-sex-outdoor':('outdoor','/locations/public-sex/fkk-sex-outdoor'),
 'fetisch-bdsm-clubs':('club','/locations/sex/fetisch-bdsm-clubs'),
 'stammtisch':('community','/locations/sex/stammtisch'),
}

def poppen_payload(html):
 marker=re.search(r'"__QUERY_STATE__"\s*:',html)
 if not marker:return None
 try:state,_=json.JSONDecoder().raw_decode(html[marker.end():].lstrip())
 except ValueError:return None
 for node in walk(state):
  if isinstance(node.get('locations'),list) and str(node.get('page_url','')).startswith('/locations/'):
   return node
 return None

def usable_public_place(name,street,zipcode):
 text=str(name)+' '+str(street or '')
 if re.search(r'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}',text,re.I):return False
 if re.search(r'(?<!\d)(?:\+49|0049|01[5-7])[\s()/.-]*\d(?:[\s()/.-]*\d){6,}',text):return False
 if re.search(r'überall|ueberall|nach absprache|auf anfrage|in der nähe|in der naehe|und umgebung|bei mir|bei uns|privatadresse|privatwohnung|nach vereinbarung',text,re.I):return False
 if re.search(r'\bwohnung\b|zu hause|zuhause',str(name),re.I):return False
 named_zips=re.findall(r'(?<!\d)\d{5}(?!\d)',str(name))
 if named_zips and str(zipcode or '') not in named_zips:return False
 return True

def parse_poppen(html,origin='https://www.poppen.de',source_name='Poppen.de',category_aliases=None):
 payload=poppen_payload(html)
 if not payload:return [],None
 rows=[]
 for place in payload['locations']:
  # Whitelist only place fields. Never traverse creator / owner / media / member objects.
  if not isinstance(place,dict) or place.get('cms_type') not in ('place','club') or place.get('status_string')!='open':continue
  kind=str((place.get('category') or {}).get('category_url_name','')).casefold()
  kind=(category_aliases or {}).get(kind,kind)
  if kind not in POPPEN_CATEGORIES:continue
  geo=place.get('geo_location') or {}
  if geo.get('country_iso')!='DE':continue
  try:lat,lng=float(geo['lat']),float(geo['lon'])
  except (ValueError,TypeError,KeyError):continue
  path=place.get('profile_url','');id=str(place.get('cms_id',''))
  if not re.fullmatch(r'\d+',id) or not path.startswith('/germany/') or '/locations/' not in path:continue
  raw=place.get('raw_location') or {};street=raw.get('location_street') if isinstance(raw,dict) else ''
  if not usable_public_place(place.get('name',''),street,geo.get('zipcode')):continue
  address=', '.join(str(s).strip() for s in [street or place.get('name'),geo.get('zipcode')] if s)
  row=record(place.get('name',''),geo.get('city',''),address,lat,lng,POPPEN_CATEGORIES[kind][0],origin+path,source_name,'Публичная карточка места '+source_name+'. Название, адрес и координаты — из записи места, а не из профиля автора. Метка сообщества не подтверждает текущую активность, режим работы или разрешение на сексуальные действия.')
  if row:row['id']=('poppen-' if source_name=='Poppen.de' else 'gayde-')+id;row['region']=geo.get('region','');row['tags']=[(place.get('category') or {}).get('category_name',kind)];rows.append(row)
 return rows,{k:payload.get(k) for k in ('page','limit','total','page_url')}

def cache_safe_poppen(client,url,html):
 payload=poppen_payload(html)
 if not payload:return
 clean_places=[]
 for p in payload['locations']:
  if not isinstance(p,dict):continue
  safe={k:p.get(k) for k in ('cms_id','cms_type','profile_url','status_string','name')}
  geo=p.get('geo_location') or {};safe['geo_location']={k:geo.get(k) for k in ('country_iso','region','city','zipcode','lat','lon')}
  cat=p.get('category') or {};safe['category']={k:cat.get(k) for k in ('category_url_name','category_name')}
  raw=p.get('raw_location') or {};safe['raw_location']={'location_street':raw.get('location_street')} if isinstance(raw,dict) else {}
  clean_places.append(safe)
 safe_payload={k:payload.get(k) for k in ('page','limit','total','page_url')};safe_payload['locations']=clean_places
 state={'queries':[{'state':{'data':safe_payload}}]}
 # Persist a stripped page containing venue data and pagination only, without member objects.
 paging=[u for u in links(html,url) if u.startswith(url.split('?')[0]+'?page=')]
 safe_html='<script>Object.assign(window,'+json.dumps({'__QUERY_STATE__':state},ensure_ascii=False)+');</script>'
 safe_html+=''.join('<a href="'+u+'">page</a>' for u in paging)
 (client.cache/(hashlib.sha256(url.encode()).hexdigest()+'.txt')).write_text(safe_html,encoding='utf-8')

def poppen(client,limit):
 rows=[];category_reports=[]
 for kind,(category,path) in POPPEN_CATEGORIES.items():
  base='https://www.poppen.de'+path;pending=[base];seen=set();found=[];meta=None
  max_pages=max(15,min(80,(limit//20)+10))
  while pending and len(found)<limit and len(seen)<max_pages:
   url=pending.pop(0)
   if url in seen:continue
   seen.add(url)
   try:
    html=client.get(url);parsed,meta=parse_poppen(html)
    if not meta:raise RuntimeError('Публичные данные мест отсутствуют')
    found.extend(parsed)
    for link in links(html,url):
     if re.fullmatch(re.escape(base)+r'\?page=\d+',link) and link not in seen and link not in pending:pending.append(link)
    cache_safe_poppen(client,url,html)
   except Exception as e:client.errors.append({'source':'Poppen.de','url':url,'error':str(e)[:160]})
  unique=deduplicate(found[:limit])
  category_reports.append({'category':kind,'pages':len(seen),'records':len(unique),'source_total':(meta or {}).get('total'),'has_more':bool(meta and (meta.get('page',1)*meta.get('limit',24)<meta.get('total',0)))})
  rows.extend(unique);print(json.dumps({'progress':'Poppen.de','category':kind,'pages':len(seen),'records':len(unique)},ensure_ascii=False),flush=True)
 client.metrics.update(categories=category_reports,limited=any(c['has_more'] for c in category_reports))
 return rows

def swing_directory(client,limit):
 url='https://swing.directory/de/deutschland/';html=client.get(url);m=re.search(r'const areaMap\s*=\s*',html)
 if not m:return []
 data,_=json.JSONDecoder().raw_decode(html[m.end():]);types={}
 for ident,body in re.findall(r'<article[^>]*id="([^"]+)"[^>]*>(.*?)</article>',html,re.S):
  badge=re.search(r'type-badge type-([\w-]+)',body)
  if badge:types[ident]=badge[1]
 rows=[];priority={'Bestätigt':0,'Wahrscheinlich relevant':1,'Vorher prüfen':2}
 for p in sorted(data.get('markers',[]),key=lambda p:(priority.get(p.get('statusLabel'),3),p.get('name',''))):
  t=types.get(p.get('id'),'');status=p.get('statusLabel','')
  if p.get('markerCategory')!='fixed' or 'route' in t or 'event-organizer' in t:continue
  if re.search(r'closed|inaktiv|geschlossen',status,re.I):continue
  if status=='Vorher prüfen':continue
  location=p.get('location','').split(' / ');city=location[0].strip()
  if not location or location[-1].strip() not in ('Deutschland','Germany'):continue
  try:lat,lng=float(p['lat']),float(p['lng'])
  except (ValueError,TypeError,KeyError):continue
  category='cinema' if 'cinema' in t else 'club'
  row=record(p.get('name',''),city,p.get('locationLabel') or p.get('location'),lat,lng,category,url+'#'+p['id'],'Swing.directory','Место из карты Swing Directory. Статус самого справочника: '+status+'. Это не независимая проверка. Условия посещения и текущую работу уточняйте у первоисточника.')
  if row:row['precision']='exact' if p.get('precision')=='exact' else 'approximate';row['tags']=[t.replace('-',' ')];rows.append(row)
  if len(rows)>=limit:break
 return rows

def gay_location(client,limit):
 page='https://www.gay-location.de/gay-cruising/deutschland';html=client.get(page)
 match=re.search(r'data-endpoint="([^"]+)"',html)
 if not match:return []
 url=match[1].replace('&amp;','&')
 if not url.startswith(page):raise RuntimeError('Неожиданный endpoint карты')
 features=json.loads(client.get(url)).get('features',[]);rows=[]
 for feature in features[:limit]:
  p=feature.get('properties') or {};coords=(feature.get('geometry') or {}).get('coordinates') or [];link=p.get('link','')
  if len(coords)<2 or not link.startswith('https://www.gay-location.de/'):continue
  # Detail schema provides the actual city/address and distinguishes a club from an outdoor place.
  try:
   body=client.get(link);source={'name':'Gay-Location','url':link,'category':'club'};parsed=parse_jsonld(body,source)
   for row in parsed:
    if re.sub(r'\W+','',row['name']).casefold()!=re.sub(r'\W+','',p.get('title','')).casefold():continue
    row['source_url']=link;row['source_name']='Gay-Location';row['description']='Общедоступная карточка Gay-Location.de. Категорию и актуальные условия посещения проверяйте у заведения. Данные не означают гарантированную активность.';row['tags']=['Cruising / darkroom'];
    if re.search(r'parkplatz|wald|wäld|strand|\bsee\b|ufer|tiergarten|rastplatz|baggersee',row['name'],re.I):row['category']='outdoor'
    elif re.search(r'kino|cinema|erotikshop|gayshop',row['name'],re.I):row['category']='cinema'
    rows.append(row)
  except Exception as e:client.errors.append({'source':'Gay-Location','url':link,'error':str(e)[:160]})
 return rows

def parse_adult_lifestyle(html,source):
 # Recover address locality from the site's explicit visible address, never from a guessed name.
 matches=re.findall(r'<span[^>]*class="[^"]*drts-location-address[^"]*"[^>]*>(.*?)</span>',html,re.S|re.I)
 visible=clean(matches[0]) if matches else ''
 address_match=re.search(r',\s*(\d{5})\s+([^,]+)',visible)
 if address_match:
  from backend.collector import walk
  for raw in re.findall(r'<script[^>]*type=[\x22\x27]application/ld\+json[\x22\x27][^>]*>(.*?)</script>',html,re.S|re.I):
   try:block=json.loads(raw)
   except ValueError:continue
   changed=False
   for item in walk(block):
    address=item.get('address')
    if isinstance(address,dict) and item.get('geo') and not address.get('addressLocality'):
     address['addressLocality']=address_match[2].strip();address['postalCode']=address_match[1];changed=True
   if changed:html+='<script type="application/ld+json">'+json.dumps(block)+'</script>'
 return deduplicate(parse_jsonld(html,source))

def adult_lifestyle(client,limit):
 base='https://www.adult-lifestyle.de/al/kategorie/erotik-clubs-und-co/';pending=[base];seen=set();details=[];rows=[]
 while pending and len(details)<limit and len(seen)<25:
  u=pending.pop(0)
  if u in seen:continue
  seen.add(u)
  for link in links(client.get(u),u):
   if re.fullmatch(r'https://www\.adult-lifestyle\.de/al/[^/#]+/',link) and link not in details:details.append(link)
   if link.startswith(base+'page/') and link not in seen and link not in pending:pending.append(link)
 skipped=0
 for link in details[:limit]:
  try:
   parsed=parse_adult_lifestyle(client.get(link),{'name':'Adult Lifestyle','url':link,'category':'club'})
   if not parsed:skipped+=1
   for row in parsed:
    row['source_url']=link;row['source_name']='Adult Lifestyle';row['description']='Публичная карточка заведения из раздела «Clubs & Co» Adult Lifestyle. Фактические адрес и координаты — из структурированных данных. Условия посещения уточняйте у заведения.'
    if re.search(r'kino|cinema',row['name'],re.I):row['category']='cinema'
    rows.append(row)
  except Exception as e:client.errors.append({'source':'Adult Lifestyle','url':link,'error':str(e)[:160]})
 client.metrics.update(discovered=len(details),visited=min(limit,len(details)),skipped=skipped,limited=len(details)>limit)
 return rows

ADAPTERS={'Poppen.de':poppen,'Swing.directory':swing_directory,'Gay-Location':gay_location,'Adult Lifestyle':adult_lifestyle}
def main():
 p=argparse.ArgumentParser();p.add_argument('--source',choices=list(ADAPTERS));p.add_argument('--limit',type=int,default=200);args=p.parse_args();client=PublicClient();rows=[];report=[]
 effective_limit=max(1,min(600,args.limit))
 for name,adapter in ADAPTERS.items():
  if args.source and args.source!=name:continue
  try:
   found=adapter(client,effective_limit);rows.extend(found);report.append({'source':name,'records':len(found),'status':'ok' if found else 'no_records'})
  except Exception as e:report.append({'source':name,'status':'error','error':str(e)[:160]})
  print(json.dumps(report[-1],ensure_ascii=False),flush=True)
 rows=deduplicate(rows);run=dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-additional';out=ROOT/'data/review';out.mkdir(parents=True,exist_ok=True)
 (out/(run+'.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 (out/(run+'-report.json')).write_text(json.dumps({'sources':report,'errors':client.errors},ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'output':str(out/(run+'.json')),'records':len(rows),'errors':len(client.errors)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
