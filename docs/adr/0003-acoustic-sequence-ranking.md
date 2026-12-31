# ADR 0003: Bounded train-only acoustic sequence ranking

Status: Accepted as opt-in experimental tooling; candidate not selected.

## Context

Hard-example oversampling did not improve the V4 whole-song decoder.
The acoustic model must distinguish similar wrong and correct text rather
than just optimize a recognition loss on reference windows.

## Decision

Use actual distinct frozen-parent CTC hypotheses on the same trusted
training audio as hard negatives. Rank normalized CTC probabilities
against supplied reference text with a bounded margin auxiliary loss.
Cap deterministic selected training pairs at 20%; retain standard
CTC and timing, exclude unreliable timing/transcript-only negatives,
and record source and plan provenance. Validation selection remains
separate and no exploratory candidate scores the test.

## Consequences

The first run does not improve whole-song CER or aggregate safety versus
run1. Preserve the optional code and separate rejected checkpoint;
do not deploy. Two distinct objective experiments have plateaued.
The next owner-authorized phase audits larger, diverse local training
sets with fixed heldout partition identities.
