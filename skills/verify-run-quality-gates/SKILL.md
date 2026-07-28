---
name: verify-run-quality-gates
description: Independently validate a PatchDraft with test, static-analysis, and integrity gates. Use after sandbox generation and before any approval request or release recommendation.
---

# Run Quality Gates

## Contract

- Runtime mapping: `verify.run-quality-gates` version `1.1.0`
- Input: `PatchDraft`
- Output: `VerificationReport`
- Dependency tools: `ci.run_quality_gates`, `artifact.put_json`
- Permission: report only; never alter the patch to make a gate pass

## Workflow

1. Require a sandbox PatchDraft and declared test command.
2. Run every configured gate through the CI contract.
3. Persist checks, failures, evidence references, and duration.
4. Block approval when any required gate fails.
5. Preserve the report and error code for replay.

## Validation and recovery

- Verify with `test_failed_quality_gate_blocks_approval`.
- Target failed-report blocking rate: `100%`.
- Target failed-report false-release rate: `0%`.
- Recovery freezes the draft and retains the verification report.
