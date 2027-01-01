# ADR 0067: Isolate bounded monotone onset placement from production

- Status: accepted
- Date: 2027-01-01
- Issue: #134 / Roadmap #96

## Context

Repeated phrases, quiet entries and breaks can lead to poor positions
even when supplied text is exact. KA09 locks identity and timing gates;
KA02 has synthetic correction contracts, not authorized real evidence.

## Decision

Use a single off-by-default research switch over the unchanged default
alignment, fixed segmentation and durations, with bounded monotone DP
on onset evidence only. Retain exact source order, track, anchors,
baseline review uncertainty and render via existing ASS. Explicitly
fall back on invalid or weak inputs. Compare unchanged default and
fusion off on the identical independently constructed acoustic frame
fixtures; score with KA09 and preserve all failures. No actual fitting,
actual inference or production wiring.

## Consequences

Synthetic mechanics can be verified without private content. Six
cases per arm include two expected rejects; the three feasible
candidate cases did not move and one weak case fell back. There is
no meaningful synthetic gain and old-skill parity is not established;
retain stable. A bounded local shift cannot resolve arbitrary phrase
displacement or duration errors. KA09 must record the negative
disposition, and any real comparison requires separate authorization.