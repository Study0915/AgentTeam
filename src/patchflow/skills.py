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
class QualityMetric:
    """可计算的 Skill 质量指标。"""

    name: str
    formula: str
    target: str

    def to_dict(self) -> dict[str, str]:
        """返回机器可读的指标契约。"""

        return {
            "name": self.name,
            "formula": self.formula,
            "target": self.target,
        }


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
    dependency_tools: tuple[str, ...]
    verification: tuple[str, ...]
    compatibility: str
    rollback_strategy: str
    quality_metrics: tuple[QualityMetric, ...]

    def to_dict(self) -> dict[str, Any]:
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
            "dependency_tools": list(self.dependency_tools),
            "verification": list(self.verification),
            "compatibility": self.compatibility,
            "rollback_strategy": self.rollback_strategy,
            "quality_metrics": [metric.to_dict() for metric in self.quality_metrics],
        }


SKILL_SPECS = {
    spec.name: spec
    for spec in [
        SkillSpec(
            name="intake.normalize-evidence",
            version="1.1.0",
            purpose="统一信号、去重并初判风险",
            input_schema="WorkItem",
            output_schema="EvidencePack",
            call_condition="收到新的缺陷信号",
            failure_semantics="字段缺失返回 INPUT_INCOMPLETE 并阻断",
            permission_boundary="只读输入，不修改工单",
            dependency_tools=(),
            verification=("test_missing_input_is_rejected_before_rca",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="无写操作，无需回滚",
            quality_metrics=(
                QualityMetric("证据包完整度", "完整必填字段数/必填字段总数", "100%"),
                QualityMetric("重复键稳定性", "相同输入产生相同 duplicate_key 的次数/复跑次数", "100%"),
            ),
        ),
        SkillSpec(
            name="rca.build-hypothesis",
            version="1.1.0",
            purpose="生成并排序带证据的候选根因",
            input_schema="EvidencePack",
            output_schema="Hypothesis[]",
            call_condition="EvidencePack 完成",
            failure_semantics="仓库工具失败返回错误码并阻断",
            permission_boundary="只读仓库上下文，不写代码",
            dependency_tools=("repo.get_context",),
            verification=("test_normal_path_waits_for_human_approval",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="无写操作，无需回滚",
            quality_metrics=(
                QualityMetric("证据引用覆盖率", "含 EvidenceRef 的候选数/候选总数", "100%"),
                QualityMetric("候选假设数量", "每次 RCA 输出候选数", ">=2"),
            ),
        ),
        SkillSpec(
            name="patch.plan-change",
            version="1.1.0",
            purpose="比较候选根因并形成补丁计划和回滚点",
            input_schema="Hypothesis[]",
            output_schema="PatchPlan",
            call_condition="至少一个带证据候选假设",
            failure_semantics="知识检索失败时标记降级并继续，不伪造 Runbook 证据",
            permission_boundary="不执行变更",
            dependency_tools=("knowledge.retrieve",),
            verification=("test_knowledge_failure_degrades_without_fake_evidence",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="计划包含隔离分支回滚步骤",
            quality_metrics=(
                QualityMetric("候选比较覆盖率", "含备选项的计划数/计划总数", "100%"),
                QualityMetric("降级标记完整度", "故障依赖被显式记录次数/依赖故障次数", "100%"),
            ),
        ),
        SkillSpec(
            name="patch.execute-in-sandbox",
            version="1.1.0",
            purpose="在隔离环境生成补丁草案",
            input_schema="PatchPlan",
            output_schema="PatchDraft",
            call_condition="计划完成且未触发高风险拒绝",
            failure_semantics="权限或命令失败阻断，不重试越权操作",
            permission_boundary="仅隔离分支，禁止直推主干",
            dependency_tools=("repo.create_sandbox_patch", "artifact.put_json"),
            verification=("test_permission_boundary_is_recorded",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="冻结草案并删除隔离分支",
            quality_metrics=(
                QualityMetric("幂等一致率", "相同幂等键返回相同摘要次数/复跑次数", "100%"),
                QualityMetric("草案工件完整度", "含 digest 与文件清单的草案数/草案总数", "100%"),
            ),
        ),
        SkillSpec(
            name="verify.run-quality-gates",
            version="1.1.0",
            purpose="汇总单测、静态检查和完整性门禁",
            input_schema="PatchDraft",
            output_schema="VerificationReport",
            call_condition="补丁草案已生成",
            failure_semantics="测试失败阻断后续动作并保留报告",
            permission_boundary="不能绕过失败门禁写成功结论",
            dependency_tools=("ci.run_quality_gates", "artifact.put_json"),
            verification=("test_failed_quality_gate_blocks_approval",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="失败时冻结草案并保留报告",
            quality_metrics=(
                QualityMetric("门禁阻断率", "失败报告被阻断数/失败报告总数", "100%"),
                QualityMetric("误放行率", "失败报告进入审批数/失败报告总数", "0%"),
            ),
        ),
        SkillSpec(
            name="govern.approval-gate",
            version="1.1.0",
            purpose="按风险创建审批和回滚建议",
            input_schema="VerificationReport + RiskLevel",
            output_schema="ApprovalRecord",
            call_condition="门禁通过且需要收口",
            failure_semantics="缺少审批身份、拒绝或超时均冻结状态",
            permission_boundary="不执行合并、发布或回滚",
            dependency_tools=("approval.request_approval", "artifact.put_json"),
            verification=("test_approval_requires_reviewer_identity",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="审批失败时冻结任务并保留回滚建议",
            quality_metrics=(
                QualityMetric("非法审批拒绝率", "匿名或同人审批阻断数/非法审批总数", "100%"),
                QualityMetric("审批记录完整度", "含 requester、reviewer 与回滚步骤的决策数/决策总数", "100%"),
            ),
        ),
        SkillSpec(
            name="knowledge.writeback-memory",
            version="1.1.0",
            purpose="沉淀脱敏复盘卡",
            input_schema="ContextBundle",
            output_schema="MemoryCard",
            call_condition="任务到达可归档阶段",
            failure_semantics="写回失败保留错误 Trace，不改变主链路结论",
            permission_boundary="不写入密钥、隐私和原始敏感数据",
            dependency_tools=("knowledge.write_memory", "artifact.put_json"),
            verification=("test_normal_path_waits_for_human_approval",),
            compatibility="patchflow-agentteam>=0.1,<0.2",
            rollback_strategy="写回失败由外部审计存储重放",
            quality_metrics=(
                QualityMetric("复盘写回完成率", "成功 MemoryCard 数/可归档任务数", "100%"),
                QualityMetric("敏感字段泄漏数", "Trace 与 MemoryCard 检出的敏感字段数", "0"),
            ),
        ),
    ]
}


def skill_manifest() -> dict[str, Any]:
    """导出稳定、机器可读的 Skill 注册表。"""

    return {
        "manifest_version": "1.0",
        "package": "patchflow-agentteam",
        "skills": [SKILL_SPECS[name].to_dict() for name in sorted(SKILL_SPECS)],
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
        hypotheses = [
            Hypothesis(
                hypothesis_id=f"hypothesis:{context.state.task_id}:1",
                summary="功能开关解析器在缺少可选字段时未做空值保护",
                confidence=0.88,
                evidence_refs=[ref],
            ),
            Hypothesis(
                hypothesis_id=f"hypothesis:{context.state.task_id}:2",
                summary="上游配置归一化阶段可能删除了可选字段默认值",
                confidence=0.53,
                evidence_refs=[ref],
            ),
        ]
        return OperationResult.success(hypotheses, evidence_refs=[ref])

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
        degraded_dependencies: list[str] = []
        evidence_refs: list[EvidenceRef] = []
        if result.ok:
            evidence_refs.append(
                EvidenceRef(
                    artifact_id=f"runbook:{context.state.task_id}",
                    kind="runbook",
                    uri=f"local://runbook/{context.state.task_id}",
                    digest=_digest_key(context.state.task_id, "runbook"),
                )
            )
        else:
            degraded_dependencies.append(result.error_code or "KNOWLEDGE_ERROR")
        ranked = sorted(context.hypotheses, key=lambda item: item.confidence, reverse=True)
        if not ranked:
            return OperationResult.failure("NO_HYPOTHESIS", "没有可用于规划的候选根因")
        selected = ranked[0]
        plan = PatchPlan(
            plan_id=f"plan:{context.state.task_id}",
            summary="增加空值保护、补充回归测试，并在隔离分支验证",
            files=["src/feature_flags.py", "tests/test_feature_flags.py"],
            test_command="python -m pytest tests/test_feature_flags.py",
            rollback_steps=["冻结补丁草案", "删除隔离分支", "保留验证报告和 Trace"],
            risk_level=context.state.risk_level,
            selected_hypothesis_id=selected.hypothesis_id,
            alternatives_considered=[item.hypothesis_id for item in ranked[1:]],
            degraded_dependencies=degraded_dependencies,
        )
        return OperationResult.success(plan, evidence_refs=evidence_refs)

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
                str(context.work_item.metadata.get("requester_id", "")),
                "验证通过，等待人工确认发布建议",
                context.patch_plan.rollback_steps,
            ),
            input_summary={
                "risk_level": context.state.risk_level.value,
                "requester_present": bool(context.work_item.metadata.get("requester_id")),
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
            requester=str(value["requester"]),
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
