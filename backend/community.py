"""Public social community events and official naturist recreation areas."""
import datetime as dt
import json
import os
import re
import shutil
import ssl
import subprocess
import time
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from backend.collector import Page, walk, deduplicate
from backend.expand import ROOT, UA, clean, links, record

MUNICIPAL = 'https://stadt.muenchen.de'


def windows_municipal_get(url):
    """Use Windows' validating TLS stack for this official host only."""
    if os.name != 'nt' or url not in (MUNICIPAL+'/robots.txt', MUNICIPAL+'/infos/fkk.html'):
        raise ValueError('Windows transport is restricted to the municipal source')
    shell = shutil.which('pwsh') or shutil.which('powershell.exe')
    if not shell:
        raise RuntimeError('Windows HTTPS client unavailable')
    script = """$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.UTF8Encoding]::new();$u=[Console]::In.ReadToEnd();try {$r=Invoke-WebRequest -Uri $u -MaximumRedirection 0 -TimeoutSec 25 -UserAgent 'Atlas18Catalog/1.1';[Console]::Write($r.Content)} catch {if ($u.EndsWith('/robots.txt') -and [int]$_.Exception.Response.StatusCode -in 404,410) {[Console]::Write('User-agent: *'+[Environment]::NewLine+'Allow: /')} else {throw}}"""
    result = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', script],
                            input=url, capture_output=True, text=True, encoding='utf-8', timeout=35)
    if result.returncode:
        raise RuntimeError('Windows HTTPS validation/request failed: '+result.stderr[-240:])
    if len(result.stdout.encode('utf-8')) > 5_000_000:
        raise RuntimeError('Response exceeds 5 MB')
    return result.stdout


def municipal_html(client):
    url = MUNICIPAL+'/infos/fkk.html'
    try:
        return client.get(url)
    except URLError as error:
        if os.name != 'nt' or not isinstance(error.reason, ssl.SSLCertVerificationError):
            raise
    # No disabled certificate checks: Windows verifies the chain, including intermediates.
    robots = RobotFileParser()
    robots.parse(windows_municipal_get(MUNICIPAL+'/robots.txt').splitlines())
    if not robots.can_fetch(UA, url):
        raise RuntimeError('robots.txt запрещает сбор')
    time.sleep(max(1.1, robots.crawl_delay(UA) or 0))
    html = windows_municipal_get(url)
    client.requests += 2
    client.metrics['transport'] = 'Windows HTTPS; certificate validation enabled'
    return html


def parse_municipal(html, seeds):
    page = Page(); page.feed(html)
    text = clean(' '.join(page.lines)).casefold()
    rows = []
    for seed in seeds:
        label = seed['name'].split(' — ')[0]
        if label.casefold() not in text:
            continue
        row = dict(seed)
        row.update(source_name='Stadt München — FKK', source_url=MUNICIPAL+'/infos/fkk.html',
                   checked_at=dt.date.today().isoformat(), verified=False,
                   description='Название зоны сверено с официальным перечнем города Мюнхена. Существующая метка приблизительная и не задаёт границы зоны: используйте муниципальную карту и указатели. FKK — отдых без одежды.')
        row.pop('sources', None)
        rows.append(row)
    return rows


def municipal(client, source, limit):
    rows = parse_municipal(municipal_html(client), source['zone_seeds'])
    client.metrics.update(limited=len(rows)>limit, skipped=len(source['zone_seeds'])-len(rows))
    return rows[:limit]


def parse_biberlin(html, url, client):
    page = Page(); page.feed(html); rows = []
    for block in page.blocks:
        for item in walk(block):
            kinds = item.get('@type', [])
            if 'Event' not in ([kinds] if isinstance(kinds,str) else kinds or []):
                continue
            name = clean(item.get('name', ''))
            if not re.search(r'meet.?up|kaffeeklatsch|sprachtreffen|moderiertes treffen|offenes.*treffen|stammtisch|lesung|workshop', name, re.I):
                continue
            if re.search(r'sexparty|cruising|swinger|playparty|jugend|youth|telefon|online', name, re.I):
                continue
            if str(item.get('eventStatus','')).endswith(('EventCancelled','EventPostponed')):
                continue
            if str(item.get('eventAttendanceMode','')).endswith('OnlineEventAttendanceMode'):
                continue
            try:
                start = dt.date.fromisoformat(str(item['startDate'])[:10])
                end = dt.date.fromisoformat(str(item.get('endDate') or item['startDate'])[:10])
            except (KeyError, ValueError, TypeError):
                continue
            if end < start or end < dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).date():
                continue
            location = item.get('location') or {}
            address = location.get('address') or {} if isinstance(location,dict) else {}
            if not isinstance(address,dict):
                continue
            city = address.get('addressLocality',''); street = address.get('streetAddress',''); zipcode = str(address.get('postalCode',''))
            country = address.get('addressCountry','')
            if isinstance(country,dict): country=country.get('name','')
            if city.casefold() != 'berlin' or str(country).casefold() not in ('de','germany','deutschland') or not street or not re.fullmatch(r'\d{5}',zipcode):
                continue
            point = client.geocode(street+', '+zipcode+' Berlin, Deutschland')
            if not point or (point.get('city') or '').casefold() != 'berlin':
                continue
            row = record(name, city, street+', '+zipcode, point['lat'], point['lng'], 'community', url,
                         'BiBerlin — общественные встречи', 'Общественная встреча BiBerlin: общение и обмен опытом в би+ сообществе. Дата и публичный адрес взяты из официального календаря; регистрация и условия — у организатора.')
            if row:
                row.update(kind='event', start_date=start.isoformat(), end_date=end.isoformat(),
                           time=str(item['startDate'])[11:16], tags=['Би+', 'Социальные встречи'])
                rows.append(row)
    return deduplicate(rows)


def biberlin(client, source, limit):
    home = source['url']; queue = [home]; seen = set(); rows = []; skipped = 0
    while queue and len(seen) < limit+1:
        url = queue.pop(0)
        if url in seen: continue
        seen.add(url)
        try:
            html = client.get(url)
            if '/event/' in url:
                parsed = parse_biberlin(html,url,client)
                rows.extend(parsed)
                if not parsed: skipped += 1
            for link in links(html,url):
                if re.fullmatch(r'https://(?:www\.)?biberlin\.de/event/[^/?#]+/',link) and link not in seen and link not in queue:
                    queue.append(link)
        except Exception as error:
            client.errors.append({'source':source['name'],'url':url,'error':str(error)[:160]})
    client.metrics.update(limited=bool(queue), visited=max(0,len(seen)-1), excluded=skipped)
    return deduplicate(rows)


def collect(client, source, limit):
    if source['name'] == 'Stadt München — FKK': return municipal(client,source,limit)
    if source['name'] == 'BiBerlin — общественные встречи': return biberlin(client,source,limit)
    raise ValueError('Unknown community source')
