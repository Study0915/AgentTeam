---
name: govern-approval-gate
description: Create a governed approval record with requester identity, independent reviewer, rollback steps, and audit evidence. Use only after quality gates pass; never publish, merge, or execute rollback.
---

# Apply Approval Gate

## Contract

- Runtime mapping: `govern.approval-gate` version `1.1.0`
- Input: `VerificationReport`, `RiskLevel`, requester identity
- Output: `ApprovalRecord`
- Dependency tools: `approval.request_approval`, `artifact.put_json`
- Permission: create a decision record only

## Workflow

1. Require a passed VerificationReport and non-empty requester identity.
2. Keep pending requests separate from explicit approve or reject decisions.
3. Require a reviewer for approve or reject.
4. Reject reviewer equal to requester with `APPROVAL_SEPARATION_REQUIRED`.
5. Persist reviewer, requester, reason, risk, and rollback steps.
6. Generate only a release recommendation; execute no high-risk action.

## Validation and recovery

- Verify anonymous, same-actor, approved, and rejected paths in `test_workflow.py`.
- Target illegal-approval rejection rate: `100%`.
- Target approval-record completeness: `100%`.
- Rejection or timeout freezes the task and preserves Trace.
