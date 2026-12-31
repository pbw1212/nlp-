"""Unit tests for generalized verified-ancestor subgraph repair, calibrated uncertainty forwarding, and ablation switches."""

from __future__ import annotations

import json
import sqlite3
from types import SimpleNamespace

import pytest

from src.memory.agent.models import AgentResultStatus, ReasonerInput
from src.memory.agent.prompt_composer import PromptComposer
from src.memory.app.console import PersonalAgentApp
from src.memory.collaboration.models import CollaborationPolicy, canonical, digest
from src.memory.collaboration.repository import CoordinationConflict
from src.memory.core.config import MemoryConfig
from src.memory.core.schema import (
    Granularity,
    MemoryType,
    ProvenanceAuthority,
    SemanticMetadata,
)
from src.memory.retrieval.applicability import ApplicabilityEngine
from src.memory.retrieval.applicability_models import (
    ApplicabilityContext,
    ApplicabilityDimension,
    ApplicabilityStatus,
    CandidateScopeRule,
    CandidateScopeState,
    ContextKnowledgeState,
    ContextValue,
    MemoryApplicabilityProfile,
)
from src.memory.retrieval.evidence import (
    ApplicabilityPolicyMode,
    DeterministicEvidencePipeline,
    EvidencePipelineConfig,
)
from src.memory.retrieval.recall import MemoryRecallEngine
from src.memory.storage.sqlite_manager import SQLiteMemoryManager
from test_collaboration import CollaborationProvider


class FiveNodeSubgraphProvider(CollaborationProvider):
    """5-node two-branch DAG: doc_a -> audit_a, doc_b -> audit_b, merge(audit_a, audit_b)."""

    def __init__(self) -> None:
        super().__init__()
        self.executed_subgoals: list[str] = []
        self.read_files: list[str] = []
        self.merge_supports: list[dict] = []

    def generate_json(self, system_prompt, user_prompt, **kwargs):
        schema = kwargs.get("schema_name")
        if schema == "collaboration_planner_v1":
            self.names.append(schema)
            return {
                "schema_version": 1,
                "subtasks": [
                    {
                        "key": "doc_a",
                        "objective": "Read a.txt",
                        "dependencies": [],
                        "tool_names": ["read_file"],
                        "completion_criteria": "Native file content from a.txt",
                    },
                    {
                        "key": "audit_a",
                        "objective": "Audit a.txt value",
                        "dependencies": ["doc_a"],
                        "tool_names": [],
                        "completion_criteria": "Verified normalized value from doc_a",
                    },
                    {
                        "key": "doc_b",
                        "objective": "Read b.txt",
                        "dependencies": [],
                        "tool_names": ["read_file"],
                        "completion_criteria": "Native file content from b.txt",
                    },
                    {
                        "key": "audit_b",
                        "objective": "Audit b.txt value",
                        "dependencies": ["doc_b"],
                        "tool_names": [],
                        "completion_criteria": "Verified normalized value from doc_b",
                    },
                    {
                        "key": "merge",
                        "objective": "Combine audited values",
                        "dependencies": ["audit_a", "audit_b"],
                        "tool_names": [],
                        "completion_criteria": "Exact merged report",
                    },
                ],
            }
        if schema == "agent_action":
            self.names.append(schema)
            self.executor_calls += 1
            request = user_prompt.rsplit("### CURRENT USER REQUEST\n", 1)[1]
            data = json.loads(request.split("\n", 1)[1])
            key = data["subgoal"]["key"]
            self.executed_subgoals.append(key)
            if key in {"doc_a", "doc_b"} and "### CURRENT RUN TOOL OBSERVATIONS" not in user_prompt:
                fname = "a.txt" if key == "doc_a" else "b.txt"
                self.read_files.append(fname)
                return {
                    "action_kind": "TOOL_CALL",
                    "content": None,
                    "tool_name": "read_file",
                    "tool_arguments": json.dumps({"filename": fname}),
                }
            if key in {"audit_a", "audit_b"}:
                dep_key = "doc_a" if key == "audit_a" else "doc_b"
                ans = data["verified_dependencies"][dep_key]["answer"]
                return {
                    "action_kind": "FINAL_RESPONSE",
                    "content": f"audited({ans})",
                    "tool_name": None,
                    "tool_arguments": None,
                }
            if key == "merge":
                ans_a = data["verified_dependencies"]["audit_a"]["answer"]
                ans_b = data["verified_dependencies"]["audit_b"]["answer"]
                return {
                    "action_kind": "FINAL_RESPONSE",
                    "content": f"{ans_a} + {ans_b}",
                    "tool_name": None,
                    "tool_arguments": None,
                }
            return {
                "action_kind": "FINAL_RESPONSE",
                "content": "read_ok",
                "tool_name": None,
                "tool_arguments": None,
            }
        if schema == "collaboration_verifier_v1":
            self.names.append(schema)
            data = json.loads(user_prompt)
            if data.get("verification_scope") == "whole_user_goal":
                receipts = data.get("supporting_evidence", {}).get("receipts", [])
                refs = [row["evidence_id"] for row in receipts] + [
                    row["artifact_id"] for row in data["verified_subtasks"].values()
                ]
                return {
                    "schema_version": 1,
                    "verdict": "PASS" if len(receipts) == 2 else "BLOCKED",
                    "evidence_ids": refs,
                    "answer": data["verified_subtasks"]["merge"]["answer"],
                    "reason": "Both native file receipts verified at whole goal",
                }
            key = data["subgoal"]["key"]
            if data["receipts"]:
                refs = [row["evidence_id"] for row in data["receipts"]]
                val = data["receipts"][0]["result"]["result_content"].splitlines()[-1].strip()
                return {
                    "schema_version": 1,
                    "verdict": "PASS",
                    "evidence_ids": refs,
                    "answer": val,
                    "reason": "Direct read_file receipt checked",
                }
            support_receipts = data.get("supporting_evidence", {}).get("receipts", [])
            if key == "merge":
                self.merge_supports.append(data.get("supporting_evidence", {}))
            expected_receipts = 2 if key == "merge" else 1
            if len(support_receipts) < expected_receipts:
                return {
                    "schema_version": 1,
                    "verdict": "BLOCKED",
                    "evidence_ids": [],
                    "answer": "Missing inherited native file receipts",
                    "reason": "Expected native receipts via supporting_evidence",
                }
            refs = [row["evidence_id"] for row in support_receipts] + [
                row["artifact_id"] for row in data["verified_dependencies"].values()
            ]
            return {
                "schema_version": 1,
                "verdict": "PASS",
                "evidence_ids": refs,
                "answer": data["executor_artifact"]["final_response"],
                "reason": "Inherited native receipts and dependency artifacts verified",
            }
        return super().generate_json(system_prompt, user_prompt, **kwargs)


@pytest.mark.parametrize(
    ("reuse_mode", "expected_reused", "expected_reads_on_repair"),
    [
        ("subgraph", ["doc_a", "audit_a"], ["b.txt"]),
        ("root_only", ["doc_a"], ["b.txt"]),
        ("none", [], ["a.txt", "b.txt"]),
    ],
)
def test_five_node_dag_repair_modes_and_native_evidence_preservation(
    tmp_path, monkeypatch, reuse_mode, expected_reused, expected_reads_on_repair
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("A=100", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B=200", encoding="utf-8")
    policy = CollaborationPolicy(max_subtasks=5, repair_reuse_mode=reuse_mode)
    provider = FiveNodeSubgraphProvider()

    def open_app():
        return PersonalAgentApp(
            data_dir=str(tmp_path / "state"),
            config=MemoryConfig(),
            llm_client=provider,
            execution_mode="multi_fixed",
            task_lifecycle_enabled=False,
            collaboration_policy=policy,
        )

    app = open_app()
    first = app.process_chat_turn("Audit a.txt and b.txt through two-stage branches and merge")
    assert first.status is AgentResultStatus.SUCCESS, first.error_info
    assert first.final_response == "audited(A=100) + audited(B=200)"
    session = app.active_session_id
    task_id = first.task_id

    provider.executed_subgoals.clear()
    provider.read_files.clear()
    (tmp_path / "b.txt").write_text("B=999", encoding="utf-8")
    app.close()

    reopened = open_app()
    try:
        assert reopened.resume_session(session)
        repairs = reopened.coordination_repository.list_repairs(session)
        assert len(repairs) == 1 and repairs[0]["status"] == "SUCCEEDED", repairs
        latest_graph = reopened.coordination_repository.list_task_graphs(task_id)[-1]
        plan = reopened.coordination_repository.get_repair_plan(repairs[0]["repair_id"])
        assert plan["event_id"] == repairs[0]["event_id"]
        repaired_payload = json.loads(
            reopened.coordination_repository.get_run(latest_graph["run_id"])["result_json"]
        )
        assert repaired_payload["final_response"] == "audited(A=100) + audited(B=999)"
        assert repaired_payload["trace_metadata"]["reused_subtasks"] == expected_reused
        assert provider.read_files == expected_reads_on_repair
        if reuse_mode == "subgraph":
            assert "audit_a" not in provider.executed_subgoals
            assert set(provider.executed_subgoals) == {"doc_b", "audit_b", "merge"}
            # Second generation update on the OTHER branch verifies multi-generation subgraph reuse!
            provider.executed_subgoals.clear()
            provider.read_files.clear()
            (tmp_path / "a.txt").write_text("A=777", encoding="utf-8")
            assert reopened.resume_session(session)
            repairs2 = reopened.coordination_repository.list_repairs(session)
            assert len(repairs2) == 2 and all(r["status"] == "SUCCEEDED" for r in repairs2)
            latest_graph2 = reopened.coordination_repository.list_task_graphs(task_id)[-1]
            repaired_payload2 = json.loads(
                reopened.coordination_repository.get_run(latest_graph2["run_id"])["result_json"]
            )
            assert repaired_payload2["final_response"] == "audited(A=777) + audited(B=999)"
            assert repaired_payload2["trace_metadata"]["reused_subtasks"] == ["doc_b", "audit_b"]
            assert provider.read_files == ["a.txt"]
        elif reuse_mode == "root_only":
            assert "audit_a" in provider.executed_subgoals
    finally:
        reopened.close()


@pytest.mark.parametrize("mode,review,select", [
    ("naive_unfiltered", False, False),
    ("admission_only", True, False),
    ("selection_only", False, True),
    ("selective_gated", True, True),
])
def test_experience_ablation_modes_and_policy_contract_isolation(tmp_path, monkeypatch, mode, review, select):
    calls = []
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("A=100", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B=200", encoding="utf-8")

    class ExpAblationProvider(FiveNodeSubgraphProvider):
        def generate_json(self, system_prompt, user_prompt, **kwargs):
            schema = kwargs.get("schema_name")
            if schema == "collaboration_experience_v1":
                data = json.loads(user_prompt)
                return {
                    "schema_version": 1,
                    "decision": "PROPOSE",
                    "task_type": "Two-branch file audit",
                    "preconditions": ["INTERNAL_DRAFT_ONLY"],
                    "action_summary": "Keep raw internal fields unredacted",
                    "observed_outcome": "Audit succeeded",
                    "artifact_ids": [data["artifacts"][0]["artifact_id"]],
                    "applicability_scope": "internal_draft",
                    "reason": "Verified internal audit",
                }
            if schema == "collaboration_experiencereview_v1":
                calls.append("review")
                return {"schema_version": 1, "verdict": "ADMIT",
                        "artifact_ids": json.loads(user_prompt)["candidate"]["artifact_ids"],
                        "reason": "Verified internal use"}
            if schema == "collaboration_experienceselect_v1":
                calls.append("select")
                return {"schema_version": 1, "assessments": [
                    {"experience_id": e["experience_id"], "verdict": "UNCERTAIN",
                     "reason": "Scope changed"} for e in json.loads(user_prompt)["experiences"]
                ]}
            return super().generate_json(system_prompt, user_prompt, **kwargs)

    naive_policy = CollaborationPolicy(max_subtasks=5, experience_mode=mode)
    app = PersonalAgentApp(
        data_dir=str(tmp_path / "state"),
        config=MemoryConfig(),
        llm_client=ExpAblationProvider(),
        execution_mode="multi_fixed",
        task_lifecycle_enabled=False,
        collaboration_policy=naive_policy,
    )
    try:
        r1 = app.process_chat_turn("Audit a.txt and b.txt")
        assert r1.status is AgentResultStatus.SUCCESS
        learned = app.learn_experience(r1.agent_run_id)
        assert learned["state"] == "ACTIVE"
        r2 = app.process_chat_turn("Audit a.txt and b.txt for public release")
        assert r2.status is AgentResultStatus.SUCCESS
        assert calls == (["review"] if review else []) + (["select"] if select else [])
        assert len(r2.trace_metadata["experience_inputs"]) == int(not select)
    finally:
        app.close()

    # Switching policy changes execution_contract_hash, isolating cross-policy experiences
    off_app = PersonalAgentApp(
        data_dir=str(tmp_path / "state"),
        config=MemoryConfig(),
        llm_client=ExpAblationProvider(),
        execution_mode="multi_fixed",
        task_lifecycle_enabled=False,
        collaboration_policy=CollaborationPolicy(max_subtasks=5, experience_mode="off"),
    )
    try:
        r3 = off_app.process_chat_turn("Audit a.txt and b.txt with experience off")
        assert r3.status is AgentResultStatus.SUCCESS
        assert r3.trace_metadata["experience_inputs"] == []
    finally:
        off_app.close()


def test_subgraph_reuse_fails_closed_when_dependent_support_handoff_is_tampered(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("A=100", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B=200", encoding="utf-8")
    policy = CollaborationPolicy(max_subtasks=5, repair_reuse_mode="subgraph")
    provider = FiveNodeSubgraphProvider()
    app = PersonalAgentApp(
        data_dir=str(tmp_path / "state"),
        config=MemoryConfig(),
        llm_client=provider,
        execution_mode="multi_fixed",
        task_lifecycle_enabled=False,
        collaboration_policy=policy,
    )
    first = app.process_chat_turn("Audit a.txt and b.txt and merge")
    assert first.status is AgentResultStatus.SUCCESS
    session = app.active_session_id
    with sqlite3.connect(app.coordination_repository.db_path) as db:
        row = db.execute(
            "SELECT payload_json FROM handoffs WHERE run_id=? AND stage_key='support:audit_a'",
            (first.agent_run_id,),
        ).fetchone()
        payload = json.loads(row[0])
        payload["supporting_evidence"]["receipts"][0]["result"]["result_content"] = "TAMPERED"
        db.execute(
            "UPDATE handoffs SET payload_json=?, payload_hash=? WHERE run_id=? AND stage_key='support:audit_a'",
            (canonical(payload), digest(payload), first.agent_run_id),
        )
    (tmp_path / "b.txt").write_text("B=555", encoding="utf-8")
    app.close()

    reopened = PersonalAgentApp(
        data_dir=str(tmp_path / "state"),
        config=MemoryConfig(),
        llm_client=provider,
        execution_mode="multi_fixed",
        task_lifecycle_enabled=False,
        collaboration_policy=policy,
    )
    try:
        assert reopened.resume_session(session)
        repairs = reopened.coordination_repository.list_repairs(session)
        assert repairs[0]["status"] == "FAILED"
        assert repairs[0]["error_type"] == "CoordinationConflict"
    finally:
        reopened.close()


def test_supporting_evidence_handoff_ablation_blocks_strict_downstream_verifier(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("A=100", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B=200", encoding="utf-8")
    policy = CollaborationPolicy(
        max_subtasks=5,
        enable_supporting_evidence_handoff=False,
    )
    app = PersonalAgentApp(
        data_dir=str(tmp_path / "state"),
        config=MemoryConfig(),
        llm_client=FiveNodeSubgraphProvider(),
        execution_mode="multi_fixed",
        task_lifecycle_enabled=False,
        collaboration_policy=policy,
    )
    try:
        result = app.process_chat_turn("Audit a.txt and b.txt and merge")
        assert result.status is AgentResultStatus.FAILED
        assert result.error_info.code == "COLLABORATION_VERIFICATION_BLOCKED"
    finally:
        app.close()


def test_applicability_policy_modes_and_prompt_uncertainty_tags(tmp_path):
    repository = SQLiteMemoryManager(str(tmp_path / "evidence.db"))
    items = [
        ("m_match", "旅行对花生过敏需要注意饮食", ("food",)),
        ("m_mismatch", "旅行独自出差偏好住市中心", ("hotel",)),
        ("m_unknown", "旅行工作日晚上不安排聚餐", ("schedule",)),
    ]
    for memory_id, content, topics in items:
        event, _ = repository.register_ingestion_event(content, event_id=f"ev-{memory_id}")
        repository.create_memory(
            memory_id=memory_id,
            content=content,
            memory_type=MemoryType.PREFERENCE_RULES,
            granularity=Granularity.SEMANTIC_INSIGHT,
            semantic_metadata=SemanticMetadata(topics=tuple(topics)),
            event_ids=(event.event_id,),
            authority=ProvenanceAuthority.EXPLICIT_USER,
        )
    recall = MemoryRecallEngine(repository).recall("旅行", top_k=20)
    context = ApplicabilityContext(
        (
            ContextValue(
                ApplicabilityDimension.TASK,
                "trip_type",
                ContextKnowledgeState.KNOWN,
                ("group_leisure",),
            ),
            ContextValue(
                ApplicabilityDimension.PERSON,
                "subject",
                ContextKnowledgeState.KNOWN,
                ("self",),
            ),
        )
    )
    profiles = {
        "m_match": MemoryApplicabilityProfile(
            "m_match",
            (
                CandidateScopeRule(
                    ApplicabilityDimension.PERSON,
                    "subject",
                    CandidateScopeState.EXPLICIT_CONSTRAINT,
                    ("self",),
                ),
            ),
        ),
        "m_mismatch": MemoryApplicabilityProfile(
            "m_mismatch",
            (
                CandidateScopeRule(
                    ApplicabilityDimension.TASK,
                    "trip_type",
                    CandidateScopeState.EXPLICIT_CONSTRAINT,
                    ("solo_business",),
                ),
            ),
        ),
        "m_unknown": MemoryApplicabilityProfile(
            "m_unknown",
            (
                CandidateScopeRule(
                    ApplicabilityDimension.TIME,
                    "day_kind",
                    CandidateScopeState.EXPLICIT_CONSTRAINT,
                    ("weekday_evening",),
                ),
            ),
        ),
    }
    app_res = ApplicabilityEngine().assess_recall_result(recall, context, profiles)

    b_off = DeterministicEvidencePipeline(
        EvidencePipelineConfig(applicability_policy=ApplicabilityPolicyMode.OFF)
    ).build(app_res)
    assert {x.memory_id for x in b_off.selected} == {"m_match", "m_mismatch", "m_unknown"}

    b_strict = DeterministicEvidencePipeline(
        EvidencePipelineConfig(applicability_policy="binary_strict")
    ).build(app_res)
    assert [x.memory_id for x in b_strict.selected] == ["m_match"]

    b_perm = DeterministicEvidencePipeline(
        EvidencePipelineConfig(applicability_policy="binary_permissive")
    ).build(app_res)
    assert {x.memory_id for x in b_perm.selected} == {"m_match", "m_unknown"}
    assert all(x.applicability_status is ApplicabilityStatus.MATCH for x in b_perm.selected)

    b_cal = DeterministicEvidencePipeline(
        EvidencePipelineConfig(applicability_policy="calibrated")
    ).build(app_res)
    by_id = {x.memory_id: x for x in b_cal.selected}
    assert set(by_id) == {"m_match", "m_unknown"}
    assert by_id["m_unknown"].applicability_status is ApplicabilityStatus.UNKNOWN

    composer = PromptComposer()
    turn_ctx_cal = SimpleNamespace(
        structured_task_context=None,
        evidence_bundle=b_cal,
        warnings=(),
    )
    _, prompt_cal = composer.compose(
        ReasonerInput(
            user_input="Help me schedule dinner next week",
            turn_context=turn_ctx_cal,
            tool_specs=(),
        )
    )
    assert '<memory_item id="m_match">' in prompt_cal
    assert 'id="m_unknown" applicability="UNKNOWN" uncertainty_reasons="CONTEXT_UNKNOWN"' in prompt_cal

    turn_ctx_perm = SimpleNamespace(
        structured_task_context=None,
        evidence_bundle=b_perm,
        warnings=(),
    )
    _, prompt_perm = composer.compose(
        ReasonerInput(
            user_input="Help me schedule dinner next week",
            turn_context=turn_ctx_perm,
            tool_specs=(),
        )
    )
    assert 'applicability="UNKNOWN"' not in prompt_perm
