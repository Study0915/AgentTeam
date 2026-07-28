---
name: rca-build-hypothesis
description: Build and rank multiple evidence-backed root-cause hypotheses from a PatchFlow EvidencePack. Use after intake succeeds and before any patch plan or repository write.
---

# Build RCA Hypotheses

## Contract

- Runtime mapping: `rca.build-hypothesis` version `1.1.0`
- Input: `EvidencePack`
- Output: ranked `Hypothesis[]`
- Dependency tool: `repo.get_context`
- Permission: repository read only; never create a patch

## Workflow

1. Reject an incomplete EvidencePack.
2. Request the minimum authorized repository context.
3. Produce at least two candidates with confidence and `EvidenceRef` values.
4. Rank candidates explicitly and keep uncertainty visible.
5. Return adapter error codes unchanged; do not retry permission failures.

## Validation and recovery

- Verify candidate comparison with `test_multiple_hypotheses_are_ranked_and_recorded`.
- Target evidence coverage across candidates: `100%`.
- Target candidate count: at least `2`.
- No write occurs; rollback is not required.
