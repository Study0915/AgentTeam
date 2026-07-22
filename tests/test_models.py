"""共享状态 Schema 测试。"""

import json

from patchflow.models import ApprovalStatus, Phase, RiskLevel, TaskState


def test_task_state_contains_required_contract_fields() -> None:
    """状态可序列化并包含赛题要求的关键字段。"""

    state = TaskState(task_id="task-1", trace_id="trace-1")
    state.risk_level = RiskLevel.MEDIUM
    state.approval_status = ApprovalStatus.PENDING
    state.transition(Phase.NORMALIZED, "test")
    payload = state.to_dict()

    assert {
        "task_id",
        "trace_id",
        "phase",
        "risk_level",
        "approval_status",
        "evidence_refs",
        "artifact_refs",
        "rollback_point",
        "failure_reason",
        "history",
    }.issubset(payload)
    assert json.loads(json.dumps(payload, ensure_ascii=False))["phase"] == "normalized"


def test_illegal_transition_is_rejected() -> None:
    """状态机不得跳过验证或审批。"""

    state = TaskState(task_id="task-1", trace_id="trace-1")

    try:
        state.transition(Phase.COMPLETED, "illegal")
    except ValueError as exc:
        assert "非法状态迁移" in str(exc)
    else:  # pragma: no cover - 断言保护
        raise AssertionError("非法状态迁移没有被拒绝")
