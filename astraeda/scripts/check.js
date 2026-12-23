// lceda-pro invoke body. Returns observations only. No design edits.
const a = __CLI__.args || {};
if (![a.projectId, a.docId].every(x => typeof x === "string" && x.trim()) ||
    !["sch", "pcb"].includes(a.kind)) throw new Error("Target required");
async function guard() {
    const p = await eda.dmt_Project.getCurrentProjectInfo();
    const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    const kind = a.kind === "pcb" ? EDMT_EditorDocumentType.PCB : EDMT_EditorDocumentType.SCHEMATIC_PAGE;
    if (!p || p.uuid !== a.projectId || !d || d.parentProjectUuid !== p.uuid ||
        d.uuid !== a.docId || d.documentType !== kind) throw new Error("Target changed");
}
await guard();
const pcb = a.kind === "pcb";
if (!pcb) {
    const sync = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 30000});
    if (!sync || sync.ok !== true || sync.timeout) throw new Error("Schematic not ready");
}
await guard();
const checker = pcb ? eda.pcb_Drc : eda.sch_Drc;
const drc = await checker.check(true, false, false);
if (typeof drc !== "boolean") throw new Error("Missing DRC result");
const detail = drc ? [] : await checker.check(true, false, true);
let airwires = null;
if (pcb) {
    await guard();
    const doc = eda.pcb_Document;
    if (await doc.getCalculatingRatlineStatus() !== "active") throw new Error("Ratlines disabled");
    const page = await doc.getRatlines();
    if (!page || !Array.isArray(page.items) || typeof page.hasMore !== "boolean" ||
        (page.hasMore && !page.items.length) ||
        (page.total !== undefined && (!Number.isInteger(page.total) ||
          (page.hasMore ? page.total <= page.items.length : page.total !== page.items.length)))) {
        throw new Error("Incomplete ratline result");
    }
    airwires = {firstPage: page.items.length, more: page.hasMore, total: page.total};
}
await guard();
return { projectId:a.projectId, docId:a.docId, kind:a.kind, drc,
    sample: Array.isArray(detail) ? detail.slice(0, 3) : null, airwires,
    nativeClear: drc && (!pcb || (airwires.firstPage === 0 && airwires.more === false)) };
