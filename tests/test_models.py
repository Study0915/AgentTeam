"""共享状态 Schema 测试。"""

import json
from pathlib import Path

from patchflow.models import ApprovalStatus, Phase, RiskLevel, TaskState
from patchflow.skills import skill_manifest
from patchflow.workflow import PatchFlowWorkflow, demo_work_item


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


def test_skill_manifest_contains_engineering_contracts() -> None:
    """每个 Skill 必须包含依赖、验证、版本和质量评价字段。"""

    manifest = skill_manifest()

    assert manifest["manifest_version"] == "1.0"
    assert len(manifest["skills"]) == 7
    required = {
        "name",
        "version",
        "dependency_tools",
        "verification",
        "compatibility",
        "rollback_strategy",
        "quality_metrics",
    }
    assert all(required.issubset(spec) for spec in manifest["skills"])
    assert all(
        {"name", "formula", "target"}.issubset(metric)
        for spec in manifest["skills"]
        for metric in spec["quality_metrics"]
    )
    assert all(
        spec["compatibility"].startswith("patchflow-agentteam")
        for spec in manifest["skills"]
    )


def test_packaged_skills_match_runtime_manifest() -> None:
    """七个可分发 SKILL.md 必须与运行时 manifest 一一对应。"""

    manifest = skill_manifest()
    expected = {
        spec["name"].replace(".", "-")
        for spec in manifest["skills"]
    }
    skills_root = Path("skills")
    packaged = {
        path.parent.name
        for path in skills_root.glob("*/SKILL.md")
    }

    assert packaged == expected
    for package_name in sorted(packaged):
        content = (skills_root / package_name / "SKILL.md").read_text(encoding="utf-8")
        assert content.startswith("---\n")
        assert f"name: {package_name}\n" in content
        assert "TODO" not in content


def test_workflow_result_can_be_persisted() -> None:
    """完整状态、Trace 和契约可导出为 UTF-8 JSON 证据。"""

    result = PatchFlowWorkflow().run(
        demo_work_item("normal"),
        trace_id="trace-persist-test",
    )
    output = Path(".patchflow-run/test-run.json")
    try:
        result.write_json(output)
        payload = json.loads(output.read_text(encoding="utf-8"))
    finally:
        if output.exists():
            output.unlink()

    assert payload["result"]["state"]["trace_id"] == "trace-persist-test"
    assert payload["trace"]
    assert payload["agentteams"]["mode"] == "agentteams-compatible-local-skeleton"
    assert len(payload["skill_manifest"]["skills"]) == 7
