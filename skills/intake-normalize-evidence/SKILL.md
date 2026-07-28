---
name: intake-normalize-evidence
description: Normalize Issue, log, CI, test, or feedback signals into a complete, deduplicated EvidencePack. Use at the start of a PatchFlow defect task before repository access or root-cause analysis.
---

# Normalize Evidence

## Contract

- Runtime mapping: `intake.normalize-evidence` version `1.1.0`
- Input: `WorkItem`
- Output: `EvidencePack`
- Dependency tools: none
- Permission: read input only; do not modify tickets or external systems

## Workflow

1. Require `task_id`, source, title, and either description or signals.
2. Normalize signal labels without inventing missing facts.
3. Build a stable duplicate key from normalized content.
4. Classify risk from declared metadata; keep unknown values conservative.
5. Return structured missing fields and `INPUT_INCOMPLETE` when the contract fails.

## Validation and recovery

- Verify with `test_missing_input_is_rejected_before_rca`.
- Target evidence completeness: `100%`.
- Target duplicate-key stability across identical reruns: `100%`.
- This Skill performs no write, so rollback is not required.
