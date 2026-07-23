"""PatchFlow 正常、异常和边界链路测试。"""

from patchflow.adapters import DemoToolset
from patchflow.models import ApprovalStatus, Phase, RiskLevel
from patchflow.workflow import PatchFlowWorkflow, demo_work_item


def run_scenario(
    scenario: str,
    approval: str = "pending",
    reviewer: str | None = None,
):
    """运行固定场景并使用可复现 Trace。"""

    tools = DemoToolset(
        scenario,
        approval_decision=approval,
        approval_reviewer=reviewer,
    )
    return PatchFlowWorkflow(tools).run(
        demo_work_item(scenario),
        trace_id=f"trace-test-{scenario}",
    )


def test_normal_path_waits_for_human_approval() -> None:
    """正常链路通过验证但不自动发布。"""

    result = run_scenario("normal")

    assert result.context.state.phase == Phase.APPROVAL_REQUIRED
    assert result.context.state.approval_status == ApprovalStatus.PENDING
    assert result.context.verification_report is not None
    assert result.context.verification_report.passed is True
    assert result.context.state.artifact_refs
    assert result.to_dict()["safety"]["publish_executed"] is False
    required_trace_fields = {
        "trace_id",
        "task_id",
        "kind",
        "agent",
        "operation",
        "status",
        "duration_ms",
        "error_code",
    }
    assert all(required_trace_fields.issubset(event) for event in result.trace)
    operations = {event["operation"] for event in result.trace}
    assert "agentteams.worker-dispatch" in operations
    assert "agentteams.worker-handoff" in operations
    assert "govern.approval-gate" in operations
    assert "knowledge.writeback-memory" in operations


def test_failed_quality_gate_blocks_approval() -> None:
    """测试失败必须留下失败证据并阻断审批。"""

    result = run_scenario("verification_failure")

    assert result.context.state.phase == Phase.BLOCKED
    assert result.context.state.failure_reason.startswith("QUALITY_GATE_FAILED")
    assert result.context.verification_report is not None
    assert result.context.verification_report.passed is False
    assert result.context.state.artifact_refs
    assert result.context.approval_record is None
    assert not any(event["operation"] == "govern.approval-gate" for event in result.trace)


def test_missing_input_is_rejected_before_rca() -> None:
    """输入信息不完整时不能调用 RCA 或仓库工具。"""

    result = run_scenario("missing_input")

    assert result.context.state.phase == Phase.BLOCKED
    assert "INPUT_INCOMPLETE" in result.context.state.failure_reason
    assert not any(event["agent"] == "RCAAgent" for event in result.trace)


def test_permission_boundary_is_recorded() -> None:
    """未授权工具调用应阻断并可从 Trace 定位。"""

    result = run_scenario("permission_denied")

    assert result.context.state.phase == Phase.BLOCKED
    assert "PERMISSION_DENIED" in result.context.state.failure_reason
    assert any(
        event["error_code"] == "PERMISSION_DENIED" for event in result.trace
    )


def test_high_risk_path_keeps_rollback_steps() -> None:
    """高风险场景必须等待人审并保留回滚点。"""

    result = run_scenario("high_risk")

    assert result.context.state.phase == Phase.APPROVAL_REQUIRED
    assert result.context.state.risk_level == RiskLevel.HIGH
    assert result.context.approval_record is not None
    assert result.context.approval_record.rollback_steps
    assert result.context.state.rollback_point == "sandbox-branch-before-patch"


def test_human_approval_only_creates_release_recommendation() -> None:
    """人工批准后也不执行真实发布。"""

    result = run_scenario(
        "high_risk",
        approval="approve",
        reviewer="demo-human-reviewer",
    )

    assert result.context.state.phase == Phase.COMPLETED
    assert result.context.state.approval_status == ApprovalStatus.APPROVED
    assert result.to_dict()["safety"]["merge_executed"] is False
    assert result.to_dict()["safety"]["publish_executed"] is False


def test_approval_requires_reviewer_identity() -> None:
    """不能由启动参数匿名伪造人工批准。"""

    result = run_scenario("high_risk", approval="approve")

    assert result.context.state.phase == Phase.BLOCKED
    assert "APPROVAL_IDENTITY_REQUIRED" in result.context.state.failure_reason
    assert result.context.approval_record is None


def test_knowledge_failure_degrades_without_fake_evidence() -> None:
    """知识库不可用时继续沙箱闭环，但不得伪造 Runbook 证据。"""

    result = run_scenario("knowledge_unavailable")

    assert result.context.state.phase == Phase.APPROVAL_REQUIRED
    assert result.context.patch_plan is not None
    assert result.context.patch_plan.degraded_dependencies == ["KNOWLEDGE_UNAVAILABLE"]
    assert not any(
        ref.kind == "runbook" for ref in result.context.state.evidence_refs
    )


def test_multiple_hypotheses_are_ranked_and_recorded() -> None:
    """规划必须记录候选比较，而不是隐藏单一固定答案。"""

    result = run_scenario("normal")

    assert len(result.context.hypotheses) == 2
    assert result.context.patch_plan is not None
    assert result.context.patch_plan.selected_hypothesis_id.endswith(":1")
    assert result.context.patch_plan.alternatives_considered == [
        "hypothesis:demo-normal:2"
    ]
