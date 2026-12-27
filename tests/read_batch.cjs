// Simulated editor only. Run with node tests/read_batch.cjs.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const Body = Object.getPrototypeOf(async function(){}).constructor;
const read = new Body("eda", "__CLI__", "EDMT_EditorDocumentType",
    fs.readFileSync(path.join(__dirname, "../astraeda/scripts/read_batch.js"), "utf8"));

async function run(options={}) {
    let reads = 0, pages = 0;
    const blank = {getAll:async()=>[]};
    const eda = {
        dmt_Project:{getCurrentProjectInfo:async()=>({uuid:"p"})},
        dmt_SelectControl:{getCurrentDocumentInfo:async()=>({
            parentProjectUuid:"p", documentType:3, uuid:++reads === options.swap ? "x" : "d"
        })},
        pcb_Document:{
            getAutoJobStatus:async()=>options.status,
            getCalculatingRatlineStatus:async()=>options.off ? "disabled" : "active",
            getRatlines:async()=>({items:[{net:"clk"}], nextCursor:"c",
                total:options.total ?? 2, hasMore:++pages < 2 || options.repeat === true})
        },
        pcb_Drc:{check:async()=>false, checkDetailed:async()=>({
            totalCount:0, failedItems:options.failed ?? 0, violations:[]})},
        pcb_Layer:{getStackup:async()=>({})}, pcb_PrimitiveLine:blank, pcb_PrimitiveVia:blank
    };
    return read(eda,{args:{projectId:"p",docId:"d",jobId:options.id}},{PCB:3});
}
(async()=>{
    assert.equal((await run()).air.length, 2);
    assert.equal((await run({id:"1",status:{jobId:"1",state:"running"}})).pending,true);
    await assert.rejects(run({id:"1"}), /Job missing/);
    await assert.rejects(run({id:"1",status:{jobId:"2"}}), /Job missing/);
    await assert.rejects(run({swap:4}), /Target changed/);
    await assert.rejects(run({repeat:true,total:3}), /Invalid cursor/);
    await assert.rejects(run({total:5}), /count mismatch/);
    await assert.rejects(run({failed:1}), /Incomplete checks/);
    await assert.rejects(run({off:true}), /Ratlines off/);
    console.log("Batch reader simulations passed");
})().catch(err=>{console.error(err);process.exitCode=1});
