# ADR 0078: Reversible synthetic update, exact regression gate and durable known-good pointer

- Status: accepted synthetic prototype only; no production activation
- Date: 2027-01-01
- Issue: #113 (F10b/CL12) / Roadmap #96

## Context

An incompatible or interrupted model update must not break editing, active
jobs, saved corrections or offline operation. A lower error rate cannot
justify increased review burden or regression of older skills.
F10a supplies a synthetic signed immutable package but no real release
entitlement; #107/#128 have separate evidence and execution prerequisites.

## Decision

Implement a standalone disposable local mock installation, not the
production setup/worker/catalog. Require explicit check, verified staged
package, current receipt-bound plan, separate activation confirmation,
disk preflight, no pinned jobs and reverified known-good rollback target.
Keep immutable versions and durable accepted version/high-water policy.
Persist active pointer plus pending-health record atomically with a
single-writer lock; simulated health failure restores previous verified
known-good offline, or fails closed if no trusted fallback. Retain
protected edit/receipt/profile/training artifacts and never auto-clean
versions or unknown paths.

Require strict mock proposal/evaluation binding and exact #63/#73
non-regression/meaningful gates, actual per-arm denominators, absolute
workload/resource checks, explicit task guards and older-skill replay
non-regression. Cross-check the legacy float evaluator; missing evidence,
stale parent/withdrawal, failed guard or undefined ratios block. Passing
fixture gate is synthetic review-only and still requires explicit consent
to switch the disposable pointer. No production entitlement. Provide a
keyboard-accessible standalone mock presentation using the same gate,
without connecting it to ordinary Studio startup.

## Consequences

All health, training and provider outcomes are synthetic. Actual signature
verification and local pointer/recovery mechanics are exercised, not
actual loading or OS power-loss durability. Real candidate eligibility,
provider configuration, protected state hardening, fresh measured timing
and older-skill evidence, and separate release approval remain required.
Existing offline setup and serving remain unchanged.
