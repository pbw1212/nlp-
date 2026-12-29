# 项目文档地图

> 项目名称：MAPAS（2026-10-20 起）。2026-10-14 [维护报告](maintenance/2026-10-14/Agent系统维护与升级准备报告.md) 是当日状态的历史记录；当前多 Agent 状态见下方架构与阶段文档。

当前 Git 远端和同步前核验要求以[仓库绑定规则](repository-policy.md)为准。带日期的维护、评测和发布材料保留当时的仓库字段，仅供历史追溯，不作为当前 Git 操作的远端指引。

核心算法、论文联系、阶段边界与研究方案见 [MAPAS 核心算法与技术方案](research/mapas-core-algorithms.md)；当前架构及协作范围见 [系统架构](architecture/overview.md) 与 [多 Agent P1](architecture/multi-agent-foundation.md)。阶段测试证据见 [P0–P1 报告](phases/multi-agent-p0-p1-20261014.md)。
最新运行、调度、恢复与同步前验收见 [2026-10-31 系统审计](maintenance/system-audit-20261031.md)。
后续发现的下游 Verifier 原始证据漏传及最新回归见 [2026-11-05 修复报告](maintenance/verifier-evidence-20261105.md)。
启动、异常输入、工具返回、MCP 和长会话诊断的后续检查见 [运行边界复检](maintenance/runtime-reaudit-20261105.md)。

本目录是项目可维护知识的 source of truth。Protected-local 原始材料不属于 canonical Git，也不是正式规格；所需设计知识必须整理进本目录。

## 文档层级

- `architecture/`：系统当前是什么；随实现同步更新。
- `decisions/`：为什么采用当前设计；Accepted ADR 原则上 append-only，变更通过新 ADR supersede。
- `phases/`：每个阶段的起点、工作、验收、限制和 Git 归档。
- `research/`：外部实现证据、借鉴等级和研究缺口。
- `traceability.md`：需求/问题到 ADR、代码、测试、阶段和 commit/tag 的映射。

## 先读哪些文档

- 项目名称与兼容约定：[ADR-0023](decisions/ADR-0023-project-rename-to-mapas.md)。
- 使用产品：[`cli-user-guide.md`](cli-user-guide.md)；CLI、全局数据目录、工作区、工具、MCP 和两种输出模式均以此为准。
- 使用 Web 界面：[Web 使用指南](../code/web/README.md#14-前端测试与使用指南)。
- 研究算法：[`research/mapas-core-algorithms.md`](research/mapas-core-algorithms.md)。
- 理解系统：[`architecture/overview.md`](architecture/overview.md) 与 [`architecture/system-integration.md`](architecture/system-integration.md)。
- 查看当前进度：[`project-progress.md`](project-progress.md)；早期记录见 [`history/project-progress-2026-09-05.md`](history/project-progress-2026-09-05.md)。
- 协作中的证据需求、原文读取与缺口阻断：[`architecture/source-backed-evidence.md`](architecture/source-backed-evidence.md)。
- 任务级完成、自动经验与持久调度：[`architecture/task-lifecycle.md`](architecture/task-lifecycle.md)。
- 来源版本与跨重启修复：[`architecture/repair-execution.md`](architecture/repair-execution.md)。
- 程序性经验准入、适用性与撤销：[`architecture/procedural-experience.md`](architecture/procedural-experience.md)。
- 使用 JSONL host：查看 `code/scripts/personal_agent_app_server.py` 的模块说明和 `system-integration.md` 的协议列表。

`phases/`、`evaluations/` 和带日期的 `research/` 文件是历史记录或研究证据，
其中的旧 Provider、旧测试数量和“当时尚未实现”只描述对应快照，不覆盖当前 main
状态。当前能力判断不得引用历史报告中的旧结论。

Task 2 当前 academic positioning 与 source register 见 `research/task2-academic-novelty-survey.md`；它 supersede 早期宽泛 novelty interpretation，但不改变已实现的 Recall/Applicability 工程边界。

当前运行时失败与日志契约见
`decisions/ADR-0020-failure-truthfulness-and-journal-integrity.md`，对应实施与门禁记录见
`phases/phase-4d-failure-truthfulness-hardening.md`。

## 状态词

- **Implemented**：代码和测试均存在。
- **Simplified baseline**：可运行，但不代表论文或成熟产品的完整复现。
- **Planned**：已有边界，尚无实现。
- **Deferred**：明确不在当前阶段实现。
- **Research hypothesis/gap**：需要实验验证，不能作为已实现能力宣传。
