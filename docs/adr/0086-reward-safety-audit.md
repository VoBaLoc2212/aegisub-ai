# ADR 0086: Block actual reward fitting after conditional synthetic safety audit

- Status: accepted
- Date: 2027-01-01
- Issue: #110 / Roadmap #96

## Context

F6 has no measured supervised control or real approved targets.
F8's synthetic ranker damages correct incumbents; no real explicit
preferences. F7 independently excludes all unvalidated AI reviewers.
Lower CHECK or a favorable scalar can hide damaged subtitles.

## Decision

Define a versioned, synthetic-only reward card, immutable candidate
content/rest/lock/clock constraints and rejection before scoring.
Never reward fewer CHECK flags, missing units, extra lines, changed
text, invalid durations or cosmetic preferences. Use a conservative
interpretable proxy from independent synthetic onset/release frames
and movement penalty, compare to keep-incumbent, hold hypothetical
human labels outside inference inputs. Exclude inactive/withdrawn,
reference-exposed, unvalidated AI and external evidence. Do not
implement learned reward, provider, optimizer or policy update.

## Consequences

18 adversarial proposals rejected before numeric reward, three
neutral, two abstained, five toy scored. An otherwise feasible proxy
preference harms one known hypothetical incumbent-preferred case;
coverage and uncertainty gates fail, no actual unseen support.
Human preference reward deferred, corrections only potential
separately admitted supervised targets, deterministic diagnostics
advisory, style/activity excluded, AI blocked. Actual RLHF/RLAIF
and model/serving changes remain no-go. Preserve stable and require
independently authorized real human evidence, measured controls,
calibration, withdrawal and task-specific safety review before
reconsidering.