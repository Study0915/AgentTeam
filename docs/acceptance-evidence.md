# PatchFlow 本地验收证据

## 复现命令

```powershell
cd E:\Internship\infa\AgentTeam
.\scripts\run_acceptance.ps1
```

脚本使用 `E:\Internship\infa\.venv`，先运行全部测试，再运行六个固定场景；完整
状态、Skill 契约、AgentTeams 能力映射、安全断言和 Trace 写入
`.patchflow-run\acceptance\`。

## 2026-07-25 验收快照

- pytest：18 passed；
- `normal`：`approval_required`；
- `verification_failure`：`blocked / QUALITY_GATE_FAILED`；
- `missing_input`：`blocked / INPUT_INCOMPLETE`；
- `permission_denied`：`blocked / PERMISSION_DENIED`；
- `high_risk`：`approval_required`，包含回滚步骤；
- `knowledge_unavailable`：`approval_required`，显式记录降级且不伪造 Runbook 证据；
- `approval_approved`：实名批准，`completed`，只生成发布建议；
- `approval_rejected`：实名拒绝，`blocked / APPROVAL_REJECTED`；
- `approval_anonymous`：匿名批准阻断，`APPROVAL_IDENTITY_REQUIRED`；
- `approval_same_actor`：发起人与审批人相同，`APPROVAL_SEPARATION_REQUIRED`；
- 所有场景：`merge_executed=false`、`publish_executed=false`、
  `rollback_executed=false`。

汇总报告同时输出场景契约通过率、Trace/Skill/工具事件总量、错误事件、平均工具耗时、
审批分支覆盖数和安全断言通过率。

本次实测：契约通过率 `100%`，共 `263` 个 Trace 事件、`60` 次 Skill 事件、`81`
次工具事件、`8` 个错误事件；本地工具平均耗时 `0.012 ms`。耗时仅反映内存适配器，
不得外推真实 MCP 或生产性能。

## 证据边界

这些结果证明本地编排、异常治理、审批语义和 Trace 导出可运行，不证明真实缺陷定位
准确率、生产修复效果或线上稳定性。Repo、CI、Knowledge、Approval 和 Artifact 当前
均为无外部副作用适配器；官方 AgentTeams SDK、真实 MCP、LLM、生产 Git/CI、审批、
发布和回滚尚未接入。
