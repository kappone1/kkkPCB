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
function run({kind='pcb',wrong,swap,drc=true,timeout,off,readPage,page={items:[],hasMore:false}}={}){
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
  pcb_Document:{getCalculatingRatlineStatus:async()=>off?'inactive':'active',getRatlines:readPage|| (async()=>page)},
  sch_Drc:native,pcb_Drc:native
 };
 return check(eda,{args:{kind,projectId:'p',docId:'d'}},{PCB:3,SCHEMATIC_PAGE:1});
}
(async()=>{
 for(const kind of ['sch','pcb']){
   assert.equal((await run({kind})).nativeClear,true);
   assert.equal((await run({kind,drc:false})).nativeClear,false);
 }
 assert.equal((await run({page:{items:[{}],hasMore:false}})).nativeClear,false);
 await assert.rejects(run({wrong:true}),/Target changed/);
 await assert.rejects(run({swap:true}),/Target changed/);
 await assert.rejects(run({off:true}),/disabled/);
 await assert.rejects(run({kind:'sch',timeout:true}),/not ready/);
 await assert.rejects(run({page:{items:[],hasMore:false,total:1}}),/Incomplete/);
 await assert.rejects(run({drc:'true'}),/Missing/);
 console.log('Links, template, JS syntax and 11 simulated editor outcomes passed.');
})().catch(e=>{console.error(e);process.exitCode=1});
const fabBody = read('references/08-fab.md').match(/~~~js\r?\n([\s\S]*?)~~~/)[1];
const fab = new Body('eda', '__CLI__', fabBody);
async function testExport() {
 const outputs = [];
 const file = name => ({name, size: 12});
 const eda = {
  pcb_ManufactureData: {
   getGerberFile: ()=>file('fab.zip'), getBomFile: ()=>file('bom.csv'),
   getPickAndPlaceFile: ()=>file('positions.csv')
  },
  sys_FileSystem: {saveFileToFileSystem: (dir, f, name)=>{
   if (!dir.endsWith('/') || name !== f.name) return false;
   outputs.push(name);
   return true;
  }}
 };
 const ctx = {args:{dir:'output/'}};
 await fab(eda, ctx);
 assert.deepEqual(outputs, ['fab.zip','bom.csv','positions.csv']);
 eda.pcb_ManufactureData.getBomFile = ()=>file('../escape.csv');
 await assert.rejects(fab(eda, ctx), /Unsafe/);
 eda.pcb_ManufactureData.getBomFile = ()=>file('fab.zip');
 await assert.rejects(fab(eda, ctx), /Duplicate/);
 console.log('Directory exports, path and duplicate checks passed.');
}
testExport().catch(e=>{console.error(e);process.exitCode=1});


// Multi-page checks must not silently accept incomplete counts or repeated cursors.
async function pagination() {
  let reads=0;
  const pages = [{items:[{id:1}],hasMore:true,nextCursor:'p',total:2},
                 {items:[{id:2}],hasMore:false,total:2}];
  const all=await run({readPage:async opts=>{
      assert.equal(opts.cursor,reads===0?undefined:'p');
      return pages[reads++];
  }});
  assert.equal(all.airwires.total,2);
  assert.equal(all.nativeClear,false);
  await assert.rejects(run({readPage:async()=>({items:[1],hasMore:true,nextCursor:'p'})}),/Incomplete/);
  await assert.rejects(run({readPage:async()=>({items:[],hasMore:false,total:1})}),/Incomplete/);
  console.log('Ratline pagination and cursor consistency passed.');
}
pagination().catch(e=>{console.error(e);process.exitCode=1});
