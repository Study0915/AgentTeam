"""初赛本地适配器。

适配器模拟 Git、CI、审批、知识库和工件存储的契约，不访问真实仓库、生产环境或
外部凭证。迁移到 MCP 时只替换本文件的实现，Agent/Skill 的 Schema 保持不变。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .contracts import (
    ApprovalTool,
    ArtifactTool,
    CITool,
    KnowledgeTool,
    OperationResult,
    RepoTool,
    digest_payload,
)
from .models import ApprovalStatus, EvidenceRef


SCENARIOS = {
    "normal",
    "verification_failure",
    "high_risk",
    "missing_input",
    "permission_denied",
    "knowledge_unavailable",
}


@dataclass
class LocalRepoAdapter(RepoTool):
    """只读仓库上下文和隔离补丁草案适配器。"""

    scenario: str
    created_patches: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get_context(self, task_id: str, query: str) -> OperationResult[dict[str, Any]]:
        """返回固定的最小仓库上下文。"""

        if self.scenario == "permission_denied":
            return OperationResult.failure(
                "PERMISSION_DENIED",
                "本地演示适配器拒绝读取未授权仓库上下文",
            )
        return OperationResult.success(
            {
                "repository": "demo/patchflow-sample",
                "base_branch": "main",
                "query": query,
                "files": ["src/feature_flags.py", "tests/test_feature_flags.py"],
                "test_command": "python -m pytest tests/test_feature_flags.py",
            }
        )

    def create_sandbox_patch(
        self,
        task_id: str,
        plan: dict[str, Any],
        idempotency_key: str,
    ) -> OperationResult[dict[str, Any]]:
        """在内存中生成补丁草案，绝不写入主干或执行发布。"""

        if self.scenario == "permission_denied":
            return OperationResult.failure(
                "PERMISSION_DENIED",
                "当前身份无权创建隔离分支",
                idempotency_key=idempotency_key,
            )
        if idempotency_key in self.created_patches:
            return OperationResult.success(
                self.created_patches[idempotency_key],
                idempotency_key=idempotency_key,
            )
        value = {
            "branch_name": f"sandbox/patchflow-{task_id}",
            "diff_summary": "在 feature_flags.py 中增加空值保护并补充回归用例",
            "files_changed": list(plan["files"]),
            "patch_digest": digest_payload({"task_id": task_id, "plan": plan}),
            "applied_in_sandbox": True,
        }
        self.created_patches[idempotency_key] = value
        return OperationResult.success(value, idempotency_key=idempotency_key)


@dataclass
class LocalCIAdapter(CITool):
    """返回可重复的质量门禁结果。"""

    scenario: str

    def run_quality_gates(
        self,
        task_id: str,
        patch: dict[str, Any],
        test_command: str,
    ) -> OperationResult[dict[str, Any]]:
        """模拟单测、静态检查与补丁完整性检查。"""

        if self.scenario == "permission_denied":
            return OperationResult.failure("PERMISSION_DENIED", "当前身份无权触发 CI 门禁")
        passed = self.scenario != "verification_failure"
        checks = {
            "unit_tests": "passed" if passed else "failed",
            "static_analysis": "passed",
            "patch_integrity": "passed",
        }
        failed_checks = [] if passed else ["unit_tests"]
        return OperationResult.success(
            {
                "passed": passed,
                "checks": checks,
                "failed_checks": failed_checks,
                "test_command": test_command,
                "report_url": f"local://ci/{task_id}",
            }
        )


@dataclass
class LocalApprovalAdapter(ApprovalTool):
    """幂等审批请求适配器，支持演示时传入人工决策。"""

    decision: str = "pending"
    reviewer: str | None = None
    requests: dict[str, dict[str, Any]] = field(default_factory=dict)

    def request_approval(
        self,
        task_id: str,
        risk_level: str,
        requester: str,
        summary: str,
        rollback_steps: list[str],
    ) -> OperationResult[dict[str, Any]]:
        """创建审批请求；不调用发布、合并或回滚接口。"""

        key = f"approval:{task_id}"
        if key in self.requests:
            return OperationResult.success(self.requests[key], idempotency_key=key)
        if not requester.strip():
            return OperationResult.failure(
                "REQUESTER_IDENTITY_REQUIRED",
                "审批请求必须提供发起主体",
                idempotency_key=key,
            )
        status = {
            "pending": ApprovalStatus.PENDING.value,
            "approve": ApprovalStatus.APPROVED.value,
            "reject": ApprovalStatus.REJECTED.value,
        }.get(self.decision, ApprovalStatus.PENDING.value)
        if status != ApprovalStatus.PENDING.value and not self.reviewer:
            return OperationResult.failure(
                "APPROVAL_IDENTITY_REQUIRED",
                "批准或拒绝必须提供独立人工审批主体",
                idempotency_key=key,
            )
        if status != ApprovalStatus.PENDING.value and self.reviewer == requester:
            return OperationResult.failure(
                "APPROVAL_SEPARATION_REQUIRED",
                "审批主体不能与发起主体相同",
                idempotency_key=key,
            )
        value = {
            "approval_id": key,
            "status": status,
            "requester": requester,
            "reviewer": self.reviewer if status != "pending" else None,
            "summary": summary,
            "risk_level": risk_level,
            "rollback_steps": list(rollback_steps),
        }
        self.requests[key] = value
        return OperationResult.success(value, idempotency_key=key)


@dataclass
class LocalKnowledgeAdapter(KnowledgeTool):
    """本地可替换知识检索和复盘写回适配器。"""

    scenario: str = "normal"
    memories: list[dict[str, Any]] = field(default_factory=list)

    def retrieve(self, query: str) -> OperationResult[list[dict[str, Any]]]:
        """返回脱敏的演示 Runbook 条目。"""

        if self.scenario == "knowledge_unavailable":
            return OperationResult.failure("KNOWLEDGE_UNAVAILABLE", "知识库暂时不可用")

        return OperationResult.success(
            [
                {
                    "title": "空值保护修复 Runbook",
                    "snippet": "先补充回归测试，再在隔离分支生成补丁草案。",
                    "source": "local://runbook/nullable-guard",
                    "score": 0.91,
                }
            ]
        )

    def write_memory(self, task_id: str, card: dict[str, Any]) -> OperationResult[dict[str, Any]]:
        """写入不含密钥和原始敏感数据的复盘卡。"""

        memory = {
            "memory_id": f"memory:{task_id}",
            "task_id": task_id,
            "summary": card["summary"],
            "outcome": card["outcome"],
            "tags": list(card.get("tags", [])),
        }
        self.memories.append(memory)
        return OperationResult.success(memory)


@dataclass
class LocalArtifactAdapter(ArtifactTool):
    """内存工件存储，返回稳定 digest 和 local URI。"""

    artifacts: dict[str, dict[str, Any]] = field(default_factory=dict)

    def put_json(
        self,
        task_id: str,
        kind: str,
        payload: dict[str, Any],
    ) -> OperationResult[EvidenceRef]:
        """保存 JSON 摘要并按内容去重。"""

        digest = digest_payload(payload)
        artifact_id = f"{kind}:{task_id}:{digest[:12]}"
        self.artifacts.setdefault(artifact_id, payload)
        ref = EvidenceRef(
            artifact_id=artifact_id,
            kind=kind,
            uri=f"local://artifacts/{artifact_id}",
            digest=digest,
        )
        return OperationResult.success(ref, evidence_refs=[ref])


@dataclass
class DemoToolset:
    """一次本地演示所需的全部可替换适配器。"""

    scenario: str
    approval_decision: str = "pending"
    approval_reviewer: str | None = None

    def __post_init__(self) -> None:
        """构造各工具适配器。"""

        if self.scenario not in SCENARIOS:
            raise ValueError(f"未知演示场景: {self.scenario}")
        self.repo = LocalRepoAdapter(self.scenario)
        self.ci = LocalCIAdapter(self.scenario)
        self.approval = LocalApprovalAdapter(
            self.approval_decision,
            reviewer=self.approval_reviewer,
        )
        self.knowledge = LocalKnowledgeAdapter(self.scenario)
        self.artifact = LocalArtifactAdapter()
