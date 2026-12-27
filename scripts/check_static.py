"""Fail publication if the map stylesheet or a referenced local asset is missing."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse,unquote
root=Path(__file__).resolve().parents[1]/'dist'
class Assets(HTMLParser):
 def handle_starttag(self,tag,attrs):
  attrs=dict(attrs)
  value=attrs.get('src') if tag=='script' else attrs.get('href') if tag=='link' and attrs.get('rel')=='stylesheet' else None
  if not value:return
  url=urlparse(value)
  if url.scheme or url.netloc:return
  path=(root/unquote(url.path)).resolve()
  if root.resolve() not in path.parents or not path.is_file():raise SystemExit('Missing local asset: '+value)
html=(root/'index.html').read_text(encoding='utf-8');Assets().feed(html)
style=(root/'style.css').read_text(encoding='utf-8')
if len(style)<1000 or 'PLACEHOLDER' in style or '#map{' not in style:raise SystemExit('Map stylesheet is incomplete')
if 'quality.css' not in html:raise SystemExit('Quality filter stylesheet is not linked')
print('Static map assets OK')
