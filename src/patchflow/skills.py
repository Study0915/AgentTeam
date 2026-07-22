"""PatchFlow 初赛 Skill：结构化输入、可替换工具、明确失败语义。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from .adapters import DemoToolset
from .contracts import ExecutionRecorder, OperationResult
from .models import (
    ApprovalRecord,
    ApprovalStatus,
    ContextBundle,
    EvidencePack,
    EvidenceRef,
    Hypothesis,
    PatchDraft,
    PatchPlan,
    RiskLevel,
    VerificationReport,
)


@dataclass(frozen=True)
class SkillSpec:
    """Skill 的可版本化元数据。"""

    name: str
    version: str
    purpose: str
    input_schema: str
    output_schema: str
    call_condition: str
    failure_semantics: str
    permission_boundary: str

    def to_dict(self) -> dict[str, str]:
        """返回 Skill 契约。"""

        return {
            "name": self.name,
            "version": self.version,
            "purpose": self.purpose,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "call_condition": self.call_condition,
            "failure_semantics": self.failure_semantics,
            "permission_boundary": self.permission_boundary,
        }


SKILL_SPECS = {
    spec.name: spec
    for spec in [
        SkillSpec(
            "intake.normalize-evidence",
            "1.0.0",
            "统一信号、去重并初判风险",
            "WorkItem",
            "EvidencePack",
            "收到新的缺陷信号",
            "字段缺失返回 INPUT_INCOMPLETE 并阻断",
            "只读输入，不修改工单",
        ),
        SkillSpec(
            "rca.build-hypothesis",
            "1.0.0",
            "生成带证据的根因假设",
            "EvidencePack",
            "Hypothesis[]",
            "EvidencePack 完成",
            "工具失败返回 ADAPTER_ERROR 并阻断",
            "只读仓库上下文，不写代码",
        ),
        SkillSpec(
            "patch.plan-change",
            "1.0.0",
            "形成补丁执行计划和回滚点",
            "Hypothesis[]",
            "PatchPlan",
            "至少一个高置信假设",
            "知识检索失败可降级为待补证据",
            "不执行变更",
        ),
        SkillSpec(
            "patch.execute-in-sandbox",
            "1.0.0",
            "在隔离环境生成补丁草案",
            "PatchPlan",
            "PatchDraft",
            "计划完成且未触发高风险拒绝",
            "权限或命令失败阻断，不重试越权操作",
            "仅隔离分支，禁止直推主干",
        ),
        SkillSpec(
            "verify.run-quality-gates",
            "1.0.0",
            "汇总单测、静态检查和完整性门禁",
            "PatchDraft",
            "VerificationReport",
            "补丁草案已生成",
            "测试失败阻断后续动作并保留报告",
            "不能绕过失败门禁写成功结论",
        ),
        SkillSpec(
            "govern.approval-gate",
            "1.0.0",
            "按风险创建审批和回滚建议",
            "VerificationReport + RiskLevel",
            "ApprovalRecord",
            "门禁通过且需要收口",
            "拒绝或超时冻结状态",
            "不执行合并、发布或回滚",
        ),
        SkillSpec(
            "knowledge.writeback-memory",
            "1.0.0",
            "沉淀脱敏复盘卡",
            "ContextBundle",
            "MemoryCard",
            "任务到达可归档阶段",
            "写回失败只记录补偿任务，不伪造成功",
            "不写入密钥、隐私和原始敏感数据",
        ),
    ]
}


def _digest_key(*parts: str) -> str:
    """生成去重键。"""

    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _store_artifact(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
    *,
    agent: str,
    kind: str,
    payload: dict[str, Any],
) -> OperationResult[EvidenceRef]:
    """通过工件契约保存脱敏 JSON，并记录工具调用。"""

    return recorder.call(
        agent=agent,
        operation=f"artifact-mcp.put_{kind}",
        fn=lambda: tools.artifact.put_json(context.state.task_id, kind, payload),
        input_summary={"kind": kind, "redacted": True, "content_type": "json"},
    )


def normalize_evidence(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[EvidencePack]:
    """将多源信号变成 EvidencePack。"""

    def build() -> OperationResult[EvidencePack]:
        item = context.work_item
        missing: list[str] = []
        if not item.title.strip():
            missing.append("title")
        if not item.description.strip() and not item.signals:
            missing.append("description_or_signals")
        if missing:
            return OperationResult.failure(
                "INPUT_INCOMPLETE",
                f"缺少必需字段: {', '.join(missing)}",
            )
        hint = str(item.metadata.get("risk_level", "medium")).lower()
        risk = RiskLevel(hint) if hint in {level.value for level in RiskLevel} else RiskLevel.MEDIUM
        summary = item.description.strip() or "；".join(item.signals)
        normalized = [signal.strip() for signal in item.signals if signal.strip()]
        if summary not in normalized:
            normalized.insert(0, summary)
        ref = EvidenceRef(
            artifact_id=f"input:{item.task_id}",
            kind="input_signal",
            uri=f"local://input/{item.task_id}",
            digest=_digest_key(item.title, summary),
        )
        return OperationResult.success(
            EvidencePack(
                task_id=item.task_id,
                summary=summary,
                normalized_signals=normalized,
                duplicate_key=_digest_key(item.source, item.title),
                missing_fields=[],
                risk_level=risk,
                evidence_refs=[ref],
            ),
            evidence_refs=[ref],
        )

    return recorder.skill(
        agent="IntakeAgent",
        operation="intake.normalize-evidence",
        fn=build,
        input_summary={
            "source": context.work_item.source,
            "signal_count": len(context.work_item.signals),
        },
    )


def build_hypothesis(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[list[Hypothesis]]:
    """读取最小仓库上下文并形成候选根因。"""

    def build() -> OperationResult[list[Hypothesis]]:
        result = recorder.call(
            agent="RCAAgent",
            operation="repo-mcp.get_context",
            fn=lambda: tools.repo.get_context(
                context.state.task_id,
                context.evidence_pack.summary if context.evidence_pack else "",
            ),
            input_summary={"query": "evidence_summary", "access": "read_only"},
        )
        if not result.ok or result.value is None:
            return OperationResult.failure(
                result.error_code or "ADAPTER_ERROR",
                result.error_message or "仓库上下文读取失败",
            )
        ref = EvidenceRef(
            artifact_id=f"repo-context:{context.state.task_id}",
            kind="repo_context",
            uri=f"local://repo-context/{context.state.task_id}",
            digest=_digest_key(context.state.task_id, "repo-context"),
        )
        hypothesis = Hypothesis(
            hypothesis_id=f"hypothesis:{context.state.task_id}:1",
            summary="功能开关解析器在缺少可选字段时未做空值保护",
            confidence=0.88,
            evidence_refs=[ref],
        )
        return OperationResult.success([hypothesis], evidence_refs=[ref])

    return recorder.skill(
        agent="RCAAgent",
        operation="rca.build-hypothesis",
        fn=build,
        input_summary={"has_evidence_pack": context.evidence_pack is not None},
    )


def plan_change(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[PatchPlan]:
    """结合历史 Runbook 生成补丁计划。"""

    def build() -> OperationResult[PatchPlan]:
        result = recorder.call(
            agent="RCAAgent",
            operation="knowledge-mcp.hybrid_retrieve",
            fn=lambda: tools.knowledge.retrieve("空值保护 功能开关 回归测试"),
            input_summary={"query": "sanitized_runbook_query", "top_k": 1},
        )
        if not result.ok:
            return OperationResult.failure(
                result.error_code or "KNOWLEDGE_ERROR",
                result.error_message or "知识检索失败",
            )
        ref = EvidenceRef(
            artifact_id=f"runbook:{context.state.task_id}",
            kind="runbook",
            uri=f"local://runbook/{context.state.task_id}",
            digest=_digest_key(context.state.task_id, "runbook"),
        )
        plan = PatchPlan(
            plan_id=f"plan:{context.state.task_id}",
            summary="增加空值保护、补充回归测试，并在隔离分支验证",
            files=["src/feature_flags.py", "tests/test_feature_flags.py"],
            test_command="python -m pytest tests/test_feature_flags.py",
            rollback_steps=["冻结补丁草案", "删除隔离分支", "保留验证报告和 Trace"],
            risk_level=context.state.risk_level,
        )
        return OperationResult.success(plan, evidence_refs=[ref])

    return recorder.skill(
        agent="RCAAgent",
        operation="patch.plan-change",
        fn=build,
        input_summary={"hypothesis_count": len(context.hypotheses)},
    )


def execute_patch(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[PatchDraft]:
    """调用隔离补丁适配器，不触发合并或发布。"""

    def build() -> OperationResult[PatchDraft]:
        if context.patch_plan is None:
            return OperationResult.failure("PRECONDITION_FAILED", "缺少 PatchPlan")
        result = recorder.call(
            agent="PatchAgent",
            operation="repo-mcp.create_sandbox_patch",
            fn=lambda: tools.repo.create_sandbox_patch(
                context.state.task_id,
                context.patch_plan.to_dict(),
                f"patch:{context.state.task_id}",
            ),
            input_summary={"target": "sandbox_branch", "merge": False, "publish": False},
        )
        if not result.ok or result.value is None:
            return OperationResult.failure(
                result.error_code or "PATCH_ERROR",
                result.error_message or "补丁草案失败",
            )
        artifact = _store_artifact(
            context,
            tools,
            recorder,
            agent="PatchAgent",
            kind="patch_draft",
            payload=result.value,
        )
        if not artifact.ok or artifact.value is None:
            return OperationResult.failure(
                artifact.error_code or "ARTIFACT_ERROR",
                artifact.error_message or "补丁工件保存失败",
            )
        ref = artifact.value
        return OperationResult.success(
            PatchDraft(
                patch_id=f"patch:{context.state.task_id}",
                branch_name=str(result.value["branch_name"]),
                diff_summary=str(result.value["diff_summary"]),
                files_changed=list(result.value["files_changed"]),
                applied_in_sandbox=bool(result.value["applied_in_sandbox"]),
                evidence_refs=[ref],
            ),
            evidence_refs=[ref],
            idempotency_key=f"patch:{context.state.task_id}",
        )

    return recorder.skill(
        agent="PatchAgent",
        operation="patch.execute-in-sandbox",
        fn=build,
        input_summary={"has_plan": context.patch_plan is not None},
    )


def verify_quality_gates(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[VerificationReport]:
    """运行质量门禁，失败时返回报告而不是伪造成功。"""

    def build() -> OperationResult[VerificationReport]:
        if context.patch_draft is None or context.patch_plan is None:
            return OperationResult.failure("PRECONDITION_FAILED", "缺少 PatchDraft 或 PatchPlan")
        result = recorder.call(
            agent="VerificationAgent",
            operation="ci-mcp.run_quality_gates",
            fn=lambda: tools.ci.run_quality_gates(
                context.state.task_id,
                context.patch_draft.to_dict(),
                context.patch_plan.test_command,
            ),
            input_summary={"gate_count": 3, "command": context.patch_plan.test_command},
        )
        if not result.ok or result.value is None:
            return OperationResult.failure(
                result.error_code or "CI_ERROR",
                result.error_message or "CI 调用失败",
            )
        artifact = _store_artifact(
            context,
            tools,
            recorder,
            agent="VerificationAgent",
            kind="verification_report",
            payload=result.value,
        )
        if not artifact.ok or artifact.value is None:
            return OperationResult.failure(
                artifact.error_code or "ARTIFACT_ERROR",
                artifact.error_message or "验证报告保存失败",
            )
        ref = artifact.value
        report = VerificationReport(
            report_id=f"verification:{context.state.task_id}",
            passed=bool(result.value["passed"]),
            checks=dict(result.value["checks"]),
            failed_checks=list(result.value["failed_checks"]),
            evidence_refs=[ref],
        )
        return OperationResult.success(report, evidence_refs=[ref])

    return recorder.skill(
        agent="VerificationAgent",
        operation="verify.run-quality-gates",
        fn=build,
        input_summary={"has_patch": context.patch_draft is not None},
    )


def approval_gate(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[ApprovalRecord]:
    """创建人工审批请求，禁止 Agent 直接发布。"""

    def build() -> OperationResult[ApprovalRecord]:
        if context.patch_plan is None or context.verification_report is None:
            return OperationResult.failure("PRECONDITION_FAILED", "缺少审批所需验证材料")
        result = recorder.call(
            agent="GovernanceAgent",
            operation="approval-mcp.request_approval",
            fn=lambda: tools.approval.request_approval(
                context.state.task_id,
                context.state.risk_level.value,
                "验证通过，等待人工确认发布建议",
                context.patch_plan.rollback_steps,
            ),
            input_summary={
                "risk_level": context.state.risk_level.value,
                "requires_human": True,
                "publish": False,
            },
        )
        if not result.ok or result.value is None:
            return OperationResult.failure(
                result.error_code or "APPROVAL_ERROR",
                result.error_message or "审批请求失败",
            )
        value = result.value
        artifact = _store_artifact(
            context,
            tools,
            recorder,
            agent="GovernanceAgent",
            kind="approval_record",
            payload=value,
        )
        if not artifact.ok or artifact.value is None:
            return OperationResult.failure(
                artifact.error_code or "ARTIFACT_ERROR",
                artifact.error_message or "审批记录保存失败",
            )
        ref = artifact.value
        record = ApprovalRecord(
            approval_id=str(value["approval_id"]),
            status=ApprovalStatus(str(value["status"])),
            reviewer=value.get("reviewer"),
            reason=str(value["summary"]),
            rollback_steps=list(value["rollback_steps"]),
            evidence_refs=[ref],
        )
        return OperationResult.success(record, evidence_refs=[ref])

    return recorder.skill(
        agent="GovernanceAgent",
        operation="govern.approval-gate",
        fn=build,
        input_summary={
            "verification_passed": bool(
                context.verification_report and context.verification_report.passed
            )
        },
    )


def writeback_memory(
    context: ContextBundle,
    tools: DemoToolset,
    recorder: ExecutionRecorder,
) -> OperationResult[dict[str, Any]]:
    """将任务结论写成脱敏复盘卡。"""

    def build() -> OperationResult[dict[str, Any]]:
        result = recorder.call(
            agent="AuditAgent",
            operation="knowledge-mcp.write_memory",
            fn=lambda: tools.knowledge.write_memory(
                context.state.task_id,
                {
                    "summary": context.evidence_pack.summary if context.evidence_pack else "输入未完成",
                    "outcome": context.state.phase.value,
                    "tags": ["patchflow", context.state.risk_level.value],
                },
            ),
            input_summary={"redacted": True, "source": "context_bundle"},
        )
        if not result.ok or result.value is None:
            return OperationResult.failure(
                result.error_code or "MEMORY_ERROR",
                result.error_message or "复盘写回失败",
            )
        artifact = _store_artifact(
            context,
            tools,
            recorder,
            agent="AuditAgent",
            kind="memory_card",
            payload=result.value,
        )
        if not artifact.ok:
            return OperationResult.failure(
                artifact.error_code or "ARTIFACT_ERROR",
                artifact.error_message or "复盘工件保存失败",
            )
        return OperationResult.success(result.value, evidence_refs=artifact.evidence_refs)

    return recorder.skill(
        agent="AuditAgent",
        operation="knowledge.writeback-memory",
        fn=build,
        input_summary={"phase": context.state.phase.value},
    )
