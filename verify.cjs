// Optional Node smoke checks. No editor or file mutation.
const fs=require('fs'), path=require('path'), assert=require('assert').strict;
const read=name=>fs.readFileSync(path.join(__dirname,'astraeda',name),'utf8');
const Body=Object.getPrototypeOf(async function(){}).constructor;
const refs=[...read('SKILL.md').matchAll(/\]\(([^)]+)\)/g)].map(m=>m[1]);
assert.equal(refs.filter(p=>/^references\/[0-9]/.test(p)).length,8);
for(const p of refs) for(const m of read(p).matchAll(/~~~js\r?\n([\s\S]*?)~~~/g)) new Body(m[1]);
const stages=Object.values(JSON.parse(read('state.json')).stages);
assert.equal(stages.length,8);
assert(stages.every(s=>s.status==='pending'));
new Body(read('scripts/probe.js'));
const check=new Body('eda','__CLI__','EDMT_EditorDocumentType',read('scripts/check.js'));
function run({kind='pcb',wrong,swap,drc=true,timeout,off,page={items:[],hasMore:false}}={}){
 let count=0;
 const native={check:async(strict,ui,detail)=>{
   assert(strict && !ui);
   return detail ? ['violation'] : drc;
 }};
 const eda={
  dmt_Project:{getCurrentProjectInfo:async()=>({uuid:'p'})},
  dmt_SelectControl:{getCurrentDocumentInfo:async()=>({
    parentProjectUuid:wrong?'other':'p',uuid:swap && ++count>1?'changed':'d',documentType:kind==='pcb'?3:1})},
  sch_Document:{waitForAllDocsConsistent:async()=>({ok:!timeout,timeout})},
  pcb_Document:{getCalculatingRatlineStatus:async()=>off?'inactive':'active',getRatlines:async()=>page},
  sch_Drc:native,pcb_Drc:native
 };
 return check(eda,{args:{kind,projectId:'p',docId:'d'}},{PCB:3,SCHEMATIC_PAGE:1});
}
(async()=>{
 for(const kind of ['sch','pcb']){
   assert.equal((await run({kind})).nativeClear,true);
   assert.equal((await run({kind,drc:false})).nativeClear,false);
 }
 assert.equal((await run({page:{items:[{}],hasMore:true}})).nativeClear,false);
 await assert.rejects(run({wrong:true}),/Target changed/);
 await assert.rejects(run({swap:true}),/Target changed/);
 await assert.rejects(run({off:true}),/disabled/);
 await assert.rejects(run({kind:'sch',timeout:true}),/not ready/);
 await assert.rejects(run({page:{items:[],hasMore:false,total:1}}),/Incomplete/);
 await assert.rejects(run({drc:'true'}),/Missing/);
 console.log('Links, template, JS syntax and 11 simulated editor outcomes passed.');
})().catch(e=>{console.error(e);process.exitCode=1});
