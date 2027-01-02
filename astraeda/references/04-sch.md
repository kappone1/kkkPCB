# 04 建立工程与生成原理图

**输入** 经核实的器件库身份、引脚分配、预期网络、NC 表、分区和目标工程授权。

**执行**

1. 新项目仅在授权的本地位置操作。用 doc api 核实 DMT_Project.createProject，确认目标路径、名称和团队范围。使用 EDMT_ProjectFileFormat.EPRJ3，记录返回 UUID。调用 openProject(uuid)，检查布尔值。每次变更工程树后用 waitForReady(uuid, 60000) 等待并读回。已有工程跳过创建。
2. 缺原理图时用 DMT_Schematic.createSchematic，再用 getSchematicInfo 看是否自带图页，仅在缺页时 createSchematicPage。需要 PCB 时检查已有板的关联，确实缺失再用 DMT_Pcb.createPcb 和 DMT_Board.createBoard 关联原理图和 PCB。不可重复建板。每次调用前检查当前工程，记录每个返回 ID 和实际所属关系。
3. 激活目标图页。Source 操作显式传 projectId、schematicName、pageName，均从已匹配的工程树提取。按功能分区，主信号流向一致，电源与回流成对。为多单元符号逐单元排布，共享电源脚要有归属，BOM 按物理位号去重。若接口不能指定所需单元，停止该器件写入。
4. 宿主按已核签名生成小批 JS。下面示例仅用于尚未放置的单个普通器件，调用前已验证工程、页和位号唯一性。ctx 是上述三字段，part 为已核实库身份和姿态。返回 ID 立即存入检查点。器件添加成功后即使引脚读取失败也不得直接重放。

~~~js
const {ctx, part} = __CLI__.args;
const {libraryUuid, name, designator, x, y, rotation, mirror} = part;
const placed = await eda.sch_SourcePrimitiveComponent.add({
    ...ctx, libraryUuid, name, designator, x, y, rotation, mirror
});
if (!placed?.ok || !placed.value?.primitiveId) throw new Error("Placement not confirmed");
const primitiveId = placed.value.primitiveId;
const pins = await eda.sch_SourcePin.getGeometry({...ctx, primitiveId});
return {primitiveId, pins};
~~~

5. 校验 pins.ok 和逐脚实际锚点，再通过 SCH_SourcePrimitiveWire.add 传入上下文、折线 line（连续 x,y 数对）和目标 net。核对每次返回。分支按真实交点接入，避免无意义的交叉、重复主干和伪结点。冲突时仅在同一已连通分支重选标签锚点，禁止隐藏文字或挪到别网。独立验证 NC、极性、总线位序和跨页网名。
6. 对本地 Source 写入用 eda.sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:60000}) 核实落盘。PERSIST_TIMEOUT 仅可重试等待，PERSIST_FAILED 停止。读画布前用 eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000})，要求 ok 且未超时。执行 eda.sch_Document.save() 检查 true，再复核两道屏障。按 CLI 约定运行 check.js。
7. 用 SCH_ManufactureData 的 getNetlistFile、getBomFile、getPngFile 取回并按 08 方法保存。将网表规范成每网位号与引脚号集合，逐网比较预期，单列重复焊盘、隐式电源和 NC。通过图像核对标签、引脚名、位号、交点及裁切。逻辑错误退 02 或 03，绘图问题在本阶段修复。

**输出** 工程及页身份、对象 ID 表、原生网表、BOM、图像和检查记录。

**验收** 同版可重读，严格原理图 DRC 通过，端点无增删和错接，BOM 与预期一致，无未处理的可读性或电气问题。原生检查不能证明电路功能。

4.1.128 实测注意事项：waitForReady 成功后工程树仍可能短暂为空。先有界重读，禁止据此立即重复建板。Source 移动器件后若报缺失器件或封装，保留诊断，核实落盘后在独立会话重开复验。若 T 形交点看似接通却报悬空，核对实际网表中是否分裂成自动命名网络。可在快照保护下将分支接到真实引脚端点，再核对全部脚号与原定网络，不能仅补同名标签。

### 以重开回读为准

在本地独立副本重开工程，复核板与页身份，导出 JLCEDA_PRO 网表和 BOM。逐个比较位号、脚号、网络及重复次数。engineering.netlist 接受原生文本与独立预期，未导出的 NC 另查图元。报告第一个缺失、多出或错接的脚，禁止根据导出结果回填预期。

## 交接核查

沿定向主链布置，支链和专属器件靠近所属端口，反馈在区内优先短直连。先测符号、引脚、参数和引线所需空间，再预留标题、图框和走线带。单区可不用框，多区用原生标题与有留白的轻边界，最后画框。跨区标签核对作用域和真实端点，分离的返回域须清晰区分。禁止在预览上补画。

重开后分两路验收。电气一路按多重集比对端点、NC、物料。图形一路核对标题、边界、成员包络和实际导出字形，放大复核箭头、脚号、参数、NC、连线及标题栏。派生功能组不能充当稳定 ID，移动前重读成员。先换合法锚点，再局部扩区或换页。没有可见分区、错放、遮挡或无法看清均不得放行。交出图元身份、实测包络、未决项和软关联。

分区编号须唯一且在交接中保持稳定。功能可按职责合并，禁止多个独立区域复用编号。
