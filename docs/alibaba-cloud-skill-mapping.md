# 阿里云官方 Agent Skills 候选映射

## 目标与边界

PatchFlow 当前未安装、调用或认证任何阿里云官方 Skill。本映射只说明后续受控试点的
必要接入点，不把候选能力写成已实现结果，也不为增加产品数量而引入云资源。

## 选择原则

- 优先只读诊断、日志检索和安全检测；
- 所有写操作继续经过 PatchFlow Governance 与人工审批；
- 官方 Skill 仍通过现有工具契约接入，不绕过 Trace、幂等、权限和失败语义；
- 接入前核对版本、权限、计费、数据边界和退出成本。

## 候选能力

| PatchFlow 环节 | 官方能力候选 | 用途 | 当前状态 |
| --- | --- | --- | --- |
| 日志证据检索 | `alibabacloud-sls-query` | 只读查询与分析 SLS 日志，形成 EvidenceRef | 待接入 |
| 云主机故障定位 | `alibabacloud-ecs-diagnose` | 为 RCA 提供 ECS 诊断证据，不直接修复 | 待接入 |
| Skill 发现 | `alibabacloud-find-skills` | 按具体云场景检索必要 Skill | 仅调研 |
| Skill 供应链安全 | 阿里云 Skills Detection | 上架前扫描危险命令、越权与敏感信息风险 | 待评估 |

## 迁移与验证

接入一个候选 Skill 时，必须新增相应适配器契约测试、权限拒绝测试、超时/限流降级、
脱敏 Trace 和费用上限；只有在受控账号与脱敏样例上复现后，才能在材料中写“已接入”。

参考：

- 阿里云 Agent Skills 门户：https://skills.aliyun.com/
- Agent Skills 结构说明：https://help.aliyun.com/zh/skillsportal/understand-agent-skills
