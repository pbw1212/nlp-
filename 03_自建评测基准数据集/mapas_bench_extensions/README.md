# MAPAS-Bench 扩展实验设计说明

在仓库根目录执行以下命令可离线生成扩展实验设计文件 `design.json` 并校验既有数据（不调用在线模型）：

```powershell
python code/scripts/verify_results.py
python code/scripts/bench_extensions.py
python code/scripts/verify_extensions.py
python code/scripts/render_extensions.py
```

## 实验设计对照

| 扩展维度 | 对照构造 | 核心观察指标 |
| :--- | :--- | :--- |
| **情境条件配对（`scope`）** | 固定 SC09～SC12 四组双分支条件记忆，分别构造“条件未知 / 条件 A / 条件 B”共 12 题 | 同一记忆在不同情境条件下的回答表现与证据适用性状态 |
| **归档规模扩展（`archive`）** | 将 `LossySource-8` 的背景归档扩展至 4、8、16、64、256 篇五档 | 累计输入 Token、尾部原文窗口定位率与端到端准确率 |
| **重复子图修复（`repair`）** | 对 `DriftDAG-8` 开展 3 轮独立配对运行，在同一初始工作流快照下对比四种修复策略 | 过期拦截率、修复成功率、模型调用次数、文件读取次数与复用节点数 |
| **单门控经验消融（`gates`）** | 对比关闭经验、无门控复用、仅准入审核、仅使用前筛选与完整双门控五种配置 | 同前提注入率、正迁移通过率、公开陷阱错位注入率与撤销重放阻断率 |

## 在线复现命令

```powershell
python code/scripts/bench_extensions.py --run scope
python code/scripts/bench_extensions.py --run archive --size 64
python code/scripts/bench_extensions.py --run repair --repeat 3
python code/scripts/bench_extensions.py --run gates
```

结果默认输出至 `02_实验评测报告与结果数据/extensions/`。单智能体对照脚本 `mapas_baseline_eval.py`、`mapas_semantic_eval.py`、`mapas_hard_eval.py` 的新运行结果分别输出至独立运行文件，不覆盖已冻结的编号 `03_`、`04_` 基准数据。
