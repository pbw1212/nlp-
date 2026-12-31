# MAPAS：面向长程任务的个人与多智能体可信记忆系统

MAPAS（*Multi-Agent Personalized Agentic System*）是一套采用 **“大模型提议结构化语义、宿主确定性接管可信边界”** 架构的个人与多智能体可信记忆系统，基于真实 DeepSeek（`deepseek-v4-flash`）构建，同时支持单智能体三层记忆模式（`single`）与多智能体有界核验协作模式（`multi_fixed`），配套 7 页面可审计 Web 控制台、651 项自动化回归测试及自建冻结评测基准 **`MAPAS-Bench v1`** 与扩展实验集。

[项目全貌与研究路线](01_项目总览与核心成果/01_项目全貌与研究路线.md) · [全量实验核心数据总表](01_项目总览与核心成果/02_全量实验核心数据总表.md) · [主实验报告](02_实验评测报告与结果数据/01_MAPAS-Bench_v1四赛道主实验与消融评测报告.md) · [深化扩展实验报告](02_实验评测报告与结果数据/05_深化扩展实验结果报告.md) · [可交互实验图表](02_实验评测报告与结果数据/06_扩展实验交互图表.html)

---

## 一、 项目目录结构总览

```text
MAPAS/
│
├── 01_项目总览与核心成果/
│   ├── 01_项目全貌与研究路线.md                                        # 核心研究问题、五阶段递进闭环、四大算法落点与全仓库索引
│   └── 02_全量实验核心数据总表.md                                      # 全部基准实验的统一汇总表与原始 JSON 索引
│
├── 02_实验评测报告与结果数据/
│   ├── 01_MAPAS-Bench_v1四赛道主实验与消融评测报告.md                  # 主实验与消融定量分析（Semantic-19 / Hard-8 / 四赛道 38 组）
│   ├── 02_MAPAS-Bench_v1四赛道逐题原始评测数据.json                    # 四赛道 38 组逐题原始评测数据与 Trace
│   ├── 03_单智能体19题语义基线对比结果（无记忆_全历史_MAPAS）.json     # Semantic-19 三方对照（31.6% vs 78.9% vs 94.7%）逐题数据
│   ├── 04_长程多跳与状态演进8道难题实测结果.json                       # Hard-8 多轮搬迁、口误更正、跨重启与多跳推理实测数据
│   ├── 05_深化扩展实验结果报告.md                                      # 4～256 篇归档扩展、三轮子图修复、条件配对与五模式门控消融
│   ├── 06_扩展实验交互图表.html                                        # 离线可交互实验数据看板
│   └── extensions/                                                     # 扩展实验原始逐题 JSON 与统一指标汇总（metrics.json）
│
├── 03_自建评测基准数据集/
│   ├── 00_评测基准数据集总览说明.md                                    # 各评测基准的用途、规模与脚本对应关系
│   ├── mapas_bench_v1/                                                 # 冻结四赛道综合基准（ScopeCalib-16 / LossySource-8 / DriftDAG-8 / ExpGuard-6）
│   ├── mapas_bench_extensions/                                         # 扩展实验输入规范与复现说明（design.json）
│   ├── main_agent_semantic_baseline_v1.json                            # 主智能体跨会话语义记忆与隔离评测集
│   └── task2/                                                          # 检索召回、稀疏作用域解析与四态适用性回归标准集
│
├── 04_系统架构与核心算法文档/
│   ├── 01_核心算法与四项协同记忆机制总方案.md                          # 四大协同记忆机制的形式化建模与技术路线总纲
│   ├── 02_系统总体架构与运行边界说明.md                                # 系统模块拓扑、存储分层与安全边界概览
│   ├── 03_运行时集成与JSONL通信协议规范.md                             # MainAgent / AgentRuntime / JSONL App Server 协议契约
│   ├── 04_长期记忆版本演进与证据溯源设计（Task1）.md                   # 不可变 Revision 链、N:M Provenance 与可恢复回收站机制
│   ├── 05_两阶段检索与四态情境适用性门控设计（Task2）.md               # BM25/Dense/RRF 召回 + 四态适用性校准与不确定性透传
│   ├── 06_长程任务台账与工作上下文维护设计（Task3）.md                 # 结构化任务状态机、检查点恢复与渐进压缩保护
│   ├── 07_多智能体四角色有界DAG协作架构.md                             # Planner / Memory / Executor / Verifier 职责隔离与预算控制
│   ├── 08_需求驱动证据补查与原文字符窗口机制.md                        # EvidenceNeed + SourceResolver 有界原文窗口升级防幻觉机制
│   ├── 09_跨重启依赖失效传播与通用子图局部修复机制.md                  # 文件哈希前沿检测与已验证祖先子图复用 V \ (S ∪ Desc(S))
│   ├── 10_程序性经验双门控准入与撤销生命周期.md                        # 独立准入审核 + 前提门控抗错位污染 + 撤销失效联动
│   ├── 11_任务级自动验收封存与闭环调度机制.md                          # 全目标完成度核验、自动封存与经验异步提炼闭环
│   ├── 12_学术新颖性调研与相关工作定位.md                              # 与 RPEval / STITCH / MemSyco-Bench / Experience-Following 的学术对标
│   ├── 13_开源参考系统源码对比与借鉴边界.md                            # 与 Mem0 / Letta / Graphiti / Codex / OpenClaw 的源码级差异边界
│   ├── 14_命令行与接口完整操作手册.md                                  # CLI 斜杠命令、工作区授权、审批与故障排查说明
│   └── 15_Git仓库远端绑定与同步规范.md                                 # Git 唯一远端 pbw1212/nlp- 校验规范
│
├── code/
│   ├── src/memory/                                                     # Python 核心引擎源码（agent / collaboration / retrieval / task_state 等）
│   ├── tests/                                                          # 651 项自动化单元测试与消融验证套件
│   ├── scripts/                                                        # CLI/JSONL 入口、基准构建、评测与离线复算脚本
│   ├── web/                                                            # React 19 + Vite 8 七页面可视化控制台与本地 HTTP+SSE 桥接器
│   └── start_agent.cmd / start_agent.sh                                # 命令行智能体快捷启动脚本
│
└── 根目录工程配置文件
    ├── README.md / AGENTS.md / .env.example / .gitignore
    └── pyproject.toml / setup.cfg / setup.py / environment.yml / requirements-retrieval.txt
```

---

## 二、 快速启动与离线复现

### 1. 环境准备
```powershell
python -m pip install -e .
```
将 API 密钥配置于 `~/.agent_data/config/.env.local`（可参考 `.env.example` 设置 `DEEPSEEK_API_KEY`）。

### 2. Web 可视化界面
- **只读离线回放模式**（无需 API Key）：
  ```powershell
  cd code\web
  .\dev.cmd
  # 浏览器打开 http://localhost:5173/?src=fixture
  ```
- **实时多智能体桥接模式**：
  ```powershell
  cd code\web
  .\start.cmd multi
  # 浏览器打开 http://localhost:5173/?src=http
  ```

### 3. 离线测试与实验数据核验（零在线调用）
```powershell
# 全量后端自动化回归测试（651 passed, 1 skipped）
python -m pytest -q

# 离线核验主实验与扩展实验全部逐题数据，并重新渲染交互图表
python code/scripts/verify_results.py
python code/scripts/verify_extensions.py
python code/scripts/render_extensions.py
```

### 4. 在线运行 CLI 与基准评测
- **CLI 智能体**：`.\code\start_agent.cmd`（`single`）或 `.\code\start_agent.cmd --execution-mode multi_fixed`（多智能体协作）
- **主评测套件**：`python code/scripts/run_mapas_bench.py --track all`
- **扩展实验套件**：详见 [扩展实验设计说明](03_自建评测基准数据集/mapas_bench_extensions/README.md)
