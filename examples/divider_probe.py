"""Local-only CLI guide §8 probe. Creates a fresh EPRJ3. Never orders or uploads."""
import json
import time
import subprocess


def cli(*args):
    raw = subprocess.run(["lceda-pro", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=150)
    reply = json.loads(raw.stdout.decode("utf-8-sig"))
    if raw.returncode or not reply.get("ok"):
        raise RuntimeError(reply.get("error", {}).get("code", "CLI failed"))
    return reply["value"], reply.get("durationMs")


def probe(session):
    created = None

    def step(name, code):
        if created:
            expected = json.dumps(created["uuid"])
            code = ("if ((await eda.dmt_Project.getCurrentProjectInfo()).uuid !== "
                    + expected + ") throw Error('Project changed');\n" + code)
        value, ms = cli("invoke", "--session", session, "--code", code)
        print(name, ms, "ms", flush=True)
        return value

    created = step("create", """
const name = "astralab-"+Date.now();
const uuid=await eda.dmt_Project.createProject(name,name,undefined,undefined,"Local divider benchmark",undefined,EDMT_ProjectFileFormat.EPRJ3);
if(!uuid) throw Error("creation failed");
await eda.dmt_Project.openProject(uuid);
await eda.dmt_Project.waitForReady();
if((await eda.dmt_Project.getCurrentProjectInfo()).uuid!==uuid)throw Error("Project mismatch");
const s=await eda.dmt_Schematic.createSchematic();
const page=await eda.dmt_Schematic.createSchematicPage(s);
const pcb=await eda.dmt_Pcb.createPcb();
await eda.dmt_Board.createBoard(s,pcb);
await eda.dmt_Project.waitForReady();
if((await eda.dmt_Project.getCurrentProjectInfo()).uuid!==uuid)throw Error("Project mismatch");
return {name,page,pcb,uuid};
""")
    if not created.get("uuid") or not created.get("pcb"):
        raise RuntimeError("Missing project or PCB")
    pins = step("place", """
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx={projectId:p.uuid,schematicName:p.data[0].schematic.name,pageName:p.data[0].schematic.page[0].name};
const libraryUuid=await eda.lib_LibrariesList.getSystemLibraryUuid();
const refs=['R1','R2','C1','R3'], parts=['0603WAF1001T5E','0603WAF1002T5E','CC0603KRX7R9BB104','0603WAF1001T5E'];
const pins=[];
for(let i=0;i<4;i++){
 const r=await eda.sch_SourcePrimitiveComponent.add({...ctx,libraryUuid,name:parts[i],designator:refs[i],x:[400,400,650,150][i],y:[610,510,510,610][i],rotation:90,mirror:false});
 if(!r.ok) throw Error(JSON.stringify(r.error));
 const g=await eda.sch_SourcePin.getGeometry({...ctx,primitiveId:r.value.primitiveId});
 if(!g.ok)throw Error(JSON.stringify(g.error));
 pins.push(g.value);
}
return pins;
""")
    expected = [[(400,590),(400,630)], [(400,490),(400,530)],
                [(650,490),(650,530)], [(150,590),(150,630)]]
    if [sorted((p["x"],p["y"]) for p in row) for row in pins] != expected:
        raise RuntimeError("Guide fixture needs updated wire coordinates")
    print(step("wire", """
const p=await eda.dmt_Project.getCurrentProjectInfo();
const ctx={projectId:p.uuid,schematicName:p.data[0].schematic.name,pageName:p.data[0].schematic.page[0].name};
for(const [type,net,x,y] of [['Power','VCC',400,660],['Ground','GND',650,410]]){
 const r=await eda.sch_SourcePrimitiveComponent.addNetFlag({...ctx,type,net,x,y,rotation:0,mirror:false});
 if(!r.ok) throw Error(JSON.stringify(r.error));
}
for(const line of [[400,660,400,630],[400,590,400,530],[650,530,400,530],[650,490,650,410],[400,490,400,410],[400,410,650,410],[150,630,150,660,400,660],[150,590,150,410,400,410]]){
 const r=await eda.sch_SourcePrimitiveWire.add({...ctx,line});
 if(!r.ok) throw Error(JSON.stringify(r.error));
}
const persisted=await eda.sch_SourceDocument.waitForPersistReady({projectId:p.uuid,timeoutMs:60000});
if(!persisted.ok) throw Error("persist failed");
const tab=await eda.dmt_EditorControl.openDocument(p.data[0].schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.sch_Document.waitForAllDocsConsistent();
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
return {strict:await eda.sch_Drc.check(true,false,false),issues:(await eda.sch_Drc.check(true,false,true)).map(v=>v.rule)};
"""))
    print(step("recheck", """
await eda.sch_Document.waitForAllDocsConsistent();
return {strict:await eda.sch_Drc.check(true,false,false),
 issues:(await eda.sch_Drc.check(true,false,true)).map(v=>v.rule)};
"""))
    # Report the pairing discrepancy before following the schematic's board.
    print(step("pairing", """
const first=(await eda.dmt_Project.getCurrentProjectInfo()).data[0].pcb.uuid;
const requested=""" + json.dumps(created["pcb"]) + """;
if(first===requested)return {sameBoard:true};
const tab=await eda.dmt_EditorControl.openDocument(requested);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
const outline=eda.pcb_MathPolygon.createPolygon([40,-340,'L',400,-340,400,-120,40,-120,40,-340]);
await eda.pcb_PrimitivePolyline.create('',11,outline,10,false);
await eda.pcb_Document.importChanges(undefined,true);
return {sameBoard:false,count:(await eda.pcb_PrimitiveComponent.getAll()).length,
 strict:await eda.pcb_Drc.check(true,false,false)};
"""))
    print(step("route", """
const tab=await eda.dmt_EditorControl.openDocument((await eda.dmt_Project.getCurrentProjectInfo()).data[0].pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
const outline=eda.pcb_MathPolygon.createPolygon([40,-340,'L',400,-340,400,-120,40,-120,40,-340]);
await eda.pcb_PrimitivePolyline.create('',11,outline,10,false);
await eda.pcb_Document.importChanges(undefined,true);
const count=(await eda.pcb_PrimitiveComponent.getAll()).length;
if(count!==4)throw Error("Unexpected PCB count "+count);
const {jobId}=await eda.pcb_Document.startAutoRouting({optimization:2});
let status;
do{
 await new Promise((resolve,reject)=>{if(!eda.sys_Timer.setTimeoutTimer('poll-'+jobId,1000,resolve))reject(Error("poll failed"))});
 status=await eda.pcb_Document.getAutoJobStatus(jobId);
}while(['queued','running'].includes(status.state));
await eda.pcb_Document.save();
return {count,state:status.state,partial:status.partial,progress:status.progress,strict:await eda.pcb_Drc.check(true,false,false),lines:(await eda.pcb_PrimitiveLine.getAll()).length,vias:(await eda.pcb_PrimitiveVia.getAll()).length};
"""))
    print(step("verify", """
const data=await eda.pcb_Drc.checkDetailed();
return {count:(await eda.pcb_PrimitiveComponent.getAll()).length,strict:await eda.pcb_Drc.check(true,false,false),lines:(await eda.pcb_PrimitiveLine.getAll()).length,vias:(await eda.pcb_PrimitiveVia.getAll()).length,detail:data.violations.map(v=>v.errorType)};
"""))


    print(step("layout_and_reroute", """
async function run(handle){
 const {jobId}=await handle;
 let status;
 do{
 await new Promise((resolve,reject)=>{if(!eda.sys_Timer.setTimeoutTimer('poll-'+jobId,1000,resolve))reject(Error("poll failed"))});
 status=await eda.pcb_Document.getAutoJobStatus(jobId);
 }while(['queued','running'].includes(status.state));
 return {state:status.state,progress:status.progress,partial:status.partial};
}
const layout=await run(eda.pcb_Document.startAutoLayout());
if(layout.state!=='completed')return {layout};
const route=await run(eda.pcb_Document.startAutoRouting({optimization:2}));
await eda.pcb_Document.save();
const data=await eda.pcb_Drc.checkDetailed();
return {layout,route,strict:await eda.pcb_Drc.check(true,false,false),lines:(await eda.pcb_PrimitiveLine.getAll()).length,vias:(await eda.pcb_PrimitiveVia.getAll()).length,issues:data.violations.map(v=>v.errorType)};
"""))


def main():
    mode, _ = cli("mode", "query")
    if mode["mode"] not in ("HALF_OFFLINE", "OFFLINE"):
        raise RuntimeError("Use local project mode")
    handle, ms = cli("open", "--headless")
    if not handle["headless"] or handle.get("path"):
        raise RuntimeError("Expected a blank hidden editor")
    print("open", ms, "ms")
    try:
        time.sleep(5)  # Allow hidden editor startup on 4.1.128.
        probe(handle["sessionId"])
    finally:
        result, _ = cli("session", "close", "--session", handle["sessionId"], "--destroy")
        if result.get("status") != "closed":
            raise RuntimeError("Session remains open")


if __name__ == "__main__":
    main()
