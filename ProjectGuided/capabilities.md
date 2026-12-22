# 嘉立创 EDA 专业版原生能力矩阵

2026-12-22，Windows，JLCEDA Pro 4.1.128.eafc08c8，Python 3.6.5 和 3.12.10。用 `py -3.12 tools/probe.py` 顺序查询 15 个类，预选 47 个方法均被本机帮助索引收录。该数字仅代表文档覆盖，未在此探测中启动编辑器、使用会话或执行工程操作。查询集聚焦主工作流，不是全部 API。

## 复核方法

在仓库根目录执行以下命令。探测程序仅依赖标准库，可用 `--cli` 指定可执行文件。标准输出记录版本、方法名、接口可见性及查询错误。全部目标命中时退出码为 0，缺项或查询失败时返回非零。升级后需复查签名、语义和实际结果，尤其是 beta 接口。帮助缺项只表示缺少元数据。

```powershell
py -3.12 tools/probe.py
lceda-pro doc api --class-name SCH_Document --method-name autoRouting
lceda-pro doc api --class-name PCB_Drc --method-name checkDetailed
```

用表中的类名和方法名替换最后两条命令的参数即可复查说明。下表把本机帮助中的约束与建议的工程验收分开。上游流程见 [CLI for AI](https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md)。

| 环节 | 本机方法与文档约束 | 建议的工程验证 |
|---|---|---|
| 工程与窗口 | `DMT_Project.createProject / waitForReady`、`DMT_Board.createBoard`、`DMT_EditorControl.waitForDocumentReady` | 绑定工程、板、图页和会话，读回目标标识，避免编辑错误窗口 |
| 选型 | `LIB_Device.search / searchByProperties / getByLcscIds`。后者默认每库只取首个同编号匹配，可启用 allowMultiMatch。全离线须指定 libraryUuid，私有化部署暂不支持该方法 | 复核料号、封装、引脚、供货时间点与电气参数，记录歧义 |
| 原理图生成 | `SCH_SourcePin.getGeometry`、`SCH_SourceDocument.waitForPersistReady`、`SCH_Document.waitForAllDocsConsistent` | 引脚位置从编辑器读取，分别等待落盘和画布重建，再比对网表 |
| 原理图布局连接 | `SCH_Document.autoLayout` 默认处理全部器件，`autoRouting` 默认处理未布线网络。新器件在 save 前唯一标识可能为空。netflag、netport 需要零长度锚点线 | 检查标识稳定性和逐脚连接。改版先限制影响范围，再检查锁定对象差异 |
| 原理图可读性 | `SCH_Document.checkComponentOverlaps` 只查激活图页普通器件的轴对齐包围盒，遗漏项列入 uncheckedComponents | 遍历图页并报告未查对象，另查导线、标识及文字遮挡 |
| 电气检查 | `SCH_Drc.check` 依赖画布。严格布尔模式下警告也会导致失败。 `SCH_ManufactureData.getSimulationNetlistFile` 可导出仿真网表 | 保留详细条目，补查电源域、驱动冲突和功能要求。导出网表不证明已执行仿真 |
| PCB 变更 | `PCB_Document.importChanges` 默认可能只发起确认。无头模式 force=true 等待导入结束，严重错误仍可阻断 | 核验同一 Board 下的关联，读回 `PCB_PrimitiveComponent.getAll` 和 `PCB_Net.getNetlist`，刷新延迟先重查，避免重复导入 |
| 布局布线 | `PCB_Document.startAutoLayout / startAutoRouting` 均为 beta 异步任务。可查 getAutoJobStatus、getAutoJobLog 或 cancelAutoJob | 保留参数、终态及 partial 标志，设置超时。用 getRatlines、`PCB_Net.getNetLength` 和规则检查复核实际结果 |
| 网络规则 | `PCB_Drc.getCurrentRuleConfiguration / getAllNetClasses / getAllDifferentialPairs / getAllEqualLengthNetGroups` | 布线前后核对差分、等长组与规则，另算约束偏差，不能只查组是否存在 |
| 局部回退 | `PCB_Document.beginCommandGroup / commitCommandGroup / rollbackCommandGroup` 同时只能打开一组，回退逆序撤销组内写入 | 单独验证异步操作和跨文档修改的恢复范围，另存工程检查点 |
| PCB 检查 | `PCB_Drc.checkDetailed` 遇规则运行失败可抛 INCOMPLETE_RESULT。 `PCB_Dfm.checkDfm` 仅私有化构建可用，缺少规则也可导致不完整 | 先查 getDfmAvailability。未执行、结果不完整和违规分别报告，均不得标为通过 |
| 制造与模型 | `PCB_ManufactureData.getGerberFile / getBomFile / getPickAndPlaceFile / get3DFile / getNetlistFile`。STEP 导出只体现 STEP 格式导入的器件模型 | 校验文件内容、层数、位号、坐标及模型覆盖率，解释 PCB 专属器件差异 |

## 下一轮优先测量

1. 固定软件版本、模型、器件、网络、板框和规则，独立记录首轮与重试的耗时及失败原因。
2. 用缺失锚点、锁定器件和断开网络三个变体验证检查器是否真正发现问题。
3. 在同一输入上对照原生布局布线与新增策略，记录未连网络、违规详情、过孔数、线长、锁定对象偏移及未检查项。原生功能可用且达标时优先保留。
