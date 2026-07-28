---
name: patch-execute-in-sandbox
description: Create an idempotent PatchDraft only in an isolated PatchFlow workspace. Use after a PatchPlan passes preconditions; never use it to merge, publish, or modify production.
---

# Execute Patch in Sandbox

## Contract

- Runtime mapping: `patch.execute-in-sandbox` version `1.1.0`
- Input: `PatchPlan`
- Output: `PatchDraft`
- Dependency tools: `repo.create_sandbox_patch`, `artifact.put_json`
- Permission: isolated branch only; no main-branch or production write

## Workflow

1. Require a complete PatchPlan and rollback steps.
2. Derive an idempotency key from task and plan identity.
3. Create the draft through the repository adapter.
4. Persist a digest-backed JSON artifact reference.
5. Stop on permission or adapter errors; never retry by widening privileges.

## Validation and recovery

- Verify permission blocking with `test_permission_boundary_is_recorded`.
- Target idempotent consistency: `100%`.
- Target draft artifact completeness: `100%`.
- Recovery freezes the draft and recommends deletion of the isolated branch.
