# 08 制造资料

**输入** 当前 PCB、同版网表与 BOM、装配版本、已验记录和用户指定输出范围。

**执行**
1. 汇总前序检查。只在授权的全新本地输出目录工作。存在阻断时不交付生产包，用户明确需要诊断时独立标记为不可投产。查 PCB_ManufactureData 和 SYS_FileSystem 对应方法。重核活动 PCB 身份和保存结果。
2. 在同一 JS 函数体内逐项取 File 并写盘。以下片段接在工程与文档身份守卫之后，dir 由宿主传入已核准的空目录绝对路径，使用正斜杠并以 / 结尾。每一项写前查重，失败保留部分目录，重新核实后另开新目录。

~~~js
const dir = __CLI__.args.dir;
const m = eda.pcb_ManufactureData;
const outputs = [];
for (const get of [() => m.getGerberFile("fabrication"),
                   () => m.getBomFile("assembly", "csv"),
                   () => m.getPickAndPlaceFile("placement", "csv", "mm")]) {
    const f = await get();
    if (!f || !f.name || !(f.size > 0)) throw new Error("Empty export");
    if (/[\\/:*?"<>|\x00-\x1f]|[. ]$/.test(f.name)) throw new Error("Unsafe filename");
    if (outputs.some(o => o.name.toLowerCase() === f.name.toLowerCase()))
        throw new Error("Duplicate filename");
    const ok = await eda.sys_FileSystem.saveFileToFileSystem(dir, f, f.name);
    if (ok !== true) throw new Error("Save failed");
    outputs.push({name:f.name, bytes:f.size});
}
return outputs;
~~~

3. 宿主独立核实磁盘路径、字节数和摘要。展开检查 Gerber 铜层数、板框、内槽、阻焊、丝印、钻孔与金属化分类，按工艺核对钢网。检查 BOM 数量、DNP、拼板口径，逐位号核对贴片坐标原点、单位、角度和底面。文件缺项或版本漂移即停止。
4. 写 manifest.json，列出工程与板 UUID、修订、板版本摘要、客户端版本、每个文件的相对路径和 SHA-256、检查结果和未验范围。重新打开最终包复核清单。只交本地文件，不触发订单或上传。

**输出与验收** 交付清单和实际文件逐项一致，所有适用门禁通过。工艺审核、信号完整性、安规、样板实测和量产授权分别列明。

4.1.128 实测传目录路径必须同时传第三个参数文件名。仅传目录和 File 会返回 false。File.name 可能没有后缀。核实文件签名与内容后在独立目录生成带后缀的副本，校验两者 SHA-256 相同。CSV 可能为 UTF-16 制表符分隔。禁止用扩展名推断内容。

### 阻止错版交付

导出前锁定当前 PCB 文件与物理叠层摘要，再次读取比较，绑定制造文件哈希和版本。检查实际 Gerber 外层、每张内铜、孔及板框。engineering.verify_bundle 可拒绝缺声明、错版或摘要变化。它不判断板厂可制造性。缺实物工艺确认时仅保留诊断产物，明确标注不可投产。

## 交接核查

复核本版必交文件集合及清单中每个条目的摘要，包含附属文件。出现差异先保留旧清单和原始证据，在独立副本判断是附件、版本还是铜变动，禁止重算基线消警。按交接表汇总图形、电气、回路、试布和装配证据，单列未测实物、热、固件与性能。任何未决项限制相应结论。
