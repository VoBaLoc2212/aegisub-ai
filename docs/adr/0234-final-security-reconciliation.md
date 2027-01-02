# ADR 0234: Reconcile CodeQL remediation at exact analyzed main

## Context

Roadmap #226 / SEC08 #234 began with 40 default-branch CodeQL alerts at d8d3df2. Six remediation PRs addressed that inventory; an integrated Windows worker lifecycle failure after SEC06 required separate support #241. All 40 were observed Fixed individually at main 987ae21 after fresh support analysis, with zero open/dismissed/new main and exact same query coverage as baseline.

## Decision

Accept the original inventory's remediation evidence at the pinned support-main commit only: individual protected alert observations, exact commits and CI/ADR/CodeQL receipts, unchanged query names and workflow gates, preserved historical failures and deterministic support fix. Publish aggregate evidence without raw traces or private assets. See [final security audit](../ROADMAP226_FINAL_SECURITY_AUDIT.md). Do not count PR-only findings #41/#42 as additional main remediation. Final audit-document PR follows the same merge gates; record postmerge evidence in detached issue comments, not speculative self-referential commit receipts.

## Consequences

All 40 original CodeQL findings are fixed at the observed analyzed main, but no claim of absolute security, separate dependency or secret review, independent pentest, deployed runtime version or model-quality improvement follows. Retain stable model and unchanged frozen holdout. Existing service need not be disrupted; normal restart required to load new Python code if process predates changes. Recheck final main before closing SEC08 and roadmap; future findings require fresh review, not dismissal or gate weakening.
