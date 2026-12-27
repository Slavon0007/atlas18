"""Additional public venue sources for Atlas 18. No profiles, comments or images are imported."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, re, time
from pathlib import Path
from html import unescape
from urllib.parse import urljoin, urlparse, urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
from backend.collector import Page, parse_jsonld, deduplicate
ROOT=Path(__file__).resolve().parents[1]
UA='Atlas18Catalog/1.1 (public venue directory)'

def clean(text):
 return re.sub(r'\s+',' ',unescape(re.sub(r'<[^>]+>',' ',text))).strip()

def links(html,base):
 return list(dict.fromkeys(urljoin(base,unescape(x)) for x in re.findall(r'href=[\x22\x27]([^\x22\x27]+)',html)))

class PublicClient:
 def __init__(self,max_age=86400):
  self.max_age=max_age;self.metrics={};self.requests=0;self.cache_hits=0
  self.cache=ROOT/'.cache/expanded';self.cache.mkdir(parents=True,exist_ok=True);self.robots={};self.last={};self.errors=[]
 def allowed(self,url):
  p=urlparse(url);origin=p.scheme+'://'+p.netloc
  if origin not in self.robots:
   rp=RobotFileParser();rp.set_url(origin+'/robots.txt')
   try:
    with urlopen(Request(origin+'/robots.txt',headers={'User-Agent':UA}),timeout=20) as r:rp.parse(r.read(1_000_000).decode('utf-8','replace').splitlines())
   except HTTPError as e:
    if e.code in (404,410):rp.parse(['User-agent: *','Allow: /'])
    else:raise RuntimeError('robots.txt HTTP '+str(e.code)) from e
   self.robots[origin]=rp
  rp=self.robots[origin]
  if not rp.can_fetch(UA,url):raise RuntimeError('robots.txt запрещает сбор')
  return max(1.1,rp.crawl_delay(UA) or 0)
 def get(self,url,api=False):
  if urlparse(url).scheme!='https':raise ValueError('Требуется HTTPS')
  if api and not url.startswith('https://photon.komoot.io/api/'):
   raise ValueError('Неизвестный геокодер API')
  delay=1.5 if api else self.allowed(url);host=urlparse(url).netloc;file=self.cache/(hashlib.sha256(url.encode()).hexdigest()+'.txt')
  if file.exists() and time.time()-file.stat().st_mtime<(2592000 if api else self.max_age):
   self.cache_hits+=1;return file.read_text(encoding='utf-8')
  wait=delay-(time.monotonic()-self.last.get(host,0))
  if wait>0:time.sleep(wait)
  self.last[host]=time.monotonic()
  self.requests+=1
  with urlopen(Request(url,headers={'User-Agent':UA,'Accept':'text/html, application/json'}),timeout=25) as r:
   if urlparse(r.url).netloc.removeprefix('www.')!=host.removeprefix('www.'):raise RuntimeError('Редирект на другой сайт')
   raw=r.read(5_000_001)
   if len(raw)>5_000_000:raise RuntimeError('Ответ более 5 МБ')
   text=raw.decode(r.headers.get_content_charset() or 'utf-8','replace')
  file.write_text(text,encoding='utf-8');return text
 def geocode(self,query):
  # Documented Photon API, not an HTML crawl. Small, sequential, disk-cached batch.
  # https://github.com/komoot/photon/blob/master/docs/api-v1.md
  url='https://photon.komoot.io/api/?'+urlencode({'q':query,'lang':'de','limit':3,'bbox':'5.5,47,15.6,55.2'})
  features=json.loads(self.get(url,api=True)).get('features',[])
  for feature in features:
   p=feature.get('properties',{});coords=feature.get('geometry',{}).get('coordinates',[])
   if p.get('countrycode','').lower()!='de' or len(coords)<2:continue
   return {'lat':float(coords[1]),'lng':float(coords[0]),'city':p.get('city') or p.get('town') or p.get('village') or p.get('county'),'region':p.get('state',''),'geocode_label':p.get('name','')}
  return None

def record(name,city,address,lat,lng,category,url,source,description,**extra):
 if not name or not city or not address or not (47<=lat<=55.2 and 5.5<=lng<=15.6):return None
 key='|'.join([source,url,name])
 return dict(id='ext-'+hashlib.sha256(key.encode()).hexdigest()[:18],name=name[:160],kind='place',category=category,city=city,address=address,lat=lat,lng=lng,source_url=url,source_name=source,description=description,tags=[],precision='approximate',verified=False,checked_at=dt.date.today().isoformat(),**extra)

def swingerclubs(client,limit):
 source={'name':'Swingerclubs','url':'https://www.swingerclubs.de/place/category/swingerclubs/','category':'club'}
 pending=[source['url']];seen=set();details=[];rows=[]
 while pending and len(details)<limit and len(seen)<40:
  u=pending.pop(0)
  if u in seen:continue
  seen.add(u)
  try:
   html=client.get(u)
   for link in links(html,u):
    if re.fullmatch(r'https://www\.swingerclubs\.de/place/[^/#]+/',link) and link.rsplit('/',2)[1] not in ('feed','category'):
     if link not in details:details.append(link)
    if re.fullmatch(re.escape(source['url'])+r'page/\d+/',link) and link not in seen and link not in pending:pending.append(link)
  except Exception as e:client.errors.append({'source':source['name'],'url':u,'error':str(e)[:160]})
 for index,url in enumerate(details[:limit]):
  try:
   html=client.get(url)
   # Directory has explicit venue schema with an address and published coordinates.
   parsed=parse_jsonld(html,dict(source,url=url))
   for p in parsed:
    if p['kind']!='place':continue
    p['source_url']=url;p['source_name']=source['name'];p['description']='Общедоступная карточка Swingerclubs.de. Адрес и координаты — из структурированных данных справочника. Режим работы и правила входа требуют проверки у заведения.'
    p['tags']=['Swinger / lifestyle'];rows.append(p)
  except Exception as e:client.errors.append({'source':source['name'],'url':url,'error':str(e)[:160]})
  if (index+1)%25==0:print(json.dumps({'progress':source['name'],'visited':index+1,'records':len(rows)},ensure_ascii=False),flush=True)
 return rows

def fkk(client,limit):
 source='FKK-Karte';base='https://www.fkk-karte.de/badeseen/_uebersicht.php'
 pending=[base];seen=set();details={};rows=[]
 while pending and len(details)<limit and len(seen)<30:
  url=pending.pop(0)
  if url in seen:continue
  seen.add(url)
  try:
   html=client.get(url)
   for href,label in re.findall(r'<a\b[^>]*href=[\x22\x27]([^\x22\x27]+)[\x22\x27][^>]*>(.*?)</a>',html,re.S|re.I):
    u=urljoin(url,unescape(href));name=clean(label)
    if not u.startswith('https://www.fkk-karte.de/badeseen/deutschland/'):continue
    if u.endswith('/_uebersicht.php'):
     if u not in seen:pending.append(u)
    elif u.endswith('.php') and name and u not in details:details[u]=name
  except Exception as e:client.errors.append({'source':source,'url':url,'error':str(e)[:160]})
 for index,(url,label) in enumerate(list(details.items())[:limit]):
  try:
   html=client.get(url);name=label
   # The linked regional entry provides lake + town; no coordinates are invented.
   parts=label.split(':',1)
   town=parts[0].strip() if len(parts)>1 else ''
   place=parts[1].strip() if len(parts)>1 else label
   point=client.geocode(place+', '+town+', Deutschland')
   if not point:continue
   if point.get('city','').startswith('Landkreis '):point['city']=town
   row=record(place+' — FKK',point['city'] or town,place+', '+(point['city'] or town),point['lat'],point['lng'],'fkk',url,source,'FKK-место из публичного регионального справочника. Метка получена геокодированием названия водоёма и города; это не точный вход и не граница FKK-зоны. Проверяйте указатели и актуальную информацию у источника. FKK не означает место сексуальных встреч.')
   if row:row['region']=point['region'];row['tags']=['FKK','Природа'];rows.append(row)
  except Exception as e:client.errors.append({'source':source,'url':url,'error':str(e)[:160]})
  if (index+1)%15==0:print(json.dumps({'progress':source,'visited':index+1,'records':len(rows)},ensure_ascii=False),flush=True)
 return rows

def parse_gayszene(html,url):
 # Only the name, public address, category and map marker are used. No forum text.
 head=html.split('<div id="pagecontent">',1)[0]
 title=re.search(r'<title>(.*?)</title>',html,re.S|re.I)
 if not title or not re.search(r'Gay Cruising',clean(title[1]),re.I):return []
 name=re.search(r'<h1[^>]*>(.*?)</h1>',html,re.S|re.I)
 address=re.search(r'<div class="para">\s*D-(\d{5})\s+(.+?)</div>',html,re.S)
 coords=re.search(r'openstreetmap\.org/\?mlat=([\d.]+)(?:&amp;|&)mlon=([\d.]+)',html)
 if not (name and address and coords):return []
 address_text=clean(address[2]);city,_,street=address_text.partition(' - ')
 if not street:street=clean(name[1])
 row=record(clean(name[1]),city,street+', '+address[1],float(coords[1]),float(coords[2]),'outdoor',url,'Gay-Szene','Место из публичной рубрики cruising Gay-Szene. Метка отражает запись справочника, а не подтверждённую активность или разрешение на сексуальные действия. Уважайте других посетителей и ограничения доступа.')
 if row:row['tags']=['Cruising','Публичный справочник'];return [row]
 return []

def gayszene(client,limit):
 home='https://gay-szene.net/';html=client.get(home)
 # The site itself advertises these major city links. Restrict to Germany.
 city_urls=list(dict.fromkeys(u for u in links(html,home) if re.fullmatch(r'https://gay-szene\.net/gay-szene-in-[^/]+/\d+/stadt.html',u)))[:25]
 details=[];rows=[]
 for city_url in city_urls:
  try:
   html=client.get(city_url)
   form=re.search(r'<form[^>]*name="waehleRubrik"[^>]*>(.*?)</form>',html,re.S)
   if not form:continue
   params=dict(re.findall(r'<input[^>]*name="([^"]+)"[^>]*value="([^"]*)"',form[1]));params['RubrikID']='17'
   filtered=client.get(city_url+'?'+urlencode(params))
   # Only public entry links are followed; no user or forum profile links.
   for u in links(filtered,city_url):
    if re.fullmatch(r'https://gay-szene\.net/[^/]+/\d+/eintrag.html',u) and u not in details:details.append(u)
  except Exception as e:client.errors.append({'source':'Gay-Szene','url':city_url,'error':str(e)[:160]})
 for index,url in enumerate(details[:limit]):
  try:rows.extend(parse_gayszene(client.get(url),url))
  except Exception as e:client.errors.append({'source':'Gay-Szene','url':url,'error':str(e)[:160]})
  if (index+1)%20==0:print(json.dumps({'progress':'Gay-Szene','visited':index+1,'records':len(rows)},ensure_ascii=False),flush=True)
 return rows

def bine(client,limit):
 url='https://www.bine.net/bi-gruppen/';html=client.get(url)
 # Each place in the official list begins with a bold city inside a paragraph.
 section=html.split('REGION 0',1)[-1]
 groups=re.split(r'<p[^>]*>\s*<strong>([^<]+)</strong>\s*:?(?:</p>)?',section,flags=re.I)
 rows=[]
 for i in range(1,len(groups)-1,2):
  city=clean(groups[i]).rstrip(':');block=groups[i+1];text=clean(block)
  # Exclude youth groups and entries without a public street+postcode; don't infer dates.
  if re.search(r'14.?27|Jugend|junge Bisexuelle|noch nicht geprüft|zur Zeit online',text,re.I):continue
  address=re.search(r'([A-ZÄÖÜ][\wÄÖÜäöüß.\- ]{2,55}(?:str(?:aße|asse|\.)|platz|weg|bleiche|damm|gasse|berg|flucht)\s*\d+[\w/\- ]{0,8})\s*,\s*(\d{5})',text,re.I)
  if not address:continue
  street=address[1].strip()
  # Remove preceding meeting prose; use the last street token(s).
  street=re.split(r'\b(?:im|in der|im Foyer|Haus|Zentrum|Restaurant)\s+',street,flags=re.I)[-1].strip(' ,')
  if not street:continue
  try:
   point=client.geocode(street+', '+address[2]+' '+city+', Deutschland')
   if not point:continue
   row=record('Би+ встречи · '+city,point['city'] or city,street+', '+address[2],point['lat'],point['lng'],'community',url+'#'+str(address[2][0]),'BiNe','Публичная би+ группа / встреча из списка BiNe. Это социальная встреча, не сексуальное мероприятие. Адрес взят из справочника и геокодирован; расписание и место могут меняться. Даты не создаются из повторяющегося расписания автоматически.')
   if row:row['tags']=['Би+','Социальные встречи'];rows.append(row)
  except Exception as e:client.errors.append({'source':'BiNe','city':city,'error':str(e)[:160]})
  if len(rows)>=limit:break
 return rows

ADAPTERS={'Swingerclubs':swingerclubs,'FKK-Karte':fkk,'Gay-Szene':gayszene,'BiNe':bine}
def main():
 p=argparse.ArgumentParser();p.add_argument('--source',choices=list(ADAPTERS));p.add_argument('--limit',type=int,default=150);args=p.parse_args()
 client=PublicClient();candidates=[];report=[]
 for name,adapter in ADAPTERS.items():
  if args.source and args.source!=name:continue
  try:
   rows=adapter(client,max(1,min(400,args.limit)));candidates.extend(rows);report.append({'source':name,'count':len(rows),'status':'ok' if rows else 'no_records'})
  except Exception as e:report.append({'source':name,'status':'error','error':str(e)[:200]})
  print(json.dumps(report[-1],ensure_ascii=False),flush=True)
 candidates=deduplicate(candidates);run=dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'-expanded';out=ROOT/'data/review';out.mkdir(parents=True,exist_ok=True)
 (out/(run+'.json')).write_text(json.dumps(candidates,ensure_ascii=False,indent=2),encoding='utf-8')
 (out/(run+'-report.json')).write_text(json.dumps({'sources':report,'errors':client.errors},ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'output':str(out/(run+'.json')),'records':len(candidates),'errors':len(client.errors)},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
