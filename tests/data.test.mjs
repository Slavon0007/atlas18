import test from 'node:test';
import assert from 'node:assert/strict';
import {readJson} from '../dist/data.js';
test('catalogue request returns parsed JSON with a no-store policy',async()=>{
 let options;const rows=[{id:'fkk-one'}];
 const value=await readJson('catalog.json',{fetcher:async(url,settings)=>{options=settings;return {ok:true,json:async()=>rows}}});
 assert.deepEqual(value,rows);assert.equal(options.cache,'no-store');assert.equal(options.signal.aborted,false);
});
test('stalled resource is aborted instead of waiting indefinitely',async()=>{
 const fetcher=(url,{signal})=>new Promise((resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('aborted')),{once:true}));
 await assert.rejects(readJson('optional.json',{fetcher,timeoutMs:5}),/aborted/);
});
test('HTTP and malformed JSON failures are reported',async()=>{
 await assert.rejects(readJson('source.json',{fetcher:async()=>({ok:false,status:404})}),/HTTP 404/);
 await assert.rejects(readJson('source.json',{fetcher:async()=>({ok:true,json:async()=>{throw new SyntaxError('invalid JSON')}})}),/invalid JSON/);
});
