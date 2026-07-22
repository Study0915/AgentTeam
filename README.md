# PatchFlow AgentTeam

PatchFlow 是面向 GOAI Agent Infra 初赛的本地可运行闭环骨架。代码以
AgentTeams 的 Team/Worker 协同为基点，演示接入分诊、根因定位、修复草案、验证门禁、
人工审批和审计沉淀。它不是生产发布系统：本仓库的本地适配器不访问真实 Git/CI、
不读取凭证、不合并、不发布，也不执行回滚。

## 当前交付边界

- 已实现：结构化 `WorkItem` / `EvidencePack` / `Hypothesis` / `PatchPlan` /
  `VerificationReport` / `ApprovalRecord` / `Trace`。
- 已实现：六个可测试角色：`IntakeAgent`、`RCAAgent`、`PatchAgent`、
  `VerificationAgent`、`GovernanceAgent`、`AuditAgent`，由 `TeamLeader` 编排。
- 已实现：七个带版本、输入输出、失败语义和权限边界的 Skill。
- 已实现：本地可替换 Repo/CI/Knowledge/Approval/Artifact 适配器。
- 未实现：真实 MCP 服务、LLM 调用、生产仓库写入、PR 合并、发布和回滚执行。

## 隔离环境

按照上级仓库 `AGENTS.md`，依赖环境位于工作区根目录 `E:\Internship\infa\.venv`，
不是本仓库内。运行时依赖为 Python 标准库；测试依赖安装在该 `.venv`，缓存位于
`E:\Internship\infa\.cache\pip`。

```powershell
cd E:\Internship\infa
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --cache-dir .cache\pip -r AgentTeam\requirements-dev.txt
```

## 运行 Demo

从 `E:\Internship\infa\AgentTeam` 执行（editable 安装是可选的）：

```powershell
..\.venv\Scripts\python.exe -m pip install -e .
..\.venv\Scripts\python.exe -m patchflow.cli --scenario normal --trace-id trace-demo-001
```

如果只想运行源码而不安装包，可直接使用脚本；脚本会临时设置 `PYTHONPATH`：

也可以使用一键脚本：

```powershell
.\scripts\run_demo.ps1 -Scenario normal
```

输出是 JSON，包含最终状态、共享工件、Trace 和安全断言。正常场景默认停在
`approval_required`，表示“验证通过，等待人工发布确认”；不会自动发布。

## 验收场景

```powershell
# 正常：验证通过，等待人审
.\scripts\run_demo.ps1 -Scenario normal

# 异常：测试失败，阻断审批与发布建议
.\scripts\run_demo.ps1 -Scenario verification_failure

# 边界：输入不完整，拒绝进入 RCA
.\scripts\run_demo.ps1 -Scenario missing_input

# 边界：工具权限不足，记录 PERMISSION_DENIED
.\scripts\run_demo.ps1 -Scenario permission_denied

# 高风险：验证通过但必须人工审批，并预置回滚步骤
.\scripts\run_demo.ps1 -Scenario high_risk
```

人工确认仅改变审批记录，不触发发布：

```powershell
.\scripts\run_demo.ps1 -Scenario high_risk -Approval approve
```

## 测试

```powershell
cd E:\Internship\infa\AgentTeam
..\.venv\Scripts\python.exe -m pytest tests/
```

测试覆盖正常闭环、质量门禁失败、输入不完整、权限拒绝、审批批准和状态 Schema。

## 代码入口

- `src/patchflow/models.py`：共享状态与上下文包。
- `src/patchflow/contracts.py`：可替换工具契约与 Trace。
- `src/patchflow/adapters.py`：无外部副作用的本地适配器。
- `src/patchflow/skills.py`：Skill 契约和实现。
- `src/patchflow/agents.py`：Worker 与 TeamLeader。
- `src/patchflow/workflow.py`：一次闭环的可运行入口。
- `docs/demo-design.md`：输入输出、边界和验证说明。
