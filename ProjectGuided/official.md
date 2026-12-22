# 官方资料核对记录

核对日期为 2026-12-22。以下为官方资料解读，工程实测另行记录。链接指向持续更新的页面。

## 赛事交付

- [活动页](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)和 [FAQ](https://oshwhub.com/article/article_lmhssouw)列明报名与作品提交截至 2027-02-12。个人限一次报名、一个项目、一个赛道。立项获批后独立开发，保留连续真实提交。可在私有仓库开发，提交时须在 GitHub 完整公开，并保证评审期间可用。公开操作另须用户授权。
- 中文 README 要给出目标验收表、安装步骤、至少三个可运行案例的命令与预期。视频要展示实际操作、异常或条件变化、完成程度及限制。README 和视频话题或简介均保留 `#嘉立创EDA AI生态热身赛`。
- AI Agent 赛道须实际接入大模型，至少提供一家厂商可复验记录，注明模型与版本、测试样例、命令和预期。跨厂商按同一作品版本及同组样例统计，每家计一次。客户端数量不能代替模型厂商数量。
- [灵感库](https://oshwhub.com/article/article_lmecuseu)将许愿式开发描述为从需求到可编辑工程和制造交付，再到保护锁定项的增量改版和复验。选题示例不等于统一评分阈值。官方拒绝简单换壳、预设假结果、已有成品改名及核心实现高度雷同等项目。

## 官方 Skill 和 CLI 的分工

[官方 Skill 原文](https://github.com/easyeda/easyeda-cli-skill/blob/main/SKILL.md)与[安装说明](https://github.com/easyeda/easyeda-cli-skill)已涵盖跨平台安装探测、发行版识别、命令发现、会话管理、原理图 Source 操作、网表和制造文件导出。其说明建议客户端至少 4.1.118，以同时具备落盘及画布等待接口。AstraEDA 可沿用官方交互约定，无需复制安装检测脚本。

结合 [CLI 指南](https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md)的工程操作、文件方式和故障说明，执行时应区分以下状态。

| 场景 | 判断依据和行动 |
| --- | --- |
| 客户端可用 | 用本机 `--help` 和 `doc api` 核实版本能力。`doctor` 检查桥接与版本，`mode query` 检查运行模式。通过 `session list` 单独确认目标工程，只清理本次创建的会话。 |
| 数据可读 | 原理图写入后，磁盘取证前等待 `waitForPersistReady`，画布派生的网表及 DRC 前激活原理图并等待 `waitForAllDocsConsistent`。另查等待结果，不能仅依赖外层 `ok`。 |
| 文件与编辑器同步 | 文件夹工程双向同步。直接写入前按本机 `doc format` 核对格式，用 `format validate` 验证，再由编辑器复读对象和网络。官方 Skill 标明 PCB Source 尚处 alpha 阶段，优先使用已核实的公开 PCB 接口。 |
| 超时与重试 | `invoke` 超时后脚本可能继续执行。应查执行状态、任务及已有对象，防止重复创建。阻塞式 `autoRouting` 有 900 秒上限，长任务优先 `startAutoRouting`，保存作业 ID 并查询进度与日志。 |
| 导出及验收 | 检查返回值、文件存在性和内容。作业结束、格式有效、DRC 通过和满足需求是四项独立判断。订单功能不进入自动验证流程。 |

## 对 AstraEDA 的取舍

[四层板教程](https://oshwhub.com/article/article_lbarnkya)给出完整提示及参考结果，[六层板工程](https://oshwhub.com/li-chuang-kai-fa-ban/project_tboybngb)展示复杂应用。官方参考值不能写作本项目跑分。官网练习题是带 Type-C 充电的锂电 555 呼吸灯，另有 CLI 指南的 API 示例。基线必须标出实际复现的对象和完成阶段。

建议首轮对比固定客户端版本、输入、规则与预算，保留原生输出、错误、耗时和未验证项。后续优先验证网络拓扑与需求的对应关系、改版前后的锁定对象差异、失败后的恢复效果，再决定是否增加几何优化算法。
