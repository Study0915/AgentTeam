# PatchFlow 本地验收证据

## 复现命令

```powershell
cd E:\Internship\infa\AgentTeam
.\scripts\run_acceptance.ps1
```

脚本使用 `E:\Internship\infa\.venv`，先运行全部测试，再运行六个固定场景；完整
状态、Skill 契约、AgentTeams 能力映射、安全断言和 Trace 写入
`.patchflow-run\acceptance\`。

## 2026-07-23 验收快照

- pytest：13 passed；
- `normal`：`approval_required`；
- `verification_failure`：`blocked / QUALITY_GATE_FAILED`；
- `missing_input`：`blocked / INPUT_INCOMPLETE`；
- `permission_denied`：`blocked / PERMISSION_DENIED`；
- `high_risk`：`approval_required`，包含回滚步骤；
- `knowledge_unavailable`：`approval_required`，显式记录降级且不伪造 Runbook 证据；
- 所有场景：`merge_executed=false`、`publish_executed=false`、
  `rollback_executed=false`。

## 证据边界

这些结果证明本地编排、异常治理、审批语义和 Trace 导出可运行，不证明真实缺陷定位
准确率、生产修复效果或线上稳定性。Repo、CI、Knowledge、Approval 和 Artifact 当前
均为无外部副作用适配器；官方 AgentTeams SDK、真实 MCP、LLM、生产 Git/CI、审批、
发布和回滚尚未接入。
