"""PatchFlow 初赛本地闭环入口。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from .adapters import DemoToolset
from .agentteams import capability_manifest
from .agents import TeamLeader
from .contracts import AuditSink, ExecutionRecorder
from .models import ContextBundle, Phase, TaskState, WorkItem
from .skills import skill_manifest


@dataclass
class WorkflowResult:
    """一次闭环的可导出结果。"""

    context: ContextBundle
    trace: list[dict[str, Any]]

    @property
    def exit_code(self) -> int:
        """返回 CLI 退出码，阻断场景为非零。"""

        return 0 if self.context.state.phase in {Phase.APPROVAL_REQUIRED, Phase.COMPLETED} else 2

    def to_dict(self) -> dict[str, Any]:
        """返回可保存的 JSON 结果。"""

        return {
            "result": self.context.to_dict(),
            "trace": list(self.trace),
            "exit_code": self.exit_code,
            "safety": {
                "merge_executed": False,
                "publish_executed": False,
                "rollback_executed": False,
                "note": "初赛本地适配器只生成建议和证据，不执行高风险动作。",
            },
            "agentteams": capability_manifest(),
            "skill_manifest": skill_manifest(),
        }

    def to_json(self) -> str:
        """返回格式化 JSON。"""

        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def write_json(self, output_path: str | Path) -> Path:
        """将结果和完整 Trace 原子写入本地 JSON 证据文件。"""

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f"{path.suffix}.tmp")
        temporary.write_text(self.to_json(), encoding="utf-8")
        temporary.replace(path)
        return path


class PatchFlowWorkflow:
    """编排 Team Leader、Worker、Skill 和可替换工具。"""

    def __init__(self, tools: DemoToolset | None = None) -> None:
        self.tools = tools or DemoToolset("normal")
        self.team_leader = TeamLeader()

    def run(self, work_item: WorkItem, *, trace_id: str | None = None) -> WorkflowResult:
        """运行一次本地闭环并返回状态、产物和 Trace。"""

        sink = AuditSink()
        state = TaskState(
            task_id=work_item.task_id,
            trace_id=trace_id or f"trace-{uuid4().hex[:12]}",
        )
        context = ContextBundle(work_item=work_item, state=state)
        recorder = ExecutionRecorder(state.trace_id, state.task_id, sink)
        self.team_leader.run(context, self.tools, recorder)
        return WorkflowResult(context=context, trace=sink.to_list())


def demo_work_item(scenario: str, *, requester_id: str = "demo-requester") -> WorkItem:
    """创建无真实敏感数据的演示输入。"""

    base = {
        "task_id": f"demo-{scenario}",
        "source": "local-demo",
        "title": "功能开关解析器在可选字段缺失时抛出异常",
        "description": "CI 发现 feature flag parser 在部分配置下出现空值异常。",
        "signals": ["issue:demo-001", "ci:run-001", "log:null-value"],
        "metadata": {"risk_level": "medium", "requester_id": requester_id},
    }
    if scenario == "high_risk":
        base["title"] = "认证策略默认值变更需要发布审批"
        base["description"] = "配置修复涉及认证策略默认值，必须由负责人审批。"
        base["metadata"] = {"risk_level": "high", "requester_id": requester_id}
    elif scenario == "missing_input":
        base["title"] = ""
        base["description"] = ""
        base["signals"] = []
    return WorkItem(**base)
