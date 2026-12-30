# 跨阶段交接核查

宿主负责提出预期、核实身份、调用本机 CLI、保存原始证据并解释取舍。工具只读本地数据，不能替宿主判断证据真实性。每次只取当前阶段需要的段落。

## 01–03 冻结预期

在运行目录生成 plan。字段如下，ID 用非空字符串，跨页网络含作用域。

- blocks 为按流程排序的职责列表，每项含 id、name、parts。parts 是绘制单元 ID 列表。可选 zones 按可见区列 id、name、functions（职责 ID 列表）、reason，每项职责恰好归属一次。省略时一项职责对应一个可见区。
- ports 为端口 ID 到 [单元 ID, 网络 ID] 的映射。links 为受检端口对，每项含从驱动到接收的 ends 两端口 ID 和 role。可用 signal、control、clock、supply、bypass、return、feedback、sense、high_z。分支逐对列出，跨元件链按实际网络拆段。supply 和 bypass 必填 back，列出同一对单元反向的返回端口。并行关联用独立端口对。无法用两端表达的分布路径另存整网证据。
- 单项 links 可附 limits 指标上限字典和 basis，注明来源、量纲与测法。不得从试布最佳值倒设阈值。可选 associations 为单元到 {zone,port,reason} 的映射，port 必须有实际链路连到目标区。
- layers 必须是按物理顺序排列的非空数组。每个铜层 ID 为整数或非空白字符串，保持原类型、唯一性和顺序，不要求编号连续，不限制为固定层数。locks 和 marks 分别是按对象索引的硬锁与装配标识预期字典。确实无要求才允许空表。锁与标识逐层比较键、顺序、值及 JSON 解码后的类型，数值也保持原整数或浮点表示，布尔值不能替代坐标。将用料、预期脚表、硬约束及输入文件摘要一并纳入 plan。另存绘制单元到物理件的映射。

从技能根目录导入 `from scripts import review as r, page_evidence as e`。用 `r.fingerprint(plan)` 计算 plan_hash，**在绘制前**与输入快照一并保存。用户变更另起 revision。直接调用 r.audit 只做诊断，不能替代冻结和版本复核。

## 04 画图与回读

用 `r.partition(plan["blocks"],plan["zones"])` 展开可选合区。把展开结果作为 blocks 传给 `r.pack({"blocks": blocks}, sizes, usable, gap)`。sizes 按区提供预留边距后的宽高。按行生成位置建议，超界则扩页或拆页。按本机签名转换坐标和参数，再用原生图元绘制。不要将整个建议对象直接传给编辑器。

所有矩形用 [左,下,右,上]，先统一坐标方向和单位。将标签 ID 映射至同一支路可用的 [锚点 ID,实测文字矩形] 列表，调用 `r.anchors(labels, blockers, usable, gap)`，blockers 为避让矩形列表。空结果值表示需要局部重排。修改后重新导出。

- 从重开后单页 .esch2 和同版原生 getGeometry 回读构造 `view = e.page_view(path, pins, identities=ids)`。pins 按器件图元 ID 提供带 bodyBBox 的引脚数组，ids 将图元映射到绘制单元。输出 frames、titles（名称与锚点）、units、hidden、nc 及源摘要。默认把未旋转矩形作为分区框。装饰框、分栏、特殊符号、跨页或不支持的源格式须按图元身份另核，不可默默丢掉。多页逐页核图并另做全工程比对。
- 必填 usable，取原理图坐标下扣除图框和标题栏后的可用矩形。区框允许贴可用矩形边界，不能越界，成员须在内部。另填 ink_bounds，取与墨迹完全相同坐标系的有效页面裁切矩形。即使两者数值相同也需分别取证。ink 和 obstacles 分别为 [非空白文字,边界] 与 [障碍名,边界] 列表。必须有实际文字记录，无障碍时显式填空列表。可选 `e.pdf_ink(pdf_path, page_number=0)` 使用 pypdfium2 提取 PDF 文本对象，障碍和裁切框应转换到文本对象所在的 PDF 坐标系，核对页面旋转和原点偏移。文字包络必须完全落入裁切范围，不用原理图单位直接裁判 PDF 点数。无此库可提供独立测量。文字框交叠只提示待核。结合实际字形、连线与符号放大图复核。若为字距误报，保留原记录和局部证据，用复测后的字形包络重验。未检查的路径文字或遮挡不可签字。
- electrical 由 `e.electrical(expected, actual, expected_nc, actual_nc, expected_bom, actual_bom)` 逐行比较规范化列表，保留重复。不同抛出异常，记录差异并填 false。visual 代表独立的图面核查结论。缺证填 null，确认不符填 false。

## 05–08 实板与试布

board 提供 layers、locked、marks、paths、drc、air。按冻结键回读锁和标识。每条路径用相同有向 ends 记录 connected，按需补 back、return_connected、采样 independent 及限值对应的实测字段。每个布尔值都要有同版原始证据。drc 只接受原生严格检查通过的 true，air 为完整飞线整数计数。制造复核须填写 `manifest_changes = e.changed_files(root, hashes)`，hashes 为清单的相对路径到 SHA-256 字典。此函数只查已有条目，另核对必交集合及新增文件。

用 soft_links 引导候选，先合并物理件并保护硬锁。调用 `r.trials(candidates)` 前给每个候选独立 id、相同的 input_hash、rules_hash、budget、engine 和 targets。eligible 仅在硬约束和原生复核通过后填 true。cost 使用相同键、单位及越小越好的非负代价。返回没有被其他合格方案全面压过的候选 ID。无结果则保留快照，禁止用降级条件重新排名。

## 合并回执

在技能目录用 `py -3.12 -B scripts/review.py <运行目录下的交接文件.json>`（替换尖括号部分）。UTF-8 JSON 顶层包含 skill（取自冻结时的 state.json）、plan、plan_hash、view、board。标准输出是 JSON，非通过返回非零。逐条记录 issues 的 stage、rule、object、status，先处理 retry_from。遇到非有限数（包括指数溢出）时，nonfinite 的 object 为指向首个异常字段的 JSON Pointer。修复数据来源后重新采集，禁止截断成门限内的值。未知阶段先查输入。提前阶段只做已有部分，后续占位数据不得写 passed。

passed 只表示所给交接项一致。宿主仍须对照 [状态与恢复](state.md) 复核实际证据范围、摘要、图板身份与时序。缺 Python 的宿主按同一字段手工记录，明确工具未运行。没有相应实测证据一律 unverified。
