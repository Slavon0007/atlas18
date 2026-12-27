import test from 'node:test';
import assert from 'node:assert/strict';
import {visibleRecords} from '../dist/geo.js';
const rows=[
 {id:'fkk',kind:'place',category:'fkk',name:'FKK lake',city:'München',lat:48.2,lng:11.5,verified:true,precision:'approximate'},
 {id:'social',kind:'place',category:'community',name:'Bi+ social group',city:'Berlin',lat:52.5,lng:13.4,verified:false,precision:'exact'},
 {id:'local',kind:'place',category:'community',name:'My unverified group',city:'Berlin',lat:52.5,lng:13.4,local:true,precision:'approximate'}
];
test('quality filters distinguish verified names from coordinate precision',()=>{
 assert.deepEqual(visibleRecords(rows,{category:'fkk',verifiedOnly:true}).map(r=>r.id),['fkk']);
 assert.deepEqual(visibleRecords(rows,{category:'fkk',exactOnly:true}),[]);
 assert.deepEqual(visibleRecords(rows,{category:'community',exactOnly:true}).map(r=>r.id),['social']);
 assert.deepEqual(visibleRecords(rows,{category:'community',verifiedOnly:true}),[]);
});
