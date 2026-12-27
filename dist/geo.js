// Geographic and catalogue filtering helpers used by the static map.
export function haversineKm(a,b,c,d){const r=Math.PI/180,h=Math.sin((c-a)*r/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin((d-b)*r/2)**2;return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(h)));}
export function normalizeText(v){return String(v??'').toLowerCase().replaceAll('ß','ss').normalize('NFD').replace(/[\u0300-\u036f]/g,'');}
export function safeUrl(s){try{const u=new URL(s);return ['https:','http:'].includes(u.protocol)?u.href:'';}catch{return '';}}
export function berlinDate(now=Date.now()){return new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Berlin',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(now));}
export function visibleRecords(rows,{query='',source='all',category='all',mode='all',favoriteIds=[],favoritesOnly=false,center=null,radius=100,from='',to='',verifiedOnly=false,exactOnly=false,now=Date.now()}={}){
 const q=normalizeText(query.trim()),today=berlinDate(now);
 return rows.filter(p=>{
  if(source!=='all'&&p.source_name!==source&&!(Array.isArray(p.sources)&&p.sources.some(s=>s&&s.name===source)))return false;
  if(category!=='all'&&p.category!==category)return false;
  if(mode!=='all'&&p.kind!==mode)return false;
  if(favoritesOnly&&!favoriteIds.includes(p.id))return false;
  if(verifiedOnly&&!p.verified&&!p.local)return false;
  if(exactOnly&&p.precision!=='exact')return false;
  if(q&&!normalizeText([p.name,p.city,p.address,...(p.tags||[])].join(' ')).includes(q))return false;
  if(center&&haversineKm(center[0],center[1],p.lat,p.lng)>radius)return false;
  if(p.kind==='event'){
   const start=(p.start_date||'').slice(0,10),end=(p.end_date||p.start_date||'').slice(0,10);
   if(!start||end<today)return false;
   if(from&&end<from)return false;
   if(to&&start>to)return false;
  }else if(from||to)return false;
  return true;
 });
}
