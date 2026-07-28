---
name: knowledge-writeback-memory
description: Write a redacted, replayable MemoryCard from PatchFlow state and Trace. Use when a task reaches a terminal or approval-wait state, including blocked paths that need postmortem evidence.
---

# Write Back Knowledge

## Contract

- Runtime mapping: `knowledge.writeback-memory` version `1.1.0`
- Input: `ContextBundle`
- Output: `MemoryCard`
- Dependency tools: `knowledge.write_memory`, `artifact.put_json`
- Permission: write redacted summaries only; exclude secrets and raw sensitive data

## Workflow

1. Read the final phase, risk, evidence references, and failure reason.
2. Summarize the outcome without rewriting the original Trace.
3. Remove credentials, personal data, and raw business payloads.
4. Persist a digest-backed MemoryCard artifact.
5. On failure, keep the original task result and record a writeback error.

## Validation and recovery

- Verify normal writeback through `test_normal_path_waits_for_human_approval`.
- Target eligible-task writeback rate: `100%`.
- Target detected sensitive-field count: `0`.
- Recovery relies on replay from the external audit store; never mutate original events.
