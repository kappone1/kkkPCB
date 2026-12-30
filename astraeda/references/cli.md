# CLI 操作约定

依据 [嘉立创专业版命令行](https://prodocs.lceda.cn/cn/api/guide/cli.html) 和 [官方 Agent 指南](https://prodocs.lceda.cn/docs/cli-for-ai.md)。中文客户端可执行文件为 lceda-pro。在线版不能提供此桥接。文档与本机不同，以本机帮助为准。下列命令从技能目录执行，PowerShell 示例。先检查退出码，JSON 命令还要检查 ok 和 value。不要用 --version，版本见帮助首行。

~~~powershell
lceda-pro --help
lceda-pro doctor | Out-String
lceda-pro mode query | Out-String
lceda-pro open --help
lceda-pro invoke --help
lceda-pro doc api --help
lceda-pro doc api --search createBoard
lceda-pro doc api --class-name DMT_Board --method-name createBoard
~~~

阶段文件中的类名和方法名用于查文档。参数对象、枚举和返回类型继续用 --class-name 查。执行时使用文档给出的 eda 实例名、大小写和 await 语义。只查询当前需要的接口。缺少签名则先查同功能公开 API，无可验证替代就记录缺口。

## 首次连通

仅在需要时新开独立窗口。现有工程用 open --path 后接授权路径，或通过 session list 确定用户指定的会话。不要切换全局模式、接管不明窗口或直接改写 .eprj3。下面仅创建空会话并探测。关闭时只使用本次新建的会话 ID。

~~~powershell
$r = lceda-pro open --headless true | Out-String | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$r.ok -or !$r.value.sessionId) { throw 'open failed' }
$s = $r.value.sessionId
$probe = lceda-pro invoke --session $s --code-file scripts/probe.js | Out-String | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$probe.ok -or $probe.value.probe -ne 'astraeda-0.2.2-dev') { throw 'probe failed' }
$probe.value
~~~

无后续工作或已核实落盘才执行 `lceda-pro session close --session $s --destroy`，核查返回状态。不得关闭用户会话。新建本地工程优先半离线模式，若不满足则暂停写入，避免无意云同步。

## 写入与核对

每个 JS 文件是一段独立异步函数体。通过 --code-file 运行，动态数据用 --args 传 JSON 对象，脚本内读 __CLI__.args。不要拼接用户输入作为代码。外部请求超时后脚本可能仍在执行。先查工程树、对象和 jobId，不得盲目重试。顶层 ok 只表明调用完成，布尔值检查 true，Source 返回检查 ok 及 value，对象检查身份、数量和内容。失败应抛错并记录已完成的子操作。

每次写入或导出前，用 eda.dmt_Project.getCurrentProjectInfo() 匹配工程 UUID。按目标 UUID 定位文档，调用 eda.dmt_EditorControl.openDocument，取得 tabId 并等待 waitForDocumentReady(tabId, 60000) 返回 true。用 eda.dmt_SelectControl.getCurrentDocumentInfo() 比对 parentProjectUuid、uuid 和 documentType。不要默认取第一块板或第一页。编辑期间独占该会话。保存后读回关键内容，切会话前核实持久化。

仅在对应文档已激活且稳定时，运行 scripts/check.js。例中 $projectId 与 $docId 由真实回读赋值，kind 为 sch 或 pcb。若旧版 PowerShell 丢失 JSON 引号，改用宿主的参数数组启动进程。

~~~powershell
$target = @{projectId=$projectId;docId=$docId;kind='pcb'} | ConvertTo-Json -Compress
lceda-pro invoke --session $s --timeout 120000 --code-file scripts/check.js --args $target | Out-String
~~~

nativeClear 仅表示此次原生布尔检查通过，PCB 还要求飞线查询为空。飞线计算启用不代表重算完成。应在重铺与保存后重复读取验证稳定性。非空时用 getRatlines 的 cursor 和 nextCursor 取完分页，详细 DRC 需另存全量，不能把分组数当错误总数。
