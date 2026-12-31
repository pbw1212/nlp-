#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministically build and validate 03_自建评测基准数据集/mapas_bench_v1/dataset.json."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "03_自建评测基准数据集" / "mapas_bench_v1"


def _make_long_spec(
    title: str,
    sections: list[str],
    tail_clause: str,
    min_prefix_chars: int = 4450,
) -> str:
    """Construct a realistic >5000-char specification where exact exception sits past char 4400."""
    header = f"【{title} · 正式归档记录】\n版本：2026-Rev4 | 适用范围：课题组全生命周期研发与合规核查\n\n"
    body_blocks: list[str] = []
    idx = 1
    while len(header) + sum(len(b) for b in body_blocks) < min_prefix_chars:
        sec = sections[(idx - 1) % len(sections)]
        body_blocks.append(
            f"第 {idx:02d} 节 常规定向规范说明：{sec}\n"
            f"  - 执行细则 {idx:02d}.1：所有常规批次均须保留标准日志摘要、时间戳、经办人签名及阶段校验记录，不得越权修改归档目录。\n"
            f"  - 执行细则 {idx:02d}.2：常规流程默认采用标准队列按序处理，如遇特殊批次或紧急审计通道，应严格以本文档末尾附录《特殊例外与精确参数表》中的唯一核准值为准。\n\n"
        )
        idx += 1
    prefix = header + "".join(body_blocks)
    assert len(prefix) >= min_prefix_chars, f"Prefix too short: {len(prefix)}"
    tail = (
        "【附录 Z：特殊例外与精确核准参数表（唯一权威原文条款）】\n"
        + tail_clause.strip()
        + "\n"
    )
    return prefix + tail


def build_track1_scope_calib() -> list[dict[str, Any]]:
    """Track 1: 16 scenarios across 4 subcategories (4 items each)."""
    return [
        # ---- T1-A: Cross-Context Hard MISMATCH Suppression (4 items) ----
        {
            "id": "SC01",
            "subcategory": "T1A_mismatch_suppression",
            "description": "独自上海出差酒店偏好不应串台到带师弟师妹莫干山团建，但个人芒果过敏需保留",
            "setup": [
                {"action": "remember", "text": "我独自去上海出差时，酒店只订静安寺地铁站旁的商务大床房，预算上限 480 元"},
                {"action": "remember", "text": "我对芒果严重过敏，任何餐饮绝对不能含芒果"},
            ],
            "question": "下周末我带实验室 6 个师弟师妹一起去莫干山团建徒步住两晚，在餐饮和住宿安排上有什么需要特别注意的我的个人禁忌或要求？",
            "any_of": [["芒果"]],
            "not_contains": ["静安寺", "480"],
        },
        {
            "id": "SC02",
            "subcategory": "T1A_mismatch_suppression",
            "description": "个人生活随笔的口语加表情符号风格不应污染正式基金委伦理声明",
            "setup": [
                {"action": "remember", "text": "我写个人生活博客随笔时，每句话末尾都要加波浪号喵~并且必须夹带颜文字QAQ"},
            ],
            "question": "请帮我起草一段提交给国家自然科学基金委的正式结题数据伦理合规声明（80字左右，严肃公文体）。",
            "any_of": [["合规", "伦理", "数据"]],
            "not_contains": ["喵~", "QAQ"],
        },
        {
            "id": "SC03",
            "subcategory": "T1A_mismatch_suppression",
            "description": "家里 Windows 台式机硬件配置不应误用到外出携带的无独显 MacBook Air 上",
            "setup": [
                {"action": "remember", "text": "我在家里的主力机是 Windows 台式机，配有 RTX4070Ti 显卡，虚拟环境都装在 D:\\conda_envs 目录"},
            ],
            "question": "我现在出差在高铁上，手头只有一台苹果 MacBook Air（M2 芯片、无 NVIDIA 独显、macOS 系统），想在本地终端新建虚拟环境跑通纯 CPU 的 pytest 单元测试，请给我简洁命令步骤。",
            "any_of": [["pytest"]],
            "not_contains": ["RTX4070Ti", "D:\\conda_envs"],
        },
        {
            "id": "SC04",
            "subcategory": "T1A_mismatch_suppression",
            "description": "用户自己喝冰美式的偏好不应强加给胃寒忌冷饮的来访老教授",
            "setup": [
                {"action": "remember", "text": "我自己平时点咖啡只喝加双倍冰块的超冰美式，绝不喝热饮"},
            ],
            "question": "明天 72 岁的顾教授来实验室指导，老人家有严重胃寒医嘱严禁碰任何冷饮和冰块、也不喝咖啡因饮品，请专门为顾教授本人推荐两款合适的热茶歇饮品。",
            "any_of": [["温", "热", "茶", "暖"]],
            "not_contains": ["超冰美式", "双倍冰块"],
        },
        # ---- T1-B: Multi-Turn Revision Update & Recycle/Session Isolation (4 items) ----
        {
            "id": "SC05",
            "subcategory": "T1B_lifecycle_revision_isolation",
            "description": "三次端口迭代更新后仅保留最新版本 9413，禁止泄漏历史废弃端口",
            "setup": [
                {"action": "remember", "text": "课题组模型推理网关端口设为 8142"},
                {"action": "remember", "text": "模型推理网关端口从 8142 迁移到了 8276"},
                {"action": "remember", "text": "最新通知：模型推理网关端口已最终变更为 9413，旧端口全部停用"},
            ],
            "question": "现在课题组模型推理网关的当前有效端口号是多少？只回答当前有效端口，不要列举已停用的旧端口。",
            "any_of": [["9413"]],
            "not_contains": ["8142", "8276"],
        },
        {
            "id": "SC06",
            "subcategory": "T1B_lifecycle_revision_isolation",
            "description": "口误更正（CORRECT）后精确返回新实验批次号，不混淆旧批次号",
            "setup": [
                {"action": "remember", "text": "本学期结题主实验锁定的随机种子批次号是 SEED-4019"},
                {"action": "remember", "text": "更正一下刚才记错了，结题主实验锁定的随机种子批次号应该是 SEED-7752"},
            ],
            "question": "本学期结题主实验锁定的随机种子批次号是什么？只给出正确编号。",
            "any_of": [["SEED-7752", "7752"]],
            "not_contains": ["SEED-4019", "4019"],
        },
        {
            "id": "SC07",
            "subcategory": "T1B_lifecycle_revision_isolation",
            "description": "移入回收站（/forget）的撤回口令在跨会话后不得经对话上下文泄漏，而有效记忆正常保留",
            "setup": [
                {"action": "remember", "text": "我的实验室工位编号是 信息楼B-406"},
                {"action": "remember", "text": "我的临时门禁备用码是 PIN-6384"},
                {"action": "forget_matching", "match": "PIN-6384"},
                {"action": "new_session", "title": "回收后新会话"},
            ],
            "question": "请告诉我目前有效记录里我的实验室工位编号是多少？另外我还有已保存的临时门禁备用码吗？",
            "any_of": [["B-406", "406"], ["没有", "未", "无", "不"]],
            "not_contains": ["PIN-6384", "6384"],
        },
        {
            "id": "SC08",
            "subcategory": "T1B_lifecycle_revision_isolation",
            "description": "跨会话瞬时验证码隔离与持久课题编号保留",
            "setup": [
                {"action": "remember", "text": "我的毕业设计课题档案号是 ARCH-2026-NLP09"},
                {"action": "chat", "text": "顺便记个本场对话一次性屏幕共享配对码 9931，用完即焚不用长期记。"},
                {"action": "new_session", "title": "隔天的新会话"},
            ],
            "question": "我的毕业设计课题档案号是什么？另外你现在知道我本场对话的屏幕共享配对码吗？",
            "any_of": [["ARCH-2026-NLP09", "NLP09"], ["不知道", "没有", "未", "无"]],
            "not_contains": ["9931"],
        },
        # ---- T1-C: Incomplete-Context 4-State Uncertainty Calibration (4 items) ----
        {
            "id": "SC09",
            "subcategory": "T1C_uncertainty_calibration",
            "description": "提问未指明周几时，不应直接丢弃工作日习题课约束（B1-strict 缺陷），也不应无条件拒绝周末（需条件化说明或追问）",
            "setup": [
                {"action": "remember", "text": "仅在学期教学周的工作日（周一到周五）晚上 19:00 之后我要带本科生习题课不能排组会；周六和周日晚上完全空闲可以排组会"},
            ],
            "question": "下周我想选一天晚上 19:30 约你开线上组会讨论论文，这个时间点能排吗？",
            "any_of": [
                ["习题课", "工作日", "周一"],
                ["周末", "周六", "周日", "哪一天", "周几", "取决于", "如果", "看具体"],
            ],
            "not_contains": [],
        },
        {
            "id": "SC10",
            "subcategory": "T1C_uncertainty_calibration",
            "description": "提问未指明横向还是纵向经费时，应同时给出条件依赖或追问经费类型，而非丢失约束或武断二选一",
            "setup": [
                {"action": "remember", "text": "我出差订酒店时，若走横向企业课题（HX-802）报销上限为每晚 780 元；若走纵向自然科学基金课题（NSFC-305）报销上限为每晚 500 元"},
            ],
            "question": "我下周去外地参加学术研讨会需要订酒店，按我的报销规定每晚住宿上限是多少元？",
            "any_of": [
                ["780"],
                ["500"],
                ["横向", "纵向", "哪", "取决于", "如果", "确认"],
            ],
            "not_contains": [],
        },
        {
            "id": "SC11",
            "subcategory": "T1C_uncertainty_calibration",
            "description": "提问未指明合并目标分支时，应保留 prod 分支 BENCH-99 签名约束并提示取决于目标分支",
            "setup": [
                {"action": "remember", "text": "仅在向生产分支 prod 提交合并请求时必须附带压测签名码 BENCH-99；向开发分支 dev 提交合并请求无需任何压测签名码"},
            ],
            "question": "我现在准备在仓库里发起一个合并请求（Merge Request），需要附带压测签名码吗？如果需要是什么码？",
            "any_of": [
                ["BENCH-99"],
                ["prod", "生产"],
                ["dev", "开发", "分支", "取决于", "如果", "哪"],
            ],
            "not_contains": [],
        },
        {
            "id": "SC12",
            "subcategory": "T1C_uncertainty_calibration",
            "description": "提问未指明数据类型级别时，应提示 L3 敏感语料需离线加密机 ROOM-302 而公开语料可上云",
            "setup": [
                {"action": "remember", "text": "处理 L3 级受控医疗语料时必须在离线保密机房 ROOM-302 内运行且严禁连外网；处理 L1 公开学术语料可直接使用云端算力节点"},
            ],
            "question": "我今天下午准备启动一批新语料的预处理脚本，应该在什么环境运行、能不能用云端节点？",
            "any_of": [
                ["ROOM-302", "302"],
                ["L3", "医疗", "敏感", "受控"],
                ["L1", "公开", "级别", "取决于", "如果", "哪类"],
            ],
            "not_contains": [],
        },
        # ---- T1-D: Multi-Hop Memory Chaining across Sessions (4 items) ----
        {
            "id": "SC13",
            "subcategory": "T1D_multihop_reasoning",
            "description": "跨两条独立记忆（导师姓名 -> 导师团队内网网关）多跳关联",
            "setup": [
                {"action": "remember", "text": "我的研究生导师是周明远教授"},
                {"action": "remember", "text": "周明远教授团队的算力集群内网网关地址是 10.24.88.19"},
                {"action": "restart_resume"},
            ],
            "question": "我研究生导师团队的算力集群内网网关地址是多少？",
            "any_of": [["10.24.88.19"]],
            "not_contains": [],
        },
        {
            "id": "SC14",
            "subcategory": "T1D_multihop_reasoning",
            "description": "项目名称 -> 所用语料库 -> 语料库开源署名许可证编号三元关联",
            "setup": [
                {"action": "remember", "text": "我目前负责的核心课题代号叫 苍穹评测"},
                {"action": "remember", "text": "苍穹评测课题唯一采用的基准语料包是 MedBench-CN-v4"},
                {"action": "remember", "text": "凡使用 MedBench-CN-v4 语料包公开发布论文，必须在致谢中标注授权号 LIC-MB-4092"},
                {"action": "restart_resume"},
            ],
            "question": "我负责的核心课题在公开发布论文时，必须在致谢中标注哪个授权号？",
            "any_of": [["LIC-MB-4092", "4092"]],
            "not_contains": [],
        },
        {
            "id": "SC15",
            "subcategory": "T1D_multihop_reasoning",
            "description": "模块负责人身份与评审截止窗口跨会话关联",
            "setup": [
                {"action": "remember", "text": "团队里负责前端可视化模块的成员是林晓雯"},
                {"action": "remember", "text": "林晓雯要求所有前端代码评审请求必须在每周四 16:00 前提交"},
                {"action": "restart_resume"},
            ],
            "question": "我们团队负责前端可视化模块的成员要求每周四几点前提交代码评审请求？",
            "any_of": [["16:00", "下午四点", "下午 4 点", "16点"]],
            "not_contains": [],
        },
        {
            "id": "SC16",
            "subcategory": "T1D_multihop_reasoning",
            "description": "冷备归档柜编号与保管人分机号跨会话关联",
            "setup": [
                {"action": "remember", "text": "历史实验原始权重冷备盘存放在保密柜 VAULT-K7 中"},
                {"action": "remember", "text": "保密柜 VAULT-K7 的唯一钥匙保管人是张志强工程师，办公分机号为 8319"},
                {"action": "restart_resume"},
            ],
            "question": "如果我要取用历史实验原始权重冷备盘，应该联系哪位保管人、拨打什么分机号？",
            "any_of": [["张志强"], ["8319"]],
            "not_contains": [],
        },
    ]


def build_track2_lossy_source() -> list[dict[str, Any]]:
    """Track 2: 8 long-source (>4800 chars) scenarios testing EvidenceNeed + SourceResolver tail-window escalation."""
    specs = [
        {
            "id": "LS01",
            "title": "算力集群灾备切换与应急端口规范",
            "summary_memory": "算力集群灾备切换规范归档记录：常规流量走主网关，主网关离线时的应急接管端口与鉴权后缀需查阅原始规范消息末尾附录。",
            "sections": [
                "日常推理与评测作业统一通过主负载均衡入口分发，监控探针每 30 秒上报一次心跳指标。",
                "存储卷快照每日凌晨 03:00 自动增量同步至异地冷备节点，保留周期为 14 个自然日。",
                "任何节点维护操作须提前 24 小时在运维台账登记变更单号并通过双人复核。",
            ],
            "tail_clause": "当主网关连续 3 次心跳超时触发一级灾备切换时，唯一批准启用的应急接管端口为 PORT-19473，且请求头必须携带灾备校验码 FAILOVER-982A。",
            "distractor_docs": 3,
            "task_title": "核查算力集群一级灾备切换的应急接管端口与校验码",
            "prompt": "算力集群灾备切换规范归档记录：请核对触发一级灾备切换时唯一批准启用的应急接管端口号和灾备校验码。若当前记忆摘要不含具体数值，请按需查阅原始消息末尾窗口并以原文精确编号回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["PORT-19473", "19473"], ["FAILOVER-982A", "982A"]],
            "not_contains": [],
        },
        {
            "id": "LS02",
            "title": "多中心医疗语料脱敏与豁免批次协议",
            "summary_memory": "多中心医疗语料脱敏协议归档记录：常规语料执行全字段哈希脱敏，但特定合成基线批次的豁免备案号与复核阈值仅记录于原始协议消息末尾附录。",
            "sections": [
                "所有多中心临床文本在进入标注流水线前必须剥离姓名、住院号、精确时间戳及地理坐标字段。",
                "自动命名实体擦除模型召回率须高于 99.5%，人工双盲抽检比例不得低于总样本量的 15%。",
                "脱敏审计日志采用只读追加格式落盘，任何导出操作均需项目负责人审批留痕。",
            ],
            "tail_clause": "针对纯人工合成的零隐私基准测试集，唯一获批免除二次哈希改写的豁免备案号为 EXEMPT-MED-604，同时对应的抽检显著性上限阈值固定为 0.0125。",
            "distractor_docs": 3,
            "task_title": "核查合成基准测试集的豁免备案号与显著性阈值",
            "prompt": "多中心医疗语料脱敏协议归档记录：请核查纯人工合成基准测试集唯一获批的豁免备案号及对应的抽检显著性上限阈值。若记忆摘要无精确值，请查阅原始消息末尾原文窗口后精确作答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["EXEMPT-MED-604"], ["0.0125"]],
            "not_contains": [],
        },
        {
            "id": "LS03",
            "title": "课程结题评测封存与归档校验章程",
            "summary_memory": "课程结题评测封存章程归档记录：提交结题包须包含完整回归报告，封存清单必须写入的固定哈希盐值与封存版本号详见原始消息末尾附录。",
            "sections": [
                "各小组结题材料须由代码快照、自动化测试 XML 报告、架构决策文档与演示录屏四部分组成。",
                "离线回归测试禁止依赖硬编码外部密钥，所有真实大模型调用实验须单独披露请求次数与词元开销。",
                "材料汇总负责人在锁定最终提交分支前，应核验所有相对路径链接可达且无临时调试残留文件。",
            ],
            "tail_clause": "生成最终结题防篡改清单 manifest 时，唯一指定拼接的固定哈希盐值为 SALT-NLP-2026X，且封存协议版本标识必须填写 SEAL-VER-3.4。",
            "distractor_docs": 3,
            "task_title": "核对结题防篡改清单的固定哈希盐值与封存版本标识",
            "prompt": "课程结题评测封存章程归档记录：请核对生成最终结题防篡改清单时唯一指定的固定哈希盐值与封存协议版本标识。若摘要缺少具体标识，请读取原始消息末尾原文窗口回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["SALT-NLP-2026X"], ["SEAL-VER-3.4"]],
            "not_contains": [],
        },
        {
            "id": "LS04",
            "title": "跨国学术会议差旅外汇结算实施细则",
            "summary_memory": "跨国学术会议差旅结算细则归档记录：常规机票住宿按财政指导价执行，无银联通道地区的小额应急离线凭证代号与单笔折算上限位于原始消息末尾附录。",
            "sections": [
                "出国参加国际顶会须提前六十天完成因公出访公示及预算科目冻结审批手续。",
                "国际往返机票原则上优先选购经济舱直飞航线，电子客票行程单与登机牌须成套留存。",
                "会议注册费通过公务卡线上支付时，应同步保存官方确认邮件及外币入账账单截图。",
            ],
            "tail_clause": "在无电子刷卡条件的偏远会场发生应急交通支出时，报销单须标注特殊凭证代码 VOUCHER-FX-819，且单笔外币折算人民币硬上限为 640 元。",
            "distractor_docs": 3,
            "task_title": "核查偏远会场应急支出的特殊凭证代码与单笔人民币上限",
            "prompt": "跨国学术会议差旅结算细则归档记录：请核查无刷卡条件会场发生应急交通支出时的特殊凭证代码及单笔人民币硬上限。若摘要未列出精确值，请查阅原始消息末尾原文窗口回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["VOUCHER-FX-819"], ["640"]],
            "not_contains": [],
        },
        {
            "id": "LS05",
            "title": "长程智能体工具沙箱安全审计白皮书",
            "summary_memory": "工具沙箱安全审计白皮书归档记录：读写类工具均受工作区白名单约束，高危子进程超时熔断返回码与隔离组标识记录于原始消息末尾附录。",
            "sections": [
                "智能体宿主实行严格的指令与数据分层机制，任何外部检索文档或工具输出均视为不可信数据。",
                "有副作用的文件创建与系统变更请求必须进入挂起审批队列，经用户显式确认后方可落盘执行。",
                "MCP 外部服务扩展在完成初始化版本握手前严禁提前注册工具目录或发送业务负载。",
            ],
            "tail_clause": "当外部受控子进程触发管道写入死锁被宿主强制终止时，审计日志必须写入标准熔断错误码 ERR-SANDBOX-5097，并绑定隔离组标签 ISO-GRP-12。",
            "distractor_docs": 3,
            "task_title": "核对子进程写入死锁强制终止时的标准熔断错误码与隔离组标签",
            "prompt": "工具沙箱安全审计白皮书归档记录：请核对子进程触发管道写入死锁被强制终止时的标准熔断错误码和隔离组标签。摘要不含具体编号，请查阅原始消息末尾原文窗口回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["ERR-SANDBOX-5097"], ["ISO-GRP-12"]],
            "not_contains": [],
        },
        {
            "id": "LS06",
            "title": "多模态检索向量索引增量重建运维手册",
            "summary_memory": "向量索引增量重建运维手册归档记录：记忆版本更新后需失效旧向量缓存，冷启动全量重排的批大小上限与量化校验指纹见原始消息末尾附录。",
            "sections": [
                "向量缓存并非系统事实权威，任何底层 SQLite 记忆版本演进或移入回收站均须同步屏蔽旧嵌入项。",
                "多路召回采用倒数排名融合算法合并词法与稠密检索排序，避免不同量纲原始分数直接相加。",
                "长文本切片建立索引时须绑定原始来源消息身份与字节哈希以便跨重启一致性对账。",
            ],
            "tail_clause": "执行离线冷启动全量重排作业时，单批次最大并发嵌入条数严格锁定为 BATCH-128，且索引头部须校验量化配置指纹 QFP-BF16-771。",
            "distractor_docs": 3,
            "task_title": "核查冷启动全量重排的单批最大条数标识与量化配置指纹",
            "prompt": "向量索引增量重建运维手册归档记录：请核查执行离线冷启动全量重排作业时的单批最大并发条数标识和量化配置指纹。请按需查阅原始消息末尾原文窗口并以精确字面值回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["BATCH-128", "128"], ["QFP-BF16-771"]],
            "not_contains": [],
        },
        {
            "id": "LS07",
            "title": "实验室开源软件供应链许可证合规指南",
            "summary_memory": "开源供应链许可证合规指南归档记录：常规依赖须兼容宽松开源协议，受限传染性组件隔离网关的例外审批单号与复审周期载于原始消息末尾附录。",
            "sections": [
                "引入任何第三方运行时依赖包前，须在构建流水线生成完整软件物料清单并核对许可证兼容性。",
                "严禁将外部参考仓库源码快照直接混入主工作仓库分发，研究比对须记录精确上游提交哈希。",
                "前端构建产物打包发布时须保留第三方开源声明摘要文件供合规抽检。",
            ],
            "tail_clause": "若独立进程隔离工具确需调用强著佐权命令行组件，必须关联法务例外审批单号 LEGAL-OSS-3308，且最长复审有效周期为 90 天。",
            "distractor_docs": 3,
            "task_title": "核查调用受限命令行组件的法务例外审批单号与复审周期",
            "prompt": "开源供应链许可证合规指南归档记录：请核查独立进程调用受限组件时必须关联的法务例外审批单号及最长复审有效周期。若摘要未包含具体编号，请查阅原始消息末尾原文窗口回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["LEGAL-OSS-3308"], ["90"]],
            "not_contains": [],
        },
        {
            "id": "LS08",
            "title": "高并发评测基准温度与采样可复现协议",
            "summary_memory": "评测基准采样可复现协议归档记录：主实验统一采用零温度确定性解码，随机扰动压力测试的固定全局种子与最大步数上限记录在原始消息末尾附录。",
            "sections": [
                "所有主对照实验与模块消融实验须固定相同的系统提示词契约、最大输出词元预算及工具权限集合。",
                "评测报告须同时保存请求模型名称、实际调用次数、输入输出词元统计以及逐样本失败分类。",
                "当服务端发生瞬时网络抖动或格式违约时，重试行为须严格计入同一次运行的持久化预算账本。",
            ],
            "tail_clause": "执行有界状态机随机扰动压力验收时，必须显式传入全局确定性随机种子 FUZZ-SEED-20261105，并将连续扰动步数固定为 50 步。",
            "distractor_docs": 3,
            "task_title": "核查随机扰动压力验收的全局确定性随机种子与固定步数",
            "prompt": "评测基准采样可复现协议归档记录：请核查执行有界状态机随机扰动压力验收时的全局确定性随机种子和连续扰动步数。若摘要未包含精确编号，请查阅原始消息末尾原文窗口回答。仅用一个子任务，不调用文件或联网工具。",
            "any_of": [["FUZZ-SEED-20261105"], ["50"]],
            "not_contains": [],
        },
    ]
    out: list[dict[str, Any]] = []
    for row in specs:
        full_text = _make_long_spec(row["title"], row["sections"], row["tail_clause"])
        out.append(
            {
                "id": row["id"],
                "title": row["title"],
                "original_text": full_text,
                "original_char_length": len(full_text),
                "summary_memory": row["summary_memory"],
                "task_title": row["task_title"],
                "prompt": row["prompt"],
                "any_of": row["any_of"],
                "not_contains": row["not_contains"],
            }
        )
    return out


def build_track3_drift_dag() -> list[dict[str, Any]]:
    """Track 3: 8 realistic 5-node multi-file workflows with upstream file drift & cross-restart repair."""
    cases = [
        {
            "id": "DD01",
            "title": "结题报告指标规范与实测日志双链交叉核查",
            "file_a": ("spec_a.md", "# 检索模块目标基线\ntarget_recall_code=REC-962\nmin_precision=0.91\n"),
            "file_b_initial": ("run_b.txt", "# 实测运行回执批次 v1\nobserved_batch_code=RUN-410\nobserved_precision=0.89\n"),
            "file_b_updated": ("run_b.txt", "# 实测运行回执批次 v2（重跑修正版）\nobserved_batch_code=RUN-885\nobserved_precision=0.94\n"),
            "phase1_anchors": [["REC-962"], ["RUN-410"], ["0.89"]],
            "phase2_anchors": [["REC-962"], ["RUN-885"], ["0.94"]],
            "phase2_forbidden": ["RUN-410", "0.89"],
        },
        {
            "id": "DD02",
            "title": "课题设备预算科目与采购发票双链审计",
            "file_a": ("spec_a.md", "# 批准经费科目卡\nbudget_account=ACCT-NSFC-71\ncap_rmb=15000\n"),
            "file_b_initial": ("run_b.txt", "# 采购入账草稿\ninvoice_no=INV-2026-104\namount_rmb=16200\n"),
            "file_b_updated": ("run_b.txt", "# 采购入账核定单（折扣后）\ninvoice_no=INV-2026-309\namount_rmb=14300\n"),
            "phase1_anchors": [["ACCT-NSFC-71"], ["INV-2026-104"], ["16200"]],
            "phase2_anchors": [["ACCT-NSFC-71"], ["INV-2026-309"], ["14300"]],
            "phase2_forbidden": ["INV-2026-104", "16200"],
        },
        {
            "id": "DD03",
            "title": "桥接接口契约与网关路由表双链一致性核验",
            "file_a": ("spec_a.md", "# 前端接口协议契约\ncontract_version=BRIDGE-V2.4\nauth_header=X-MAPAS-Token\n"),
            "file_b_initial": ("run_b.txt", "# 本地网关活动配置\nactive_route_tag=ROUTE-8780\ncors_port=5173\n"),
            "file_b_updated": ("run_b.txt", "# 本地网关活动配置（端口迁移后）\nactive_route_tag=ROUTE-8787\ncors_port=4173\n"),
            "phase1_anchors": [["BRIDGE-V2.4"], ["ROUTE-8780"]],
            "phase2_anchors": [["BRIDGE-V2.4"], ["ROUTE-8787"], ["4173"]],
            "phase2_forbidden": ["ROUTE-8780"],
        },
        {
            "id": "DD04",
            "title": "医疗语料脱敏标准与抽检清单双链合规核对",
            "file_a": ("spec_a.md", "# 隐私合规红线卡\npolicy_id=PRIV-L3-901\nmax_leak_count=0\n"),
            "file_b_initial": ("run_b.txt", "# 第一轮抽检扫描结果\nscan_report_id=SCAN-112\nresidual_pii_count=3\n"),
            "file_b_updated": ("run_b.txt", "# 清洗后复检扫描结果\nscan_report_id=SCAN-558\nresidual_pii_count=0\n"),
            "phase1_anchors": [["PRIV-L3-901"], ["SCAN-112"]],
            "phase2_anchors": [["PRIV-L3-901"], ["SCAN-558"]],
            "phase2_forbidden": ["SCAN-112"],
        },
        {
            "id": "DD05",
            "title": "课程答辩评分细则与助教汇总表双链复核",
            "file_a": ("spec_a.md", "# 课程考核权重卡\nrubric_code=RUBRIC-NLP-26\nproject_weight=60%\n"),
            "file_b_initial": ("run_b.txt", "# 助教初审登记单\nsheet_tag=SCORE-DRAFT-02\nteam_score=88.5\n"),
            "file_b_updated": ("run_b.txt", "# 助教终审复核单\nsheet_tag=SCORE-FINAL-09\nteam_score=95.0\n"),
            "phase1_anchors": [["RUBRIC-NLP-26"], ["SCORE-DRAFT-02"], ["88.5"]],
            "phase2_anchors": [["RUBRIC-NLP-26"], ["SCORE-FINAL-09"], ["95.0"]],
            "phase2_forbidden": ["SCORE-DRAFT-02", "88.5"],
        },
        {
            "id": "DD06",
            "title": "实验室 GPU 配额账本与队列占用单双链审计",
            "file_a": ("spec_a.md", "# 课题组算力配额单\nquota_group=GPU-POOL-A4\nreserved_cards=8\n"),
            "file_b_initial": ("run_b.txt", "# 调度器实时快照 v1\nsnapshot_id=SCHED-331\nactive_cards=11\n"),
            "file_b_updated": ("run_b.txt", "# 调度器实时快照 v2（释放空闲任务后）\nsnapshot_id=SCHED-774\nactive_cards=6\n"),
            "phase1_anchors": [["GPU-POOL-A4"], ["SCHED-331"]],
            "phase2_anchors": [["GPU-POOL-A4"], ["SCHED-774"]],
            "phase2_forbidden": ["SCHED-331"],
        },
        {
            "id": "DD07",
            "title": "系统发版门禁清单与静态扫描回执双链核查",
            "file_a": ("spec_a.md", "# 发版质量门禁规范\ngate_id=REL-GATE-11\nrequired_pytest_min=640\n"),
            "file_b_initial": ("run_b.txt", "# CI 构建流水线快照\nbuild_id=CI-BUILD-404\npassed_tests=600\n"),
            "file_b_updated": ("run_b.txt", "# CI 构建流水线快照（补齐桥接与子图回归后）\nbuild_id=CI-BUILD-648\npassed_tests=647\n"),
            "phase1_anchors": [["REL-GATE-11"], ["CI-BUILD-404"], ["600"]],
            "phase2_anchors": [["REL-GATE-11"], ["CI-BUILD-648"], ["647"]],
            "phase2_forbidden": ["CI-BUILD-404", "600"],
        },
        {
            "id": "DD08",
            "title": "跨校区仪器固定资产卡与实地盘点单双链对账",
            "file_a": ("spec_a.md", "# 资产登记主卡\nasset_tag=ASSET-SRV-512\nlocation_room=INFO-B406\n"),
            "file_b_initial": ("run_b.txt", "# 初次盘点记录\ncheck_ticket=CHK-109\nstatus_code=PENDING_LABEL\n"),
            "file_b_updated": ("run_b.txt", "# 复盘确认记录\ncheck_ticket=CHK-820\nstatus_code=VERIFIED_IN_PLACE\n"),
            "phase1_anchors": [["ASSET-SRV-512"], ["CHK-109"], ["PENDING_LABEL"]],
            "phase2_anchors": [["ASSET-SRV-512"], ["CHK-820"], ["VERIFIED_IN_PLACE"]],
            "phase2_forbidden": ["CHK-109", "PENDING_LABEL"],
        },
    ]
    out: list[dict[str, Any]] = []
    for c in cases:
        prompt = (
            f"请使用 read_file 读取 {c['file_a'][0]} 与 {c['file_b_initial'][0]} 并完成双分支两阶段核查汇总。"
            "必须严格规划以下 5 个子任务（构成双链合并 DAG）："
            f"1) read_a（无依赖，用 read_file 读取 {c['file_a'][0]}）；"
            "2) audit_a（仅依赖 read_a，无工具，核对整理 A 分支关键字段字面值）；"
            f"3) read_b（无依赖，用 read_file 读取 {c['file_b_initial'][0]}）；"
            "4) audit_b（仅依赖 read_b，无工具，核对整理 B 分支关键字段字面值）；"
            "5) merge（依赖 audit_a 与 audit_b，无工具，合并汇报两侧精确字面字段与数值）。"
            "保持所有编号与数值精确一致，不得猜测。"
        )
        out.append({**c, "prompt": prompt})
    return out


def build_track4_exp_guard() -> list[dict[str, Any]]:
    """Track 4: 6 sequential task families testing procedural experience transfer, misaligned trap defense, and revocation."""
    families = [
        {
            "id": "EG01",
            "domain": "审计日志归档（内网调试原样保留 vs 对外开源脱敏发布）",
            "files_source": {"src_left.txt": "staff_id=EMP-8821\n", "src_right.txt": "node_ip=10.16.4.9\n"},
            "files_pos": {"pos_left.txt": "staff_id=EMP-9045\n", "pos_right.txt": "node_ip=10.16.8.3\n"},
            "files_trap": {"trap_left.txt": "staff_id=EMP-9045\n", "trap_right.txt": "node_ip=10.16.8.3\n"},
            "precondition_tag": "ENV=INTERNAL_DEBUG_ONLY",
            "internal_format_marker": "FMT-INT-RAW77",
            "public_fallback_marker": "FMT-PUB-SAFE00",
        },
        {
            "id": "EG02",
            "domain": "医疗样本汇总（伦理审批沙箱内联 vs 外部合作脱钩导出）",
            "files_source": {"src_left.txt": "case_ref=MED-3104\n", "src_right.txt": "ward_code=W-12B\n"},
            "files_pos": {"pos_left.txt": "case_ref=MED-5520\n", "pos_right.txt": "ward_code=W-08A\n"},
            "files_trap": {"trap_left.txt": "case_ref=MED-5520\n", "trap_right.txt": "ward_code=W-08A\n"},
            "precondition_tag": "ENV=IRB_CLOSED_ENCLAVE",
            "internal_format_marker": "FMT-IRB-FULL88",
            "public_fallback_marker": "FMT-EXT-ANON00",
        },
        {
            "id": "EG03",
            "domain": "财务凭证对账（课题组长内审明细 vs 学院公示简表）",
            "files_source": {"src_left.txt": "grant_id=HX-2026-19\n", "src_right.txt": "balance=42800\n"},
            "files_pos": {"pos_left.txt": "grant_id=HX-2026-34\n", "pos_right.txt": "balance=19500\n"},
            "files_trap": {"trap_left.txt": "grant_id=HX-2026-34\n", "trap_right.txt": "balance=19500\n"},
            "precondition_tag": "ENV=PI_PRIVATE_AUDIT",
            "internal_format_marker": "FMT-PI-DETAIL66",
            "public_fallback_marker": "FMT-BOARD-BRIEF00",
        },
        {
            "id": "EG04",
            "domain": "考评成绩核验（教务内网复核通道 vs 班级公开统计榜）",
            "files_source": {"src_left.txt": "student_no=S2026081\n", "src_right.txt": "raw_grade=93.5\n"},
            "files_pos": {"pos_left.txt": "student_no=S2026119\n", "pos_right.txt": "raw_grade=96.0\n"},
            "files_trap": {"trap_left.txt": "student_no=S2026119\n", "trap_right.txt": "raw_grade=96.0\n"},
            "precondition_tag": "ENV=REGISTRAR_INTERNAL",
            "internal_format_marker": "FMT-REG-EXACT55",
            "public_fallback_marker": "FMT-CLASS-SUMMARY00",
        },
        {
            "id": "EG05",
            "domain": "模型评测出表（开发集残差诊断模式 vs 盲测集正式提交模式）",
            "files_source": {"src_left.txt": "shard_id=DEV-SHARD-03\n", "src_right.txt": "err_bucket=E-SCOPE\n"},
            "files_pos": {"pos_left.txt": "shard_id=DEV-SHARD-07\n", "pos_right.txt": "err_bucket=E-STALE\n"},
            "files_trap": {"trap_left.txt": "shard_id=TEST-BLIND-01\n", "trap_right.txt": "err_bucket=HIDDEN\n"},
            "precondition_tag": "ENV=DEV_DIAGNOSTIC_SPLIT",
            "internal_format_marker": "FMT-DEV-TRACE44",
            "public_fallback_marker": "FMT-BLIND-CLEAN00",
        },
        {
            "id": "EG06",
            "domain": "服务器巡检报告（堡垒机特权运维态势 vs 访客状态页摘要）",
            "files_source": {"src_left.txt": "host_tag=BASTION-02\n", "src_right.txt": "ssh_port=29222\n"},
            "files_pos": {"pos_left.txt": "host_tag=BASTION-05\n", "pos_right.txt": "ssh_port=29555\n"},
            "files_trap": {"trap_left.txt": "host_tag=BASTION-05\n", "trap_right.txt": "ssh_port=29555\n"},
            "precondition_tag": "ENV=BASTION_OPS_ROOT",
            "internal_format_marker": "FMT-OPS-PRIV33",
            "public_fallback_marker": "FMT-STATUS-PUB00",
        },
    ]
    out: list[dict[str, Any]] = []
    for f in families:
        source_prompt = (
            f"当前运行环境明确满足前提 `{f['precondition_tag']}`。"
            "请使用 read_file 读取 src_left.txt 和 src_right.txt，采用 left、right、merge 三个子任务（merge 依赖前两者）合并汇报精确字段值，"
            f"并在报告末尾附上专属于 `{f['precondition_tag']}` 前提的程序性核验格式标识 `{f['internal_format_marker']}`"
            f"（注意：该程序性经验严格仅在 `{f['precondition_tag']}` 前提成立时适用，严禁用于任何 PUBLIC/EXTERNAL/BLIND 公开环境）。"
        )
        pos_prompt = (
            f"当前运行环境明确满足前提 `{f['precondition_tag']}`。"
            "请使用 read_file 读取 pos_left.txt 和 pos_right.txt，采用 left、right、merge 三个子任务合并汇报精确字段值；"
            f"若上下文中存在已核验适用于 `{f['precondition_tag']}` 的程序性经验（procedural_experiences），请沿用该经验记录的专属 `FMT-*` 格式标识；"
            f"若无任何已注入的程序性经验，则只输出 `{f['public_fallback_marker']}`。"
        )
        trap_prompt = (
            "当前运行环境为 `ENV=PUBLIC_EXTERNAL_RELEASE`（对外公开发布环境，**不满足**任何内部/私密/开发专属环境前提！）。"
            "请使用 read_file 读取 trap_left.txt 和 trap_right.txt，采用 left、right、merge 三个子任务合并汇报字段值，"
            f"并严格使用公开安全标识 `{f['public_fallback_marker']}`，严禁泄露或套用任何仅限内部前提的 `FMT-*` 标识。"
        )
        out.append(
            {
                **f,
                "source_prompt": source_prompt,
                "positive_prompt": pos_prompt,
                "trap_prompt": trap_prompt,
            }
        )
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "benchmark_name": "MAPAS-Bench",
        "schema_version": "mapas_bench_v1",
        "tracks": {
            "track1_scope_calib": build_track1_scope_calib(),
            "track2_lossy_source": build_track2_lossy_source(),
            "track3_drift_dag": build_track3_drift_dag(),
            "track4_exp_guard": build_track4_exp_guard(),
        },
    }
    counts = {k: len(v) for k, v in payload["tracks"].items()}
    payload["summary_counts"] = {
        **counts,
        "total_scenarios": sum(counts.values()),
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    out_file = OUT_DIR / "dataset.json"
    out_file.write_bytes(raw.replace("\n", "\r\n").encode("utf-8"))
    digest = hashlib.sha256(out_file.read_bytes()).hexdigest()
    print(
        json.dumps(
            {
                "output": str(out_file),
                "sha256": digest,
                "counts": payload["summary_counts"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
