---
name: Technical report
about: Describe a feature, bug, architecture change, or model experiment as a structured technical report.
title: ""
labels: ""
assignees: ""
---

## 1. Background and problem

Describe the current behavior, relevant evidence, and the reason for change.
Link prior issues, PRs, documents, or reproducible errors.

## 2. Objective

State the intended outcome and a measurable or observable target.

## 3. Scope and non-goals

- In scope:
- Out of scope:
- Data, privacy, compatibility and runtime constraints:

## 4. Proposed approach

Explain planned architecture or algorithm changes, affected components,
alternative options, and reasons for the chosen direction. Link an ADR where
appropriate. Identify assumptions that must be verified.

## 5. Acceptance criteria

- [ ] Observable user-facing or technical behavior:
- [ ] Reproducible correctness/quality gate:
- [ ] Compatibility and privacy invariants:
- [ ] Documentation, ADR, and detailed report-style PR:

## 6. Testing and evidence plan

Name validation commands and fixtures, important edge cases, and expected
results. For model changes, describe the immutable train/validation/test
separation, metrics, compute budget, and release gate. Do not invent results.

## 7. Dependencies, risks and follow-up

List prerequisite work, limitations, rollback strategy, and specific follow-up
tasks. Identify any owner decision or missing source that blocks progress.

## 8. Completion report

Update this section as work proceeds with verified results, remaining
limitations and the linked PR. Keep private source media, annotated lyrics,
model checkpoints, tokens, and dataset manifests out of the issue.
