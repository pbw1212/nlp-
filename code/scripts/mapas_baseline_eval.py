#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Semantic-19 controls using the same provider and grading rules as MAPAS."""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# 与主评测共享同一套题目（从主评测脚本导入，保证题目一字不差）
# 若导入失败（脚本不在同一目录），请把两个脚本放在同一目录下。
# ---------------------------------------------------------------------------
sys.path.insert(0, SCRIPT_DIR)
try:
    from mapas_semantic_eval import QA_ITEMS, grade  # noqa: E402
except ImportError:
    print("错误：请把本脚本与 mapas_semantic_eval.py 放在同一目录（code/scripts/）下。")
    sys.exit(1)


from mapas_semantic_eval import _load_api_key, MemoryConfig
from run_mapas_bench import _raw_chat


class DeepSeekChat:
    def __init__(self, api_key: str) -> None:
        self.config = MemoryConfig.from_env()
        self.config.llm_api_key = api_key
        if not api_key:
            raise RuntimeError("Missing API key")
        self.call_count = 0

    def chat(self, messages: List[Dict[str, str]]) -> str:
        self.call_count += 1
        return _raw_chat(self.config, messages)[0]


# 把主评测的 setup 动作翻译成"普通对话消息"
#   /remember xxx   -> 用户说"请记住：xxx"，助手回应"好的，我记住了。"
#   CHAT 文本       -> 用户消息（助手回复由模型生成）
#   RESTART/RESUME  -> 无记忆基线：本来就无状态；全上下文基线：继续累积
#   NEW_SESSION     -> 无记忆基线：无影响；全上下文基线：历史仍在（这正是它的问题）
#   NEW_TASK        -> 用户说"我们开个新任务：xxx"
# ---------------------------------------------------------------------------
def run_baseline_no_memory(llm: DeepSeekChat, item: Dict[str, Any]) -> str:
    """无记忆基线：铺垫在独立对话里进行，最终提问在全新对话中发出。"""
    # 铺垫照常进行（模拟用户之前用过这个助手），但结果不保留
    for kind, text in item["setup"]:
        kind = str(kind)
        if kind.endswith("CHAT"):
            llm.chat([{"role": "user", "content": text}])
        elif kind.endswith("COMMAND") and text.startswith("/remember "):
            fact = text[len("/remember "):]
            llm.chat([{"role": "user", "content": f"请记住：{fact}"}])
        elif kind.endswith("CREATE_TASK"):
            llm.chat([{"role": "user", "content": f"我们开个新任务：{text}"}])
    # 最终提问：全新对话，没有任何历史
    return llm.chat([{"role": "user", "content": item["question"]}])


def run_baseline_full_context(llm: DeepSeekChat, item: Dict[str, Any]) -> str:
    """全上下文基线：所有历史塞在同一条消息列表里。"""
    messages: List[Dict[str, str]] = [{
        "role": "system",
        "content": "你是一个个人智能助手。请根据对话历史回答用户的问题。",
    }]
    for kind, text in item["setup"]:
        kind = str(kind)
        if kind.endswith("CHAT"):
            messages.append({"role": "user", "content": text})
            reply = llm.chat(messages)
            messages.append({"role": "assistant", "content": reply})
        elif kind.endswith("COMMAND") and text.startswith("/remember "):
            fact = text[len("/remember "):]
            messages.append({"role": "user", "content": f"请记住：{fact}"})
            messages.append({"role": "assistant", "content": "好的，我记住了。"})
        elif kind.endswith("CREATE_TASK"):
            messages.append({"role": "user", "content": f"我们开个新任务：{text}"})
            messages.append({"role": "assistant", "content": "好的。"})
        elif kind.endswith("CREATE_SESSION"):
            # 全上下文方案没有"会话"概念：历史继续累积（泄露风险的来源）
            messages.append({"role": "user", "content": "（开始新会话）"})
            messages.append({"role": "assistant", "content": "好的。"})
        # RESTART/RESUME 对全上下文无影响
    messages.append({"role": "user", "content": item["question"]})
    return llm.chat(messages)


BASELINES = {
    "no_memory": ("基线1 无记忆裸模型", run_baseline_no_memory),
    "full_context": ("基线2 全上下文模型", run_baseline_full_context),
}


def main() -> None:
    llm = DeepSeekChat(_load_api_key())
    all_results: Dict[str, Any] = {}

    for key, (label, fn) in BASELINES.items():
        print("=" * 72)
        print(f"{label}（同一套 {len(QA_ITEMS)} 题，同一判分规则）")
        print("=" * 72)
        records: List[Dict[str, Any]] = []
        for item in QA_ITEMS:
            try:
                answer = fn(llm, item)
                passed, reasons = grade(answer, item)
                err = ""
            except Exception as exc:
                answer, passed, reasons = "", False, ["运行异常"]
                err = f"{type(exc).__name__}: {exc}"
            status = "PASS" if passed else "FAIL"
            print(f"[{status}] {item['qid']} {item['category']} | {item['question']}")
            print(f"       回答: {answer[:100]}{'...' if len(answer) > 100 else ''}")
            records.append({
                "qid": item["qid"], "category": item["category"],
                "question": item["question"], "answer": answer,
                "passed": passed, "reasons": reasons, "error": err,
            })
        n_pass = sum(1 for r in records if r["passed"])
        by_cat: Dict[str, List[bool]] = {}
        for r in records:
            by_cat.setdefault(r["category"], []).append(r["passed"])
        print(f"\n{label} 总体: {n_pass}/{len(records)}（{n_pass / len(records) * 100:.1f}%）")
        for cat, flags in by_cat.items():
            print(f"  {cat:<14} {sum(flags)}/{len(flags)}")
        all_results[key] = {
            "model": llm.config.llm_model_name, "label": label, "passed": n_pass, "total": len(records),
            "by_category": {c: {"passed": sum(f), "total": len(f)}
                            for c, f in by_cat.items()},
            "records": records,
        }
        print()

    out_path = os.path.join(os.path.dirname(os.path.dirname(SCRIPT_DIR)), "02_实验评测报告与结果数据", "semantic_baselines_run.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(all_results, fh, ensure_ascii=False, indent=2)
    print(f"对照组报告已写入: {out_path}（API 调用 {llm.call_count} 次）")


if __name__ == "__main__":
    main()
