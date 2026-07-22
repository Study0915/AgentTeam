"""PatchFlow 初赛 Demo 命令行入口。"""

from __future__ import annotations

import argparse
import sys

from .adapters import DemoToolset
from .workflow import PatchFlowWorkflow, demo_work_item


def build_parser() -> argparse.ArgumentParser:
    """创建 CLI 参数解析器。"""

    parser = argparse.ArgumentParser(description="PatchFlow 本地 AgentTeams 闭环 Demo")
    parser.add_argument(
        "--scenario",
        choices=[
            "normal",
            "verification_failure",
            "high_risk",
            "missing_input",
            "permission_denied",
        ],
        default="normal",
        help="选择可重复的验收场景",
    )
    parser.add_argument(
        "--approval",
        choices=["pending", "approve", "reject"],
        default="pending",
        help="演示人工审批结果；默认保持等待人工确认",
    )
    parser.add_argument("--trace-id", default=None, help="可选的可复现 Trace ID")
    return parser


def main(argv: list[str] | None = None) -> int:
    """运行 Demo 并输出完整 JSON 结果。"""

    args = build_parser().parse_args(argv)
    tools = DemoToolset(args.scenario, approval_decision=args.approval)
    result = PatchFlowWorkflow(tools).run(demo_work_item(args.scenario), trace_id=args.trace_id)
    print(result.to_json())
    return result.exit_code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
