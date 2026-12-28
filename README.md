# AstraEDA

面向嘉立创 EDA 专业版 CLI 的轻量硬件设计技能包。目标是在 Codex、WorkBuddy、ZCode 等宿主内，从自然语言需求生成可编辑工程，支持保留约束的增量改版和复验。

**当前开发版为 v0.2.2-dev。** 将 [astraeda](astraeda/SKILL.md) 整个目录交给宿主，或显式指定其中的 SKILL.md。保留相对路径。已验证显式加载，自动发现和其他宿主待测。详见[独立实测](ProjectGuided/v010.md)。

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
