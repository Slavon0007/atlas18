"use strict";
// A slow optional resource must not leave the map waiting indefinitely.
export async function readJson(url,{timeoutMs=12000,fetcher=globalThis.fetch}={}){
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),timeoutMs);
 try{
  const response=await fetcher(url,{cache:'no-store',signal:controller.signal});
  if(!response.ok)throw new Error('HTTP '+response.status+': '+url);
  return await response.json();
 }finally{clearTimeout(timer);}
}
