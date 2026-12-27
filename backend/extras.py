"""Additional public directories discovered during the collection audit."""
import json,re
from urllib.parse import urlparse
from backend.expand import links
from backend.collector import deduplicate,parse_jsonld

def crawl_jsonld(client,base,detail_pattern,listing_pattern,source_name,category,limit):
 pending=[base];seen=set();details=[];rows=[]
 while pending and len(details)<limit and len(seen)<32:
  url=pending.pop(0)
  if url in seen:continue
  seen.add(url)
  try:
   for link in links(client.get(url),url):
    if re.fullmatch(detail_pattern,link) and link not in details:details.append(link)
    elif listing_pattern and re.fullmatch(listing_pattern,link) and link not in seen and link not in pending:pending.append(link)
  except Exception as exc:client.errors.append({'source':source_name,'url':url,'error':str(exc)[:180]})
 for url in details[:limit]:
  try:
   found=parse_jsonld(client.get(url),{'name':source_name,'url':url,'category':category})
   for row in found:
    if row['kind']!='place':continue
    if source_name=='Sexspielzeug — Sexkinos' and not re.fullmatch(r'\d{5}',row.get('postal_code','')):continue
    row['source_url']=url;row['source_name']=source_name;row['description']='Общедоступная карточка '+source_name+'. Адрес и координаты получены из структурированных данных. Условия посещения и текущую работу проверяйте у заведения.';rows.append(row)
  except Exception as exc:client.errors.append({'source':source_name,'url':url,'error':str(exc)[:180]})
 client.metrics.update(discovered=len(details),visited=min(limit,len(details)),limited=len(details)>=limit)
 return deduplicate(rows)

def erotikmaps(client,limit):
 return crawl_jsonld(client,'https://erotikmaps.com/swinger-club/germany',r'https://(?:www\.)?erotikmaps\.com/swinger-club/germany/[^/?#]+/[^/?#]+/?',r'https://(?:www\.)?erotikmaps\.com/swinger-club/germany/[^/?#]+/?','ErotikMaps','club',limit)

def sexspielzeug(client,limit):
 return crawl_jsonld(client,'https://www.sexspielzeug.net/sexverzeichnis/kt-sexkinos/',r'https://www\.sexspielzeug\.net/sexverzeichnis/dt-\d+/',None,'Sexspielzeug — Sexkinos','cinema',limit)

def gayde(client,limit):
 from backend.additional import parse_poppen,cache_safe_poppen
 base='https://www.gay.de/locations/public-sex';pending=[base];seen=set();rows=[]
 while pending and len(rows)<limit and len(seen)<12:
  url=pending.pop(0)
  if url in seen:continue
  seen.add(url)
  try:
   html=client.get(url);found,meta=parse_poppen(html,origin='https://www.gay.de',source_name='gay.de',category_aliases={'cruisingarea':'parkplatzsex','fkk-strand':'fkk-sex-outdoor'})
   if not meta:raise ValueError('Публичные данные мест отсутствуют')
   rows.extend(found)
   for link in links(html,url):
    if re.fullmatch(re.escape(base)+r'\?page=\d+',link) and link not in seen and link not in pending:pending.append(link)
   cache_safe_poppen(client,url,html)
  except Exception as exc:client.errors.append({'source':'gay.de','url':url,'error':str(exc)[:180]})
 client.metrics.update(pages=len(seen),limited=len(rows)>=limit)
 return deduplicate(rows[:limit])

ADAPTERS={'ErotikMaps':erotikmaps,'Sexspielzeug — Sexkinos':sexspielzeug,'gay.de':gayde}
