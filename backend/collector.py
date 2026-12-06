"""Atlas 18 public-source collector. Python stdlib only. No account scraping.
Writes review candidates; never silently publishes unverified records.
Run: python -m backend.collector [--source 'Lab.oratory']
"""
import argparse, datetime as dt, hashlib, json, re, time
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, urljoin
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

ROOT=Path(__file__).resolve().parents[1]
UA='Atlas18Catalog/1.0'

class Page(HTMLParser):
 def __init__(self):
  super().__init__();self.blocks=[];self.lines=[];self.maps=[];self.links=[];self._json=False;self._buf=[];self._hide=0
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and a.get('href'):self.links.append(a['href'])
  if a.get('data-map_box_model'):
   try:self.maps.append(json.loads(a['data-map_box_model']))
   except ValueError:pass
  if tag=='script':
   self._json=a.get('type','').lower()=='application/ld+json';self._buf=[]
  if tag in ('script','style'):self._hide+=1
  if tag in ('br','div','p','li','h1','h2','h3','tr'):self.lines.append('\n')
 def handle_endtag(self,tag):
  if tag=='script' and self._json:
   try:self.blocks.append(json.loads(''.join(self._buf)))
   except ValueError:pass
   self._json=False
  if tag in ('script','style'):self._hide=max(0,self._hide-1)
  if tag in ('div','p','li','h1','h2','h3','tr','a'):self.lines.append('\n')
 def handle_data(self,data):
  if self._json:self._buf.append(data)
  elif not self._hide:self.lines.append(data)

def walk(node):
 if isinstance(node,list):
  for item in node:yield from walk(item)
 elif isinstance(node,dict):
  yield node
  for item in node.values():yield from walk(item)

def http_url(value,base=''):
 if not isinstance(value,str):return ''
 value=urljoin(base,value)
 return value if urlparse(value).scheme in ('https','http') else ''

def parse_jsonld(html,source):
 page=Page();page.feed(html);rows=[]
 for block in page.blocks:
  for item in walk(block):
   kinds=item.get('@type',[]);kinds=[kinds] if isinstance(kinds,str) else kinds
   if not set(kinds)&{'Event','SocialEvent','DanceEvent','MusicEvent','NightClub','MovieTheater','Place','LocalBusiness'}:continue
   event=any(k.endswith('Event') for k in kinds)
   location=item.get('location') or item
   if isinstance(location,list):location=next((x for x in location if isinstance(x,dict)),{})
   if not isinstance(location,dict):continue
   geo=location.get('geo') or item.get('geo') or {}
   if not isinstance(geo,dict):geo={}
   try:lat,lng=float(geo['latitude']),float(geo['longitude'])
   except (ValueError,TypeError,KeyError):continue
   if not (47<=lat<=55.2 and 5.5<=lng<=15.6):continue
   address=location.get('address') or {}
   if not isinstance(address,dict):continue
   country=address.get('addressCountry','')
   if isinstance(country,dict):country=country.get('name') or country.get('@id') or ''
   if country and str(country).casefold() not in ('de','germany','deutschland'):continue
   name=item.get('name');city=address.get('addressLocality');street=address.get('streetAddress')
   if not all(isinstance(s,str) and s.strip() for s in [name,city,street]):continue
   start=item.get('startDate','')
   if event:
    try:dt.date.fromisoformat(start[:10])
    except (ValueError,TypeError):continue
    if item.get('eventStatus','').endswith(('EventCancelled','EventPostponed')):continue
   url=http_url(item.get('url'),source['url']) or source['url']
   key='|'.join([name,city,street,start[:10] if event else ''])
   rows.append(dict(id='src-'+hashlib.sha256(key.encode()).hexdigest()[:18],name=name[:160],city=city,address=street,lat=lat,lng=lng,source_url=url,source_name=source['name'],category=source['category'],kind='event' if event else 'place',start_date=start[:10] if event else '',end_date=str(item.get('endDate') or start)[:10] if event else '',description='Информация из структурированных данных источника. Требует редакционной проверки.',tags=[],precision='exact',verified=False,checked_at=dt.date.today().isoformat()))
 return rows

def parse_lab(html,source):
 page=Page();page.feed(html)
 lines=[re.sub(r'\s+',' ',x).strip() for x in ''.join(page.lines).splitlines() if x.strip()]
 rows=[]
 for index,line in enumerate(lines):
  match=re.fullmatch(r'(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{2}:\d{2}))?',line)
  if not match or not match[4]:continue
  try:date=dt.date(int(match[3]),int(match[2]),int(match[1]))
  except ValueError:continue
  title=lines[index+1] if index+1<len(lines) else ''
  if not title or title=='CLOSED' or date<dt.date.today():continue
  rows.append(dict(id='lab-'+date.isoformat(),name=title[:140]+' · Lab.oratory',kind='event',category='club',city='Berlin',address='Am Wriezener Bahnhof, 10243',lat=52.5107,lng=13.4432,source_url=source['url'],source_name=source['name'],start_date=date.isoformat(),end_date=date.isoformat(),time=match[4],description='Событие из публичного календаря Lab.oratory. Перед посещением проверьте тему, дресс-код и правила входа.',tags=['FLINTA'] if 'FLINTA' in title else ['Тематический вечер'],precision='approximate',verified=False,checked_at=dt.date.today().isoformat()))
 return rows

def parse_joy(html,source,url):
 page=Page();page.feed(html);rows=[]
 # Only the public business schema and venue map are used; personal profiles are excluded.
 businesses=[item for block in page.blocks for item in walk(block) if item.get('@type') in ('AdultEntertainment','NightClub','MovieTheater','LocalBusiness')]
 for item in businesses:
  address=item.get('address') or {}
  if not isinstance(address,dict) or address.get('addressCountry','').lower() not in ('de','deutschland','germany'):continue
  city=address.get('addressLocality');street=address.get('streetAddress');name=item.get('name')
  if not all(isinstance(s,str) and s.strip() for s in (city,street,name)):continue
  point=next((m for m in page.maps if m.get('city')==city and m.get('street')==street),None)
  if not point:continue
  try:lat,lng=float(point['lat']),float(point['lon'])
  except (ValueError,TypeError,KeyError):continue
  if not (47<=lat<=55.2 and 5.5<=lng<=15.6):continue
  rows.append(dict(id='joy-'+re.search(r'/(?:club|cinema)/(\d+)',url)[1],name=name[:160],kind='place',category=source['category'],city=city,address=street+', '+str(address.get('postalCode','')),lat=lat,lng=lng,source_url=url,source_name=source['name'],description='Общедоступная карточка заведения JOYclub. Адрес и координаты получены из открытых данных карточки. Программу, часы работы и правила входа проверяйте у заведения.',tags=[],precision='exact',verified=False,checked_at=dt.date.today().isoformat()))
 return rows

def cached_fetch(url,cache):
 file=cache/(hashlib.sha256(url.encode()).hexdigest()+'.html')
 return file.read_text(encoding='utf-8') if file.exists() and time.time()-file.stat().st_mtime<3600 else fetch(url,file)

def crawl_joy(source,cache,limit):
 html=cached_fetch(source['url'],cache);page=Page();page.feed(html)
 page.links=[unescape(x) for x in re.findall(r'href=[\x22\x27]([^\x22\x27]+)',html)]
 region_links=list(dict.fromkeys(u for u in page.links if u.startswith(source['url']) and u.endswith('.html')))
 profiles=list(dict.fromkeys(u for u in page.links if re.fullmatch(r'https://www\.joyclub\.de/(?:club|cinema)/\d+\.[\w-]+\.html',u)))
 for region in region_links:
  if len(profiles)>=limit:break
  try:
   p=Page();region_html=cached_fetch(region,cache);p.feed(region_html)
   p.links=[unescape(x) for x in re.findall(r'href=[\x22\x27]([^\x22\x27]+)',region_html)]
   profiles=list(dict.fromkeys(profiles+[u for u in p.links if re.fullmatch(r'https://www\.joyclub\.de/(?:club|cinema)/\d+\.[\w-]+\.html',u)]))
  except Exception:continue
 rows=[];failures=0
 for url in profiles[:limit]:
  try:rows.extend(parse_joy(cached_fetch(url,cache),source,url))
  except Exception:failures+=1
 print(json.dumps({'progress':source['name'],'visited':min(len(profiles),limit),'parsed':len(rows),'errors':failures},ensure_ascii=False),flush=True)
 return rows

def fetch(url,cache):
 parsed=urlparse(url);origin=f'{parsed.scheme}://{parsed.netloc}'
 rp=RobotFileParser();rp.set_url(origin+'/robots.txt')
 try:
  request=Request(origin+'/robots.txt',headers={'User-Agent':UA})
  with urlopen(request,timeout=25) as response:rp.parse(response.read(1000000).decode('utf-8','replace').splitlines())
 except Exception as exc:raise RuntimeError('robots.txt недоступен; импорт остановлен') from exc
 if not rp.can_fetch(UA,url):raise RuntimeError('robots.txt запрещает сбор')
 delay=max(1.1,rp.crawl_delay(UA) or 0);time.sleep(delay)
 request=Request(url,headers={'User-Agent':UA,'Accept':'text/html'})
 with urlopen(request,timeout=30) as response:
  if urlparse(response.url).netloc!=parsed.netloc:raise RuntimeError('Редирект на другой домен требует проверки')
  if 'text/html' not in response.headers.get('Content-Type',''):raise RuntimeError('Источник не HTML')
  body=response.read(5_000_001)
  if len(body)>5_000_000:raise RuntimeError('Страница превышает лимит 5 МБ')
  html=body.decode(response.headers.get_content_charset() or 'utf-8','replace')
 cache.write_text(html,encoding='utf-8')
 return html

def deduplicate(rows):
 result={}
 for p in rows:
  key=(p['name'].casefold(),p['city'].casefold(),p['address'].casefold(),p.get('start_date',''))
  result[key]=p
 return list(result.values())

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--source');parser.add_argument('--limit',type=int,default=30);args=parser.parse_args()
 sources=json.loads((ROOT/'dist/sources.json').read_text(encoding='utf-8'))
 selected=[s for s in sources if s.get('enabled') and (not args.source or s['name']==args.source)]
 if not selected:raise SystemExit('Нет подключённых источников с таким именем')
 cache=ROOT/'.cache';cache.mkdir(exist_ok=True)
 candidates=[];report=[]
 for s in selected:
  try:
   if s['adapter']=='additional':
    from .additional import PublicClient,ADAPTERS
    rows=ADAPTERS[s['name']](PublicClient(),max(1,min(250,args.limit)))
   elif s['adapter']=='expanded':
    from .expand import PublicClient,ADAPTERS
    rows=ADAPTERS[s['name']](PublicClient(),max(1,min(250,args.limit)))
   elif s['adapter']=='joy':rows=crawl_joy(s,cache,max(1,min(300,args.limit)))
   else:
    html=cached_fetch(s['url'],cache)
    rows=parse_lab(html,s) if s['adapter']=='lab' else parse_jsonld(html,s)
   candidates.extend(rows);report.append({'source':s['name'],'status':'ok' if rows else 'no_structured_records','count':len(rows)})
  except Exception as exc:report.append({'source':s['name'],'status':'error','message':str(exc)[:200]})
 candidates=deduplicate(candidates)
 # An atomic review queue per run; current published catalogue is left intact.
 run=dt.datetime.now().strftime('%Y%m%d-%H%M%S')
 output=ROOT/'data/review';output.mkdir(parents=True,exist_ok=True)
 (output/(run+'.json')).write_text(json.dumps(candidates,ensure_ascii=False,indent=2),encoding='utf-8')
 (output/(run+'-report.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'candidates':len(candidates),'output':str(output),'report':report},ensure_ascii=False))

if __name__=='__main__':main()
