"""Short factual summaries based on each record's category and existing metadata."""
import re

def short_description(place):
 name=place.get('name','');city=place.get('city','');category=place.get('category','');tags=' '.join(place.get('tags') or [])
 text=(name+' '+tags).casefold()
 location=' · '+city if city else ''
 if place.get('kind')=='event':
  date=place.get('start_date','');parts=date.split('-');date='.'.join(reversed(parts)) if len(parts)==3 else date
  if category=='community':return ('Общественная би+ встреча'+location+('. '+date if date else '')+'. Общение и обмен опытом; условия участия — у организатора.')[:220]
  return ('Тематическое мероприятие'+location+('. '+date if date else '')+'. Программа и правила входа — у организатора.')[:220]
 if category=='fkk':
  if re.search(r'bad|бассейн',name,re.I):return 'Место FKK-отдыха'+location+'. Сезон работы и границы зоны без одежды уточняйте перед посещением.'
  return 'Место отдыха без одежды'+location+'. Границы FKK-зоны и доступ проверяйте по указателям; метка не обозначает место сексуальных встреч.'
 if category=='outdoor':
  if re.search(r'parkplatz|parking|rastplatz|raststätte|парков',name,re.I):kind='Парковка / придорожная точка из публичного outdoor-справочника'
  elif re.search(r'see\b|weiher|strand|ufer|lake|озер|пляж',name,re.I):kind='Метка outdoor у водоёма или берега из публичного справочника'
  elif re.search(r'park\b|wald|wäld|garten|лес|парк',name,re.I):kind='Метка outdoor в парковой или природной зоне из публичного справочника'
  else:kind='Точка из публичного outdoor / cruising-справочника'
  return kind+location+'. Актуальность и доступ требуют проверки.'
 if category=='community':
  if re.search(r'би\+|\bbi\+|bisex|бисексу',text,re.I) or place.get('source_name')=='BiNe':return 'Би+ группа или место социальных встреч'+location+'. Даты и место встречи уточняйте у сообщества.'
  return 'Встречи взрослого сообщества / Stammtisch'+location+'. Формат, расписание и участие уточняйте у организатора.'
 if category=='cinema':
  if re.search(r'kino|cinema|кин',text,re.I):return 'Кинотеатр или кинозона 18+'+location+'. Часы работы, стоимость и тематические дни — на сайте заведения.'
  return 'Заведение из каталога кино и эротик-магазинов'+location+'. Наличие кинозоны и условия посещения уточняйте у источника.'
 if category=='club':
  if re.search(r'bdsm|fetisch|fetish|бдсм',text,re.I):kind='BDSM / фетиш-клуб или тематическая площадка'
  elif re.search(r'private.playroom|apartment.rental',text,re.I):kind='Приватная площадка из каталога 18+'
  elif re.search(r'sauna|wellness|spa\b',text,re.I):kind='Сауна / wellness-площадка из каталога 18+'
  elif re.search(r'swing|pärchen|paerchen|couples|свинг',text,re.I):kind='Свингер- или парный клуб'
  elif re.search(r'gay|men.only|cruising|darkroom',text,re.I):kind='Клуб / cruising-площадка из справочника 18+'
  else:kind='Клуб или площадка 18+'
  return kind+location+'. Формат вечера, дресс-код и правила входа — у организатора.'
 return 'Место'+location+'. Подробности и условия посещения — у первоисточника.'

def enrich(rows):
 return [dict(p,short_description=short_description(p)) for p in rows]

if __name__=='__main__':
 import json
 from pathlib import Path
 path=Path(__file__).resolve().parents[1]/'dist/catalog.json'
 rows=enrich(json.loads(path.read_text(encoding='utf-8')))
 assert all(20<=len(p['short_description'])<=260 for p in rows)
 path.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 print('Short descriptions added:',len(rows))
