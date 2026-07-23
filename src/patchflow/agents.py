"""PatchFlow 的 Team/Worker Agent 实现。

Agent 只编排 Skill 和状态交接，不持有真实凭证，也不实现合并、发布或回滚执行。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .adapters import DemoToolset
from .agentteams import AGENTTEAMS_CAPABILITY_MAP
from .contracts import ExecutionRecorder
from .models import ApprovalStatus, ContextBundle, Phase
from .skills import (
    approval_gate,
    build_hypothesis,
    execute_patch,
    normalize_evidence,
    plan_change,
    verify_quality_gates,
    writeback_memory,
)


class Agent(ABC):
    """最小 Worker 接口。"""

    name: str

    @abstractmethod
    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """消费上下文并就地追加结构化产物。"""


class IntakeAgent(Agent):
    """负责输入归一化、去重和风险初判。"""

    name = "IntakeAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """完成 Intake Skill，失败则请求补充信息。"""

        result = normalize_evidence(context, tools, recorder)
        if not result.ok or result.value is None:
            context.state.fail(result.error_message or "输入归一化失败", failure_code=result.error_code)
            return
        context.evidence_pack = result.value
        context.state.risk_level = result.value.risk_level
        context.state.add_evidence(result.evidence_refs)
        context.state.transition(Phase.NORMALIZED, "EvidencePack 已生成")


class RCAAgent(Agent):
    """负责只读根因假设、影响面和补丁计划。"""

    name = "RCAAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """生成 Hypothesis 和 PatchPlan，不写仓库。"""

        if context.state.phase != Phase.NORMALIZED:
            context.state.fail("RCA 前置条件不满足", failure_code="PRECONDITION_FAILED")
            return
        hypotheses = build_hypothesis(context, tools, recorder)
        if not hypotheses.ok or hypotheses.value is None:
            context.state.fail(
                hypotheses.error_message or "RCA 失败",
                failure_code=hypotheses.error_code,
            )
            return
        context.hypotheses = hypotheses.value
        context.state.add_evidence(hypotheses.evidence_refs)
        context.state.transition(Phase.ANALYZED, "根因假设和仓库证据已形成")

        plan = plan_change(context, tools, recorder)
        if not plan.ok or plan.value is None:
            context.state.fail(plan.error_message or "补丁计划失败", failure_code=plan.error_code)
            return
        context.patch_plan = plan.value
        context.state.add_evidence(plan.evidence_refs)
        context.state.rollback_point = "sandbox-branch-before-patch"
        context.state.transition(Phase.PLANNED, "PatchPlan 已形成并包含回滚步骤")


class PatchAgent(Agent):
    """负责在隔离环境生成变更草案。"""

    name = "PatchAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """生成草案，不合并、不发布。"""

        if context.state.phase != Phase.PLANNED:
            context.state.fail("Patch 前置条件不满足", failure_code="PRECONDITION_FAILED")
            return
        result = execute_patch(context, tools, recorder)
        if not result.ok or result.value is None:
            context.state.fail(result.error_message or "补丁草案失败", failure_code=result.error_code)
            return
        context.patch_draft = result.value
        context.state.add_artifacts(result.evidence_refs)
        context.state.transition(Phase.PATCHED, "隔离环境补丁草案已生成")


class VerificationAgent(Agent):
    """负责独立质量门禁。"""

    name = "VerificationAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """执行门禁，任何失败都阻断后续审批。"""

        if context.state.phase != Phase.PATCHED:
            context.state.fail("Verification 前置条件不满足", failure_code="PRECONDITION_FAILED")
            return
        context.state.transition(Phase.VERIFYING, "开始独立质量门禁")
        result = verify_quality_gates(context, tools, recorder)
        if not result.ok or result.value is None:
            context.state.fail(result.error_message or "质量门禁调用失败", failure_code=result.error_code)
            return
        context.verification_report = result.value
        context.state.add_artifacts(result.evidence_refs)
        if not result.value.passed:
            failed = ", ".join(result.value.failed_checks)
            context.state.fail(f"质量门禁失败: {failed}", failure_code="QUALITY_GATE_FAILED")


class GovernanceAgent(Agent):
    """负责审批请求、风险收口和回滚建议。"""

    name = "GovernanceAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """创建审批请求，不执行任何高风险动作。"""

        if context.state.phase != Phase.VERIFYING:
            return
        result = approval_gate(context, tools, recorder)
        if not result.ok or result.value is None:
            context.state.fail(result.error_message or "审批请求失败", failure_code=result.error_code)
            return
        context.approval_record = result.value
        context.state.approval_status = result.value.status
        context.state.add_artifacts(result.evidence_refs)
        if result.value.status == ApprovalStatus.PENDING:
            context.state.transition(Phase.APPROVAL_REQUIRED, "等待人工发布确认")
        elif result.value.status == ApprovalStatus.APPROVED:
            context.state.transition(Phase.COMPLETED, "人工已批准；仅生成发布建议，未执行发布")
        else:
            context.state.fail("人工审批拒绝，已冻结任务", failure_code="APPROVAL_REJECTED")


class AuditAgent(Agent):
    """归档 Trace 和脱敏复盘记忆。"""

    name = "AuditAgent"

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """在所有主链路结果上写回复盘卡；失败不覆盖原始结论。"""

        result = writeback_memory(context, tools, recorder)
        if result.ok and result.value is not None:
            context.memory_card = result.value
            context.state.add_artifacts(result.evidence_refs)


class TeamLeader:
    """声明式 Team Leader 的最小本地实现。"""

    def __init__(self) -> None:
        self.agents: list[Agent] = [
            IntakeAgent(),
            RCAAgent(),
            PatchAgent(),
            VerificationAgent(),
            GovernanceAgent(),
            AuditAgent(),
        ]

    def run(self, context: ContextBundle, tools: DemoToolset, recorder: ExecutionRecorder) -> None:
        """按状态驱动 Worker，失败后跳过高风险动作但始终归档。"""

        recorder.event(
            agent="TeamLeader",
            operation="agentteams.capability-map",
            status="declared",
            details={
                "mode": "compatible-local-skeleton",
                "capabilities": sorted(AGENTTEAMS_CAPABILITY_MAP),
            },
        )
        for agent in self.agents:
            if agent.name != "AuditAgent" and context.state.phase == Phase.BLOCKED:
                recorder.event(
                    agent="TeamLeader",
                    operation="agentteams.worker-skipped",
                    status="blocked",
                    details={"worker": agent.name, "phase": context.state.phase.value},
                )
                continue
            recorder.event(
                agent="TeamLeader",
                operation="agentteams.worker-dispatch",
                status="started",
                details={"worker": agent.name, "phase": context.state.phase.value},
            )
            agent.run(context, tools, recorder)
            recorder.event(
                agent="TeamLeader",
                operation="agentteams.worker-handoff",
                status="completed",
                details={"worker": agent.name, "phase": context.state.phase.value},
            )
