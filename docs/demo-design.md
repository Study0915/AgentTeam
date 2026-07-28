# PatchFlow 初赛 Demo 设计与验证说明

## 目标与边界

本 Demo 将初赛 PPT 中的“角色、Skill、工具契约、共享状态、Trace、审批与回滚”
落为一个无外部副作用的可运行样例。它证明的是编排和治理链路，不是线上修复效果。

本地适配器只返回固定的脱敏样例，不连接真实 Git、CI、知识库或审批系统；没有真实
凭证，也没有合并、发布和回滚执行方法。后续接入 MCP 时，替换 `adapters.py` 中符合
`contracts.py` 的实现即可，Agent 与 Skill 的输入输出不变。

## AgentTeams-compatible 映射

当前实现是对 AgentTeams 协同能力的本地兼容骨架，不声称已经调用官方 SDK。
`agentteams.py` 显式列出 Team Leader、Worker Identity、共享状态、Human Governance
和审计回放的本地证据与迁移缺口；每次运行会将该映射和 Worker dispatch/handoff
事件写入结果 JSON。

| 角色 | 输入 | 输出 | 边界 |
| --- | --- | --- | --- |
| TeamLeader | ContextBundle | Worker 调度 | 不直接写代码或发布 |
| IntakeAgent | WorkItem | EvidencePack、RiskLevel | 只读，不做根因判断 |
| RCAAgent | EvidencePack、仓库上下文 | Hypothesis、PatchPlan | 不写仓库 |
| PatchAgent | PatchPlan | 隔离分支 PatchDraft | 不合并、不发布 |
| VerificationAgent | PatchDraft、测试计划 | VerificationReport | 失败即阻断 |
| GovernanceAgent | 验证报告、风险等级 | ApprovalRecord、回滚步骤 | 只创建审批建议 |
| AuditAgent | ContextBundle、Trace | 脱敏 MemoryCard | 不改写原始事件 |

## 共享状态与工件

`TaskState` 固定包含 `task_id`、`trace_id`、`phase`、`risk_level`、
`approval_status`、`evidence_refs`、`artifact_refs`、`rollback_point` 和
`failure_reason`。每次阶段变化都追加 `history`，不能覆盖原始迁移记录。

主链路为：

```text
received -> normalized -> analyzed -> planned -> patched -> verifying
                                                               |
                                      +------------------------+------------------+
                                      |                                           |
                              approval_required                              blocked
                                      |
                                  completed
```

`completed` 只代表人工审批记录已落库并生成发布建议，不代表已发布。

## Skill 契约

每个 Skill 在 `skills.py` 中包含版本、用途、输入/输出、调用条件、依赖工具、验证、
失败语义、权限、兼容范围、回滚策略和质量指标；Skill 调用通过
`ExecutionRecorder.skill` 记录。工具调用通过同一 Recorder
记录耗时、状态、错误码、幂等键和证据引用，具备迁移到 MCP 或 OTel exporter 的边界。

初赛实现的 Skill 为：

1. `intake.normalize-evidence`
2. `rca.build-hypothesis`
3. `patch.plan-change`
4. `patch.execute-in-sandbox`
5. `verify.run-quality-gates`
6. `govern.approval-gate`
7. `knowledge.writeback-memory`

## 验收口径

| 场景 | 预期结论 | 关键证据 |
| --- | --- | --- |
| `normal` | 验证通过，等待人工确认 | VerificationReport、ApprovalRecord、Trace |
| `verification_failure` | 阻断审批和发布建议 | failed_checks、QUALITY_GATE_FAILED |
| `missing_input` | 分诊拒绝并请求补充 | INPUT_INCOMPLETE、failure_reason |
| `permission_denied` | 工具调用拒绝并阻断 | PERMISSION_DENIED、错误 Trace |
| `high_risk` | 验证通过但强制人审 | high 风险、回滚步骤、审批状态 |
| `knowledge_unavailable` | 知识检索失败后显式降级 | KNOWLEDGE_UNAVAILABLE、无伪造 Runbook 引用 |

审批请求必须携带 requester；`approve/reject` 还必须携带 reviewer，且 reviewer
不能与 requester 相同。缺少审批主体返回 `APPROVAL_IDENTITY_REQUIRED`，同一主体
自提自批返回 `APPROVAL_SEPARATION_REQUIRED`。RCA 输出两个带证据候选，PatchPlan
明确记录选中项、备选项与降级依赖。

## 质量指标与验收输出

每个 Skill 的运行时 manifest 使用结构化质量指标，包含指标名、计算方式和目标值。
一键验收汇总以下实测值：

- 场景契约通过率；
- Trace、Skill 与工具事件数量；
- 工具调用平均耗时和错误事件数量；
- 审批分支覆盖数量；
- 合并、发布和回滚均未执行的安全断言通过率。

这些指标只衡量本地骨架的契约完整性与治理行为，不代表真实缺陷定位准确率、修复收益
或生产性能。

验证只报告本地演示结果，不外推线上指标；补丁草案也不能表述为“已修复”。
