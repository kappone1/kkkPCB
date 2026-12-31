# AstraEDA

面向嘉立创 EDA 专业版 CLI 的轻量硬件设计技能包。目标是在 Codex、WorkBuddy、ZCode 等宿主内，从自然语言需求生成可编辑工程，支持保留约束的增量改版和复验。

## 安装与使用

AstraEDA 是一套供 AI 客户端调用的 Skill。安装一次后，在对话里选择 `astraeda`，直接描述你想做的电路。

### 1. 准备本机环境

- [下载仓库 ZIP](https://github.com/kappone1/kkkPCB/archive/refs/heads/main.zip) 并解压。找到包含 `SKILL.md`、`references/` 和 `scripts/` 的 [astraeda 文件夹](astraeda/)，安装时保留整个文件夹及其内部结构。
- 要实际绘图，请在同一台电脑安装嘉立创 EDA 专业版及其 CLI，并准备 Python 3.12。打开编辑器，在终端运行 `lceda-pro doctor` 确认连接。暂时没有 EDA 环境时，可以先让客户端整理需求和设计方案。

### 2. 选择一个客户端安装

| 客户端 | 安装方法 | 如何调用 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | 将 `astraeda` 文件夹复制到用户主目录下的 `.agents/skills/`。Windows 下入口应为 `%USERPROFILE%\.agents\skills\astraeda\SKILL.md`。 | 新建本地对话，输入 `$`，选择 `astraeda`，再输入需求。 |
| [WorkBuddy](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) | 将解压出的 `astraeda` 文件夹单独压缩成 `astraeda.zip`。在「专家·技能·连接器 → 技能 → 添加技能 → 上传技能」导入并启用。 | 在本机对话的「+」菜单中选择技能 `astraeda`，输入需求并发送。 |
| [ZCode](https://zcode.z.ai/cn/docs/skill) | 将 `astraeda` 文件夹复制到用户主目录下的 `.zcode/skills/`，或当前项目的 `.zcode/skills/`。 | 在 ZCode Agent 新会话里输入 `$`，选择 `astraeda` 并补充需求。 |

如果列表里没有出现技能，请检查是否多套了一层目录，再重启客户端。其他支持本地 Skill 的客户端也可按其说明导入整个文件夹，或在对话中明确指定 `astraeda/SKILL.md` 的本地路径。

### 3. 选中技能后，发送你的需求

> 帮我设计一块双层 3.3 V 分压测试板。用两只 10 kΩ、1% 的电阻，三针排针依次为 VIN、OUT、GND，空载输出目标为 1.65 V。请在当前工作区新建独立工程，完成原理图、PCB 布局布线和 3D 预览。保存重开后，报告逐脚连接、ERC、DRC 和剩余飞线，列出尚未验证的项目。

在同一对话中可以继续改板，例如「把排针移到左侧，保留电阻位置，重新布线并复查」。只授权客户端访问本次工程需要的目录和本机工具。

### 验证范围

**当前开发版为 v0.2.2-dev。** 已验证显式加载。上表按各客户端的技能机制编写，自动发现和跨客户端端到端运行仍待逐项验证。详见[独立实测](ProjectGuided/v010.md)。

[分组核查与复测](ProjectGuided/groups.md) 包含多域分配、邻脚出口、分批恢复、逐网铜核对及对内和组内的独立指标。

[跨阶段质量核查](ProjectGuided/quality.md) 提供回读、试布与回归说明。标准库可直接运行检查，只有可选的 PDF 文字提取使用 pypdfium2。

## 本地检查

在 Windows PowerShell 进入仓库根目录。使用 Python 3.12 标准库，无需安装依赖。

```powershell
py -3.12 -m unittest discover -s tests -v
node verify.cjs  # 可选，仅开发验证需要 Node.js
lceda-pro doctor
```

首条命令应返回 OK，覆盖调用失败、作业中断、部分完成及证据缺失。最后一条仅诊断桌面桥接，未开启编辑器时 connected 可为 false。离线测试不操作 EDA。

## 研发入口
- [开发规范](AGENTS.md)
- [当前项目边界](ProjectGuided/architecture.md)
- [官方资料与交付要求](ProjectGuided/official.md)
- [版本能力矩阵](ProjectGuided/capabilities.md) 可用 `py -3.12 tools/probe.py` 只读复查 15 类 47 个目标方法。索引命中不保证实操成功。
- [原生案例复测](ProjectGuided/baseline.md) 会创建独立的本地实验工程，运行前先阅读副作用说明。

## 当前实测边界

3R1C 基础案例经原生布局和重布后 PCB 严格检查通过，原理图仍有 8 条警告。工程功能尚未验证。提交比赛前还需验证安装、至少三个真实可运行案例、模型运行记录、目标验收表和演示视频。未授权不得公开。

#嘉立创EDA AI生态热身赛
