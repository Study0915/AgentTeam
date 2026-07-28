"""可替换工具契约、调用结果和 Trace 记录。"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Generic, Protocol, TypeVar

from .models import ApprovalStatus, EvidenceRef


T = TypeVar("T")


@dataclass
class OperationResult(Generic[T]):
    """Skill 或工具调用的统一结果，兼容 MCP 的 isError 语义。"""

    ok: bool
    value: T | None = None
    error_code: str | None = None
    error_message: str | None = None
    evidence_refs: list[EvidenceRef] = field(default_factory=list)
    idempotency_key: str | None = None

    @property
    def is_error(self) -> bool:
        """返回 MCP 风格的错误标记。"""

        return not self.ok

    @classmethod
    def success(
        cls,
        value: T,
        *,
        evidence_refs: list[EvidenceRef] | None = None,
        idempotency_key: str | None = None,
    ) -> "OperationResult[T]":
        """构造成功结果。"""

        return cls(
            ok=True,
            value=value,
            evidence_refs=evidence_refs or [],
            idempotency_key=idempotency_key,
        )

    @classmethod
    def failure(
        cls,
        error_code: str,
        error_message: str,
        *,
        evidence_refs: list[EvidenceRef] | None = None,
        idempotency_key: str | None = None,
    ) -> "OperationResult[T]":
        """构造可审计失败结果。"""

        return cls(
            ok=False,
            error_code=error_code,
            error_message=error_message,
            evidence_refs=evidence_refs or [],
            idempotency_key=idempotency_key,
        )

    def to_dict(self) -> dict[str, Any]:
        """返回 JSON 友好的结果摘要。"""

        return {
            "ok": self.ok,
            "isError": self.is_error,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
            "idempotency_key": self.idempotency_key,
        }


class RepoTool(Protocol):
    """代码仓工具契约，不包含合并、发布或回滚执行方法。"""

    def get_context(self, task_id: str, query: str) -> OperationResult[dict[str, Any]]:
        """读取最小仓库上下文。"""

    def create_sandbox_patch(
        self,
        task_id: str,
        plan: dict[str, Any],
        idempotency_key: str,
    ) -> OperationResult[dict[str, Any]]:
        """只在隔离环境创建补丁草案。"""


class CITool(Protocol):
    """CI/测试工具契约。"""

    def run_quality_gates(
        self,
        task_id: str,
        patch: dict[str, Any],
        test_command: str,
    ) -> OperationResult[dict[str, Any]]:
        """运行验证门禁并返回报告摘要。"""


class ApprovalTool(Protocol):
    """审批工具契约，只创建审批请求，不直接发布。"""

    def request_approval(
        self,
        task_id: str,
        risk_level: str,
        requester: str,
        summary: str,
        rollback_steps: list[str],
    ) -> OperationResult[dict[str, Any]]:
        """创建或查询幂等审批请求。"""


class KnowledgeTool(Protocol):
    """知识检索与复盘写回契约。"""

    def retrieve(self, query: str) -> OperationResult[list[dict[str, Any]]]:
        """读取脱敏知识条目。"""

    def write_memory(self, task_id: str, card: dict[str, Any]) -> OperationResult[dict[str, Any]]:
        """写入脱敏复盘卡。"""


class ArtifactTool(Protocol):
    """工件存储契约。"""

    def put_json(
        self,
        task_id: str,
        kind: str,
        payload: dict[str, Any],
    ) -> OperationResult[EvidenceRef]:
        """写入可追溯 JSON 工件。"""


@dataclass
class AuditEvent:
    """一次 Skill、工具或状态相关执行事件。"""

    trace_id: str
    task_id: str
    kind: str
    agent: str
    operation: str
    status: str
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    duration_ms: float
    error_code: str | None = None
    evidence_refs: list[EvidenceRef] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        """返回 Trace 事件。"""

        return {
            "trace_id": self.trace_id,
            "task_id": self.task_id,
            "kind": self.kind,
            "agent": self.agent,
            "operation": self.operation,
            "status": self.status,
            "input_summary": dict(self.input_summary),
            "output_summary": dict(self.output_summary),
            "duration_ms": round(self.duration_ms, 3),
            "error_code": self.error_code,
            "evidence_refs": [ref.to_dict() for ref in self.evidence_refs],
            "timestamp": self.timestamp,
        }


class AuditSink:
    """内存 Trace Sink，生产环境可替换为 OTel exporter 或审计存储。"""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> None:
        """追加不可变事件。"""

        self.events.append(event)

    def to_list(self) -> list[dict[str, Any]]:
        """返回 Trace 事件列表。"""

        return [event.to_dict() for event in self.events]


def _safe_value_summary(value: Any) -> dict[str, Any]:
    """生成不展开正文和凭证的输出摘要。"""

    if isinstance(value, dict):
        return {"type": "object", "keys": sorted(str(key) for key in value.keys())}
    if isinstance(value, list):
        return {"type": "array", "length": len(value)}
    if value is None:
        return {"type": "null"}
    return {"type": type(value).__name__}


class ExecutionRecorder:
    """统一记录 Skill 与外部工具调用的耗时、错误与证据。"""

    def __init__(self, trace_id: str, task_id: str, sink: AuditSink) -> None:
        self.trace_id = trace_id
        self.task_id = task_id
        self.sink = sink

    def call(
        self,
        *,
        agent: str,
        operation: str,
        fn: Callable[[], OperationResult[T]],
        input_summary: dict[str, Any],
    ) -> OperationResult[T]:
        """调用适配器并记录标准事件。"""

        started = time.perf_counter()
        try:
            result = fn()
        except Exception as exc:  # pragma: no cover - 防御性边界
            result = OperationResult.failure("ADAPTER_EXCEPTION", str(exc))
        duration_ms = (time.perf_counter() - started) * 1000
        self.sink.append(
            AuditEvent(
                trace_id=self.trace_id,
                task_id=self.task_id,
                kind="tool",
                agent=agent,
                operation=operation,
                status="success" if result.ok else "error",
                input_summary=input_summary,
                output_summary=result.to_dict(),
                duration_ms=duration_ms,
                error_code=result.error_code,
                evidence_refs=result.evidence_refs,
            )
        )
        return result

    def event(
        self,
        *,
        agent: str,
        operation: str,
        status: str,
        details: dict[str, Any],
    ) -> None:
        """记录不触发工具调用的编排、交接或治理事件。"""

        self.sink.append(
            AuditEvent(
                trace_id=self.trace_id,
                task_id=self.task_id,
                kind="orchestration",
                agent=agent,
                operation=operation,
                status=status,
                input_summary=details,
                output_summary={"recorded": True},
                duration_ms=0.0,
            )
        )

    def skill(
        self,
        *,
        agent: str,
        operation: str,
        fn: Callable[[], OperationResult[T]],
        input_summary: dict[str, Any],
    ) -> OperationResult[T]:
        """执行并记录 Skill。"""

        started = time.perf_counter()
        try:
            result = fn()
        except Exception as exc:  # pragma: no cover - 防御性边界
            result = OperationResult.failure("SKILL_EXCEPTION", str(exc))
        duration_ms = (time.perf_counter() - started) * 1000
        self.sink.append(
            AuditEvent(
                trace_id=self.trace_id,
                task_id=self.task_id,
                kind="skill",
                agent=agent,
                operation=operation,
                status="success" if result.ok else "error",
                input_summary=input_summary,
                output_summary=result.to_dict(),
                duration_ms=duration_ms,
                error_code=result.error_code,
                evidence_refs=result.evidence_refs,
            )
        )
        return result


def digest_payload(payload: Any) -> str:
    """计算工件摘要，避免把原始正文写入 Trace。"""

    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
