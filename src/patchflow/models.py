"""PatchFlow 的共享状态、工件和上下文模型。

这些模型是 AgentTeams Worker 之间的结构化交接边界。示例实现使用内存对象，
后续可替换为关系数据库、对象存储或 AgentTeams 的共享状态实现，而不改变 Agent
与 Skill 的输入输出契约。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar


class ValueEnum(str, Enum):
    """提供可直接序列化的字符串枚举。"""

    def __str__(self) -> str:
        return self.value


class Phase(ValueEnum):
    """任务在闭环中的阶段。"""

    RECEIVED = "received"
    NORMALIZED = "normalized"
    ANALYZED = "analyzed"
    PLANNED = "planned"
    PATCHED = "patched"
    VERIFYING = "verifying"
    APPROVAL_REQUIRED = "approval_required"
    COMPLETED = "completed"
    BLOCKED = "blocked"


class RiskLevel(ValueEnum):
    """风险分层，UNKNOWN 仅允许出现在分诊完成之前。"""

    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ApprovalStatus(ValueEnum):
    """人工审批状态。"""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True)
class EvidenceRef:
    """指向脱敏证据或工件的稳定引用。"""

    artifact_id: str
    kind: str
    uri: str
    digest: str

    def to_dict(self) -> dict[str, str]:
        """返回可写入 Trace 的字典。"""

        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "uri": self.uri,
            "digest": self.digest,
        }


@dataclass
class WorkItem:
    """待处理的标准化前输入。"""

    task_id: str
    source: str
    title: str
    description: str
    signals: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """返回不含敏感凭证的输入摘要。"""

        return {
            "task_id": self.task_id,
            "source": self.source,
            "title": self.title,
            "description": self.description,
            "signals": list(self.signals),
            "metadata": dict(self.metadata),
        }


@dataclass
class EvidencePack:
    """分诊后的证据包。"""

    task_id: str
    summary: str
    normalized_signals: list[str]
    duplicate_key: str
    missing_fields: list[str]
    risk_level: RiskLevel
    evidence_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回结构化证据包。"""

        return {
            "task_id": self.task_id,
            "summary": self.summary,
            "normalized_signals": list(self.normalized_signals),
            "duplicate_key": self.duplicate_key,
            "missing_fields": list(self.missing_fields),
            "risk_level": self.risk_level.value,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
        }


@dataclass
class Hypothesis:
    """一个带证据引用和置信度的候选根因。"""

    hypothesis_id: str
    summary: str
    confidence: float
    evidence_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回根因假设。"""

        return {
            "hypothesis_id": self.hypothesis_id,
            "summary": self.summary,
            "confidence": self.confidence,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
        }


@dataclass
class PatchPlan:
    """只描述如何在隔离环境产生补丁的计划，不代表已经上线。"""

    plan_id: str
    summary: str
    files: list[str]
    test_command: str
    rollback_steps: list[str]
    risk_level: RiskLevel
    selected_hypothesis_id: str
    alternatives_considered: list[str] = field(default_factory=list)
    degraded_dependencies: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回补丁计划。"""

        return {
            "plan_id": self.plan_id,
            "summary": self.summary,
            "files": list(self.files),
            "test_command": self.test_command,
            "rollback_steps": list(self.rollback_steps),
            "risk_level": self.risk_level.value,
            "selected_hypothesis_id": self.selected_hypothesis_id,
            "alternatives_considered": list(self.alternatives_considered),
            "degraded_dependencies": list(self.degraded_dependencies),
        }


@dataclass
class PatchDraft:
    """隔离工作区产生的变更草案。"""

    patch_id: str
    branch_name: str
    diff_summary: str
    files_changed: list[str]
    applied_in_sandbox: bool
    evidence_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回补丁草案。"""

        return {
            "patch_id": self.patch_id,
            "branch_name": self.branch_name,
            "diff_summary": self.diff_summary,
            "files_changed": list(self.files_changed),
            "applied_in_sandbox": self.applied_in_sandbox,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
        }


@dataclass
class VerificationReport:
    """独立验证 Agent 产生的门禁结论。"""

    report_id: str
    passed: bool
    checks: dict[str, str]
    failed_checks: list[str]
    evidence_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回可审计验证报告。"""

        return {
            "report_id": self.report_id,
            "passed": self.passed,
            "checks": dict(self.checks),
            "failed_checks": list(self.failed_checks),
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
        }


@dataclass
class ApprovalRecord:
    """人工审批或拒绝的记录，不执行真实发布。"""

    approval_id: str
    status: ApprovalStatus
    requester: str
    reviewer: str | None
    reason: str
    rollback_steps: list[str]
    evidence_refs: list[EvidenceRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """返回审批记录。"""

        return {
            "approval_id": self.approval_id,
            "status": self.status.value,
            "requester": self.requester,
            "reviewer": self.reviewer,
            "reason": self.reason,
            "rollback_steps": list(self.rollback_steps),
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
        }


@dataclass
class TaskState:
    """跨 Agent 共享的最小状态。

    状态包含题稿要求的 task_id、阶段、风险、审批、证据、Trace 和失败原因。
    每次状态变化都追加不可覆盖的 history 记录，供回放和测试使用。
    """

    task_id: str
    trace_id: str
    phase: Phase = Phase.RECEIVED
    risk_level: RiskLevel = RiskLevel.UNKNOWN
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUIRED
    evidence_refs: list[EvidenceRef] = field(default_factory=list)
    artifact_refs: list[EvidenceRef] = field(default_factory=list)
    rollback_point: str | None = None
    failure_reason: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    _allowed_transitions: ClassVar[dict[Phase, set[Phase]]] = {
        Phase.RECEIVED: {Phase.NORMALIZED, Phase.BLOCKED},
        Phase.NORMALIZED: {Phase.ANALYZED, Phase.BLOCKED},
        Phase.ANALYZED: {Phase.PLANNED, Phase.BLOCKED},
        Phase.PLANNED: {Phase.PATCHED, Phase.BLOCKED},
        Phase.PATCHED: {Phase.VERIFYING, Phase.BLOCKED},
        Phase.VERIFYING: {Phase.APPROVAL_REQUIRED, Phase.COMPLETED, Phase.BLOCKED},
        Phase.APPROVAL_REQUIRED: {Phase.COMPLETED, Phase.BLOCKED},
        Phase.COMPLETED: set(),
        Phase.BLOCKED: set(),
    }

    def transition(self, phase: Phase, reason: str) -> None:
        """执行受限状态迁移并保留迁移原因。"""

        if phase != self.phase and phase not in self._allowed_transitions[self.phase]:
            raise ValueError(f"非法状态迁移: {self.phase.value} -> {phase.value}")
        previous = self.phase
        self.phase = phase
        self.history.append(
            {
                "from": previous.value,
                "to": phase.value,
                "reason": reason,
            }
        )

    def add_evidence(self, refs: list[EvidenceRef]) -> None:
        """去重追加证据引用。"""

        known = {ref.artifact_id for ref in self.evidence_refs + self.artifact_refs}
        for ref in refs:
            if ref.artifact_id not in known:
                self.evidence_refs.append(ref)
                known.add(ref.artifact_id)

    def add_artifacts(self, refs: list[EvidenceRef]) -> None:
        """去重追加输出工件引用。"""

        known = {ref.artifact_id for ref in self.evidence_refs + self.artifact_refs}
        for ref in refs:
            if ref.artifact_id not in known:
                self.artifact_refs.append(ref)
                known.add(ref.artifact_id)

    def fail(self, reason: str, *, failure_code: str | None = None) -> None:
        """阻断后续动作并记录失败证据。"""

        self.failure_reason = reason if not failure_code else f"{failure_code}: {reason}"
        if self.phase != Phase.BLOCKED:
            self.transition(Phase.BLOCKED, self.failure_reason)

    def to_dict(self) -> dict[str, Any]:
        """返回完整共享状态。"""

        return {
            "task_id": self.task_id,
            "trace_id": self.trace_id,
            "phase": self.phase.value,
            "risk_level": self.risk_level.value,
            "approval_status": self.approval_status.value,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
            "artifact_refs": [ref.to_dict() for ref in self.artifact_refs],
            "rollback_point": self.rollback_point,
            "failure_reason": self.failure_reason,
            "history": list(self.history),
        }


@dataclass
class ContextBundle:
    """AgentTeams Worker 之间传递的脱敏结构化上下文包。"""

    work_item: WorkItem
    state: TaskState
    evidence_pack: EvidencePack | None = None
    hypotheses: list[Hypothesis] = field(default_factory=list)
    patch_plan: PatchPlan | None = None
    patch_draft: PatchDraft | None = None
    verification_report: VerificationReport | None = None
    approval_record: ApprovalRecord | None = None
    memory_card: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """返回完整但不含真实凭证的上下文包。"""

        return {
            "work_item": self.work_item.to_dict(),
            "state": self.state.to_dict(),
            "evidence_pack": self.evidence_pack.to_dict() if self.evidence_pack else None,
            "hypotheses": [item.to_dict() for item in self.hypotheses],
            "patch_plan": self.patch_plan.to_dict() if self.patch_plan else None,
            "patch_draft": self.patch_draft.to_dict() if self.patch_draft else None,
            "verification_report": (
                self.verification_report.to_dict() if self.verification_report else None
            ),
            "approval_record": (
                self.approval_record.to_dict() if self.approval_record else None
            ),
            "memory_card": self.memory_card,
        }
