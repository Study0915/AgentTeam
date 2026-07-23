"""AgentTeams 设计基点到本地可运行骨架的显式能力映射。"""

from __future__ import annotations

from typing import Any


AGENTTEAMS_CAPABILITY_MAP: dict[str, dict[str, Any]] = {
    "team_leader": {
        "local_implementation": "patchflow.agents.TeamLeader",
        "evidence": "agentteams.worker-dispatch / worker-handoff Trace",
        "status": "implemented_locally",
        "framework_gap": "尚未接入官方 AgentTeams SDK 的房间和远程 Worker",
    },
    "worker_identity": {
        "local_implementation": "六个职责隔离的 Agent 类",
        "evidence": "Trace.agent + ContextBundle 工件交接",
        "status": "implemented_locally",
        "framework_gap": "身份和凭证仍为本地演示边界",
    },
    "shared_state": {
        "local_implementation": "TaskState + ContextBundle",
        "evidence": "受限状态迁移、history、evidence_refs",
        "status": "implemented_locally",
        "framework_gap": "尚未接入持久共享状态后端",
    },
    "human_governance": {
        "local_implementation": "GovernanceAgent + ApprovalTool",
        "evidence": "审批身份门禁、ApprovalRecord、回滚建议",
        "status": "implemented_locally",
        "framework_gap": "尚未接企业审批或 AgentTeams Human 节点",
    },
    "audit_replay": {
        "local_implementation": "ExecutionRecorder + JSON 运行报告",
        "evidence": "skill/tool/orchestration 三类 Trace",
        "status": "implemented_locally",
        "framework_gap": "尚未接 OTel 或不可篡改审计存储",
    },
}


def capability_manifest() -> dict[str, Any]:
    """返回可导出的 AgentTeams 能力与迁移缺口。"""

    return {
        "mode": "agentteams-compatible-local-skeleton",
        "capabilities": AGENTTEAMS_CAPABILITY_MAP,
    }
