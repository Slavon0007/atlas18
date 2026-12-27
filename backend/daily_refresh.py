"""Daily refresh of non-sexual recreation and community sources only."""
import argparse
import datetime as dt
import json
from pathlib import Path
from backend.audit import audit
from backend.descriptions import enrich
from backend.publish_catalog import merge_records, provenance

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {'BiBerlin — общественные встречи': 'community', 'BiNe': 'expanded',
           'FKK-Karte': 'expanded', 'Stadt München — FKK': 'community'}
FIELDS = {'id','name','kind','category','city','address','lat','lng','source_url','source_name',
          'description','tags','precision','verified','checked_at','start_date','end_date','time','region','postal_code'}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def safe_candidates(rows):
    result=[]
    for row in rows:
        name=row.get('source_name')
        expected='fkk' if name in ('FKK-Karte','Stadt München — FKK') else 'community'
        if name not in SOURCES or row.get('category') != expected:
            raise ValueError('Unexpected source/category in scheduled import')
        if row.get('kind') not in ('place','event'):
            raise ValueError('Unexpected record kind')
        result.append({k:v for k,v in row.items() if k in FIELDS})
    return enrich(result)


def run(root=ROOT, limit=60, runner=audit):
    dist=root/'dist'
    sources=json.loads((dist/'sources.json').read_text(encoding='utf-8'))
    selected=[s for s in sources if s['name'] in SOURCES and s.get('enabled')]
    if len(selected)!=len(SOURCES) or any(s.get('adapter')!=SOURCES[s['name']] for s in selected):
        raise ValueError('Scheduled source configuration changed; review required')
    reports,incoming=runner(selected,limit=limit,fresh=True)
    if {r['name'] for r in reports}!=set(SOURCES):
        raise ValueError('Incomplete source report')
    incoming=safe_candidates(incoming)
    current=json.loads((dist/'catalog.json').read_text(encoding='utf-8'))
    updated=merge_records(current,incoming)
    if len({p['id'] for p in updated})!=len(updated):
        raise ValueError('Duplicate IDs')
    # Failed or empty sources never delete existing places or events.
    checked=dt.datetime.now(dt.timezone.utc).isoformat()
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-audit'
    write_json(root/'data/review'/(stamp+'-report.json'),{'checked_at':checked,'fresh':True,'sources':reports,'sample_limit':limit})
    write_json(root/'data/review'/(stamp+'.json'),incoming)
    health_path=dist/'source-health.json'
    old_health=json.loads(health_path.read_text(encoding='utf-8')) if health_path.exists() else {}
    health={r['name']:r for r in old_health.get('sources',[])}
    health.update({r['name']:dict(r,fresh=True) for r in reports})
    write_json(health_path,{'checked_at':checked,'sources':list(health.values()),
                           'note':'Ежедневный ограниченный сбор четырёх источников отдыха и общественных встреч. Статусы остальных источников относятся к предыдущим проверкам.'})
    status_path=dist/'update-status.json'
    previous=json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {}
    successful=dict(previous.get('last_success_by_source',{}))
    for report in reports:
        if report['status'] in ('ok','partial') and report.get('records',0)>0:
            successful[report['name']]=report['checked_at']
    status={'schedule':'17 4 * * *','timezone':'UTC','sources':list(SOURCES),'limit_per_source':limit,
            'last_run_at':checked,'last_success_by_source':successful,
            'status':'ok' if all(r['status']=='ok' for r in reports) else 'partial',
            'received':len(incoming),'added':len(updated)-len(current)}
    write_json(status_path,status)
    write_json(dist/'catalog.json',updated)
    for source in sources:
        if source['name'] not in SOURCES: continue
        count=sum(any(p['name']==source['name'] for p in provenance(row)) for row in updated)
        source['status']='Импортировано: '+str(count)
        if source['name'] in successful: source['last_import']=successful[source['name']][:10]
    write_json(dist/'sources.json',sources)
    meta={'total':len(updated),'places':sum(p['kind']=='place' for p in updated),
          'events':sum(p['kind']=='event' for p in updated),'cities':len({p['city'] for p in updated}),
          'updated_at':checked,'added':len(updated)-len(current)}
    write_json(dist/'catalog-meta.json',meta)
    print(json.dumps(status,ensure_ascii=False))
    for report in reports:
        if report['status'] not in ('ok',):
            print('::warning::Scheduled source has incomplete data: '+report['name'])
    return status


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int,default=60)
    args=parser.parse_args()
    if not 1<=args.limit<=100: parser.error('limit must be between 1 and 100')
    run(limit=args.limit)

if __name__=='__main__': main()
