# 多域引脚与成组布线

只在多电压域、紧密扇出、同步组、差分对或分批恢复时读取相关段落。工具均在技能目录下，Python 3.12 标准库即可。以下调用在技能目录内执行。代码中的参数由宿主从当前工程及独立预期填入。输入证据不足时保留待核。测试中的数字只适用于测试。

## 02–04　独立预期

逐器件确认订货号、封装版本、球位来源、功能启用状态、工作模式及锁定脚。一个可选域可处于使用、保留、停用或待确认状态。依厂商资料分别列出供电、偏置、校准、参考、上电次序和未用脚处理。未知用途不能自动接地。按负载组做电流预算，沿稳压器、磁珠和开关的实际方向追到电源，导通条件未知不得缩线。缺源网络数、受影响脚数、ERC 未驱动与新增警告分别统计。

[引脚工具](../scripts/groups/pins.py)每次处理一个封装。先冻结独立的候选映射。

- part 传 order、package、source 与 banks。banks 是电源域到整数毫伏的映射。pins 用实际脚号字符串作键，每脚登记 unit、bank、functions、directions。允许另设 reserved、pair、polarity、byte、clock。物理 pair 填厂商配对资源标识。未确认或预留的脚标为 reserved。
- signals 按稳定信号 ID 记录 net、bank、mv、function、direction。可加 lock 指定物理脚、unit、mode、byte、clock。逻辑 pair 两支各带一个正负号 `+` 或 `-`，必须落到同一物理对。group 在这里专指必须同域、同字节、同采样时钟的子组。多字节总线拆成多个子组。声明 group 时必须提供候选脚的 byte 和 clock，只有极性约束时单独用 pair。未知分组限制先查资料，不能靠省略字段宣称厂商可用。
- 同名跨域先消歧。不同模式共用一个焊盘要求同一电气网并提供逐对的互斥依据。搜索耗尽只报告未完成。分配结果还须用厂商工具独立确认。
- pad_ids 从封装定义独立建立。每个逻辑脚对应实际物理焊盘标识列表。对重复焊盘先按局部几何或另一个可靠标识建立一一映射。固定供电单元和未参与分配的必需脚都要放入 fixed。每行形如 (位号, 绘图单元, 脚号, 实体焊盘标识, 网络)。NC 由宿主单独核查。真实图页逐单元复核，BOM 只计一次。不能用读回结果倒填预期。

~~~python
from scripts.groups.pins import allocate, bind, check_device, check_pads

solution = allocate(part, pins, signals, exclusions=mode_evidence, budget=search_limit)
expected = bind(ref, pins, signals, solution, pad_ids, fixed)
check_device(part, observed_part)  # 逐位号独立核对实装订货号和封装版本
check_pads(expected, observed_rows)
~~~

## 05　保护未走线焊盘

[出口工具](../scripts/groups/escape.py)在独立副本或离线候选上做有限正交搜索。先把板框、现有铜、全部焊盘、锁定对象与各类禁区放入同一坐标系。只接受整数坐标。用 `audit.ticks(value, scale)` 做无舍入换算。确认工具的边界语义后显式传 equality。最小净距、板边和孔尺寸按工艺传入。无法精确表示的坐标不能强转，规则随对象变化时可采用有依据的保守上界，记录可能的误拒。

- Window 接受实际物理层序 order、允许信号层 signal、矩形合法范围 (左, 下, 右, 上)、障碍、gap 和 equality。可传一种已授权的 via=(首层, 末层, 孔径, 外径)。不传则不搜索落孔。
- Copper(net, layer, a, b, width, kind) 表示圆头线段，a 和 b 为坐标元组，重合时为圆。kind 可为 track、pad、hole、no_track、no_via、block。跨层焊盘逐层列出。Via(net, at, span, drill, diameter) 按完整层序占用。已存孔不得直接叠钻。同网孔的复用与内层平面连接需另证。禁覆铜区域在重铺时独立检查。
- 无法表达的轮廓要用经确认的外包络，或停在未验证。圆格快速估算不能代替实物几何。特别检查板内开槽、参考面、连接器和封装内压线。工具不解析任意多边形和工厂规则，不推断电流、阻抗或工艺合格。

~~~python
from scripts.groups.escape import Window

window = Window(order, allowed, bounds, fixed_shapes, clearance, equality=touch_ok, via=via_style)
result = window.guard(proposal, neighbors, step=grid_step, radius=grid_steps)
~~~

neighbors 每个实体 ID 对应 (网名, 起始层, 中心元组, 线宽)。输入全部受影响邻脚。proposal 同时包含两支的铜线及孔。对同一未布版本按相同预算比较逐网、成组和带邻脚检查的方案。分别看 edge 和 via。边界点与可落孔点是局部证据。lost 非空时退回候选，unknown 包含无已证继续通道的焊盘。先换出线方向，再换层或改顺序。不得回滚已确认铜。eligible 只允许进入下一轮试布。

## 06　分批、恢复与全板复核

先用本机 doc api 核对 IPCB_AutoRoutingProps 与 PCB_Document.startAutoRouting。绑定并激活目标 PCB 后才可在独立副本调用。[作业工具](../scripts/groups/jobs.py)的 options 只适配已验证的常规引擎。all_nets 必须来自完整板网清单，与冻结预期交叉核对。未解析的无网对象须先处理。极速引擎的选网和选层语义不同。

~~~python
from scripts.groups.jobs import options, resume, inspect_batch

props = options(all_nets, selected, order, allowed)
~~~

只提交一次 startAutoRouting(props)。写前落盘保存 project、document、session、version、inputs、rules、scope、board 八个身份字段，分别对应工程、文档、会话、版本、输入摘要、规则摘要、作业范围摘要和上次合格板的指纹。取得 jobId 后立即追加。重新进入时，另从当前客户端与留存基线提取这些字段，不能把旧字典直接当作新观察。

- `resume(saved, current, receipt)` 接受 getAutoJobStatus 的值。poll 只查原任务。会话变更或作业失效走 reconcile，先读盘及重开，对照完整网表、规则、未连和原铜，再决定是否有缺失范围。不能凭相同 jobId 接管作业。quarantine 保留故障副本，复查原版，禁止直接重复执行。
- inspect_missing_partial 表示常规作业缺少部分完成标志。与 inspect_saved_board 一样需独立核对实体。等待写盘，重开后再读。使用 [只读脚本](../scripts/read_batch.js) 作为 invoke 函数体，显式传 projectId、docId，只有同一会话续查时传 jobId。脚本不会开文档或保存。pending 时不验收。对静止的板调用两次，检查版本、几何、分页及计数。先前作业的快照不能替代磁盘文件。
- inspect_batch(snapshot, selected) 分别给出本组和其他网的飞线数、违规分类及原生检查结果。前后分别核对新增警告和失败对象。完整检查还需独立校验端点、所有支路、锁定状态、叠层和实际重铺铜。零飞线不能替代这些检查。

## 06–08　几何及相对时序

[复核工具](../scripts/groups/audit.py)只支持直线与普通通孔。`native_objects(snapshot, order, unit, scale)` 要求层序、单位与精度一致。必须事先排除未采集的弧线、盲埋孔和其他铜类型，另验覆铜与锁定对象。若回读存在无法无损换算的浮点尾数，保留原值并单列待核，不能随意放宽门限。

`audit_batch(order, previous, intended, observed, scope)` 比较整套图元。手工写入时用事先冻结的目标，原生自动布线时用首次通过约束检查的副本作持久化对照并注明来源。检测范围外变动、重叠多算、擦除旧铜和错网，接受等价共线切分。不得用同一份实读数据自证意图。还须用独立预期端点逐网核图、核板、核连通。

用 `measure(order, copper, net, start, end, z)` 从已核实接触的源和目的 (层, x, y) 追踪，z 按物理顺序提供同单位铜层中心深度。只处理单路径、过孔中心落在端点的情形。分叉、额外支路、悬空段、接触歧义和残桩需另验。缺深度不能宣称跨层总长已知。

`compare_group(positive, negative, data, pair_limit=..., group_limit=...)` 用两支选通路径的均值作参考，适用前提是该接口明确采用此口径。分别核对极性、路径、换层顺序、孔数、对内差值与各数据相对选通偏差。delay_ps 需给出每条完整路径经过核准的传播与封装延迟合计，budget_ps 为实际相对选通预算。timing_ok 仅判传入预算。缺证据返回 None。不能替代耦合间距、参考面连续性、阻抗和系统时序签核。

封装、引脚模式、电压域、网络角色、叠层或工艺变化时，从最早受影响阶段失效并复测。仅文字变更且冻结物理输入一致时可以复用原证据。
