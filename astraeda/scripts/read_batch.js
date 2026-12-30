// Read-only lceda-pro invoke body. The caller owns the session and activates the PCB.
const {projectId, docId, jobId} = __CLI__.args || {};
const doc = eda.pcb_Document;
async function guard() {
    const p = await eda.dmt_Project.getCurrentProjectInfo();
    const d = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (!projectId || !docId || p?.uuid !== projectId || d?.parentProjectUuid !== projectId ||
        d.uuid !== docId || d.documentType !== EDMT_EditorDocumentType.PCB) {
        throw Error("Target changed");
    }
}
await guard();
const job = jobId ? await doc.getAutoJobStatus(jobId) : null;
if (jobId && (!job || job.jobId !== jobId)) throw Error("Job missing or changed");
if (job && ["running","queued"].includes(job.state)) {
    await guard();
    return {projectId, docId, job, pending:true};
}
const stack = await eda.pcb_Layer.getStackup();
const strict = await eda.pcb_Drc.check(true, false, false);
const detail = await eda.pcb_Drc.checkDetailed();
await guard();
if (typeof strict !== "boolean" || detail?.failedItems !== 0 ||
    !Array.isArray(detail.violations) || detail.totalCount !== detail.violations.length) {
    throw Error("Incomplete checks");
}
function fields(item, keys) {
    const result = {};
    for (const k of keys.split(" ")) {
        const v = item["getState_"+k]();
        if (v === undefined || v === null || (typeof v === "number" && !Number.isFinite(v))) {
            throw Error("Missing "+k);
        }
        result[k] = v;
    }
    return result;
}
const lines = (await eda.pcb_PrimitiveLine.getAll()).map(x =>
    fields(x, "PrimitiveId Net Layer StartX StartY EndX EndY LineWidth PrimitiveLock"));
const vias = (await eda.pcb_PrimitiveVia.getAll()).map(x =>
    fields(x, "PrimitiveId Net X Y Diameter HoleDiameter ViaType PrimitiveLock"));
const seen = new Set(), air = [];
let cursor, total;
do {
    await guard();
    if (await doc.getCalculatingRatlineStatus() !== "active") throw Error("Ratlines off");
    const page = await doc.getRatlines(cursor ? {cursor} : {});
    if (!Array.isArray(page?.items) || typeof page.hasMore !== "boolean" ||
        page.items.some(r => !r.net)) throw Error("Incomplete ratlines");
    if (page.total !== undefined) {
        if (!Number.isSafeInteger(page.total) || (total !== undefined && page.total !== total)) {
            throw Error("Unstable count");
        }
        total = page.total;
    }
    air.push(...page.items);
    if (!page.hasMore) break;
    cursor = page.nextCursor;
    if (!cursor || !page.items.length || seen.has(cursor) || (total !== undefined && air.length >= total)) {
        throw Error("Invalid cursor");
    }
    seen.add(cursor);
} while (true);
if (total !== undefined && total !== air.length) throw Error("Page count mismatch");
await guard();
return {projectId, docId, job, stack, clear:strict, detail, lines, vias, air};
