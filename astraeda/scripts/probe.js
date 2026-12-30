// lceda-pro invoke function body. No project reads or writes.
const env = eda.sys_Environment;
const version = await env.getEditorCurrentVersion();
if (!version || (await env.isClient()) !== true) throw new Error("Desktop editor unavailable");
return { version, halfOffline: await env.isHalfOfflineMode(), probe: "astraeda-0.2.2-dev" };
