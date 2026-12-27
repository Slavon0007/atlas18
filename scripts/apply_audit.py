"""Publish the latest per-source audit results without claiming a complete crawl."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
health_file=ROOT/"dist/source-health.json"
latest={item["name"]:item for item in (json.loads(health_file.read_text(encoding="utf-8")).get("sources",[]) if health_file.exists() else [])}
for path in sorted((ROOT/'data/review').glob('*-audit-report.json')):
 report=json.loads(path.read_text(encoding='utf-8'))
 for item in report.get('sources',[]):
  old=latest.get(item['name'])
  if old is None or item.get('checked_at','')>old.get('checked_at',''):latest[item['name']]=dict(item,fresh=report.get('fresh',False))
sources=json.loads((ROOT/'dist/sources.json').read_text(encoding='utf-8'))
rows=[]
for source in sources:
 item=latest.get(source['name'])
 if item:rows.append(item)
health={'checked_at':max((r.get('checked_at','') for r in rows),default=''),'sources':rows,'note':'Проверка доступности всех источников и ограниченный живой прогон парсеров; это не полный обход всех записей каждого сайта.'}
(ROOT/'dist/source-health.json').write_text(json.dumps(health,ensure_ascii=False,indent=2),encoding='utf-8')
counts={}
for row in rows:counts[row['status']]=counts.get(row['status'],0)+1
print(json.dumps({'sources':len(rows),'statuses':counts},ensure_ascii=False))

from html import escape
catalog=json.loads((ROOT/'dist/catalog.json').read_text(encoding='utf-8'))
labels={'ok':'Работает','partial':'Частичный сбор','not_connected':'Парсер не подключён','blocked':'Сбор ограничен сайтом','error':'Ошибка доступа','empty':'Записи не найдены'}
body=[]
for item in rows:
 inventory=sum(p.get('source_name')==item['name'] or any(s.get('name')==item['name'] for s in p.get('sources',[])) for p in catalog)
 details=item.get('message','')
 if item.get('metrics',{}).get('skipped'):details='Карточек без пригодных данных: '+str(item['metrics']['skipped'])
 if item.get('limited'):details=('Контрольный прогон с лимитом '+str(item.get('limit',''))+'. '+details).strip()
 body.append('<tr><td><a href="'+escape(item['url'],quote=True)+'" target="_blank" rel="noopener noreferrer">'+escape(item['name'])+'</a></td><td>'+escape(labels.get(item['status'],item['status']))+'</td><td>'+str(item.get('records',0))+'</td><td>'+str(inventory)+'</td><td>'+escape(details)+'</td></tr>')
page="""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Проверка источников — Atlas 18</title><link rel="stylesheet" href="style.css"><style>.audit-page{display:block;height:auto;max-width:1180px;margin:0 auto;padding:36px 22px}.audit-page h1{font-size:32px}.audit-table{overflow:auto;background:white;border:1px solid #dfe6d7;border-radius:12px;margin:24px 0}.audit-table table{border-collapse:collapse;min-width:800px;width:100%;font-size:14px}.audit-table th,.audit-table td{padding:14px;text-align:left;border-bottom:1px solid #e0e6dc;vertical-align:top}.audit-table th{background:#edf3e6}.audit-table td:last-child{max-width:360px;overflow-wrap:anywhere}.back{display:inline-block;margin-bottom:16px;font-weight:600}.audit-page p{max-width:850px}</style></head><body><main class="audit-page"><a class="back" href="./">Вернуться к карте</a><h1>Проверка источников Atlas 18</h1><p>Проверена доступность всех источников и выполнены ограниченные живые прогоны подключённых парсеров. Это не полный обход всех записей каждого сайта. Колонка «Получено» относится к контрольному прогону; «В каталоге» включает записи прошлых импортов и совпадения между источниками.</p><p>В каталоге: TOTAL записей. Источники с данными: WORKING; без адаптера: MISSING; с ошибкой или ограничением доступа: FAILED. Подробные результаты есть и в разделе «Источники» на карте.</p><div class="audit-table"><table><thead><tr><th>Источник</th><th>Результат</th><th>Получено</th><th>В каталоге</th><th>Примечание</th></tr></thead><tbody>ROWS</tbody></table></div><p>Последняя проверка: CHECKED. Данные не обновляются автоматически по расписанию.</p></main></body></html>"""
schedule_file=ROOT/'dist/update-status.json'
if schedule_file.exists():
 schedule=json.loads(schedule_file.read_text(encoding='utf-8'))
 note='Ежедневное обновление BiBerlin, BiNe, FKK-Karte и Stadt München — FKK: около 04:17 UTC. Последний запуск: '+schedule.get('last_run_at','ещё не выполнен')+'. Результат: '+schedule.get('status','ожидается')+'. Статусы остальных источников относятся к предыдущим проверкам.'
 page=page.replace('Данные не обновляются автоматически по расписанию.',escape(note))
page=page.replace('TOTAL',str(len(catalog))).replace('WORKING',str(counts.get('ok',0)+counts.get('partial',0))).replace('MISSING',str(counts.get('not_connected',0))).replace('FAILED',str(counts.get('error',0)+counts.get('blocked',0))).replace('ROWS',''.join(body)).replace('CHECKED',escape(health['checked_at']))
(ROOT/'dist/audit.html').write_text(page,encoding='utf-8')
