---
name: patch-plan-change
description: Compare ranked root-cause hypotheses and create a reversible PatchPlan with tests, alternatives, and degraded dependencies. Use after RCA and before sandbox patch generation.
---

# Plan Patch Change

## Contract

- Runtime mapping: `patch.plan-change` version `1.1.0`
- Input: ranked `Hypothesis[]`
- Output: `PatchPlan`
- Dependency tool: `knowledge.retrieve`
- Permission: plan only; do not change a repository

## Workflow

1. Require at least one evidence-backed candidate.
2. Select the strongest candidate and record every alternative considered.
3. Retrieve optional Runbook evidence through the knowledge contract.
4. If retrieval fails, record the error code in `degraded_dependencies` and continue safely.
5. Include an isolated test command, risk level, rollback steps, and rollback point.

## Validation and recovery

- Verify degradation with `test_knowledge_failure_degrades_without_fake_evidence`.
- Target candidate-comparison coverage: `100%`.
- Target dependency-failure marking: `100%`.
- Recovery freezes the plan and retains Trace; it never fabricates Runbook evidence.
