# KA02: Synthetic karaoke unit-correction dataset contract

Status: **synthetic task projection only; no real correction dataset or
training authorization**. Issue #132 / Roadmap #96. Depends on KA01 (#130),
KA09 protocol lock (#131), F1b (#99) and the merged F5 admission core
(#105). This task never reads actual media, features, checkpoints, user
feedback, private training corpus, validation or frozen test set. No
feature extraction, fitting, score against actual music, transfer or
production model/serving change.

## Why two gates are necessary

#99 compares immutable AI and editable revisions with explainable line
relations. Its current F0 projections are scope-specific and unpaired,
not verified acoustic references. #105 (F5) independently verifies
consent, producer, authority/body, paired provenance, recording-family
splits, scope, clocks, acoustic descriptors, moderation, duplicates,
conflicts, withdrawal and supersession. It is the sole general admission
gate; KA02 does not repeat or replace that eligibility policy.

The KA02 module calls actual F5 build_manifest on supplied synthetic
authority and submissions. Missing F5 is a hard failure. Positive F5
task status is necessary but insufficient: a karaoke target must have
an independently bound exact positional unit map. No caller-supplied
"approved" boolean or hash string is sufficient. Current real #120,
#125, #126 and #127 producer receipts are not wired; missing or
unverified producers/evidence fail closed. Existing local MVP reviews
cannot silently become labels. All positive fixture permissions are
invented for mechanics and are not actual user consent.

## Numeric source and relation contract

The pure module aegisub_ai.v2.ka02_unit_dataset exposes
source_layout(reference, family=..., track=..., decoder_receipt=...,
locked_cuts=...). It transforms a deliberately constructed KA01/KA09
synthetic reference with ordered line and unit IDs into a numeric-only
independent source registry entry:

| Field | Meaning |
|---|---|
| schema/evidence | ka02-source-layout-v1 / synthetic |
| recording_id, family | synthetic recording ID, F0/F5 synthetic family digest; one distinct recording identity/clock per family entry |
| clock | exact F5 recording receipt, duration in cs, audio track, time base cs, zero offset and decoder receipt |
| family_lyric_receipt | canonical family-level normalized positional layout, including explicit locked cuts |
| normalization_receipt | exact KA01 normalization/layout receipt |
| source_revision | canonical numeric source revision bound to recording clock and source rows |
| lines | exact ordered source rows l1, l2... with units l1:u1... in recording order |

Each source line contains start/end integer centiseconds, optional exact
line/unit anchors, global half-open normalized **source unit ordinal**
range source_span, normalized code-point length, synthetic normalized-text
receipt and locked cuts. Each unit contains stable ID, half-open
normalized **line-relative character span**, boolean rest and positive,
contained monotone time interval. Character ranges tile the line exactly.
An empty explicit rest may have zero lexical width but positive timing;
spoken units have positive lexical width. The original text is not in
this registry or output records, only a synthetic receipt to verify
explicitly text-scoped payloads. Japanese reading is separate from
original surface under KA01; no inverse reading is invented. No timing
is inferred merely from text, ID or title.

unit_mapping(layout, line_id, after, relation, status, sustain)
creates a synthetic candidate descriptor, not an approval. It requires
one exact positional source line, family, source revision and global/
source-local ranges, relation/certainty, corrected numeric structure,
and optional separately annotated sustain class. A trusted F5 binding
must carry the canonical digest of this exact descriptor as
unit_alignment_receipt, exact family map and normalization receipts,
identical source/reference clock and source-unit ordinal range.
Provenance must agree with source/edited revision, family, track and
decoder. KA02 verifies F5 body receipt and exact selected timing/text
payload; it does not trust a UI-supplied after side alone.
A corrected line cannot overlap a neighboring unchanged source line.
Source locks remain exact. Changed unit structures use proposal IDs
(l1:p...), never an existing source unit ID for a different span/rest.
One-to-one retains all source IDs and exact character spans.

Visible relations include one_to_one, unit_split, unit_merge, unit_recut,
rest_change, repeat_ambiguous, omission, insertion, unmatched, line_split
and line_merge. Position, not equal lyric text, distinguishes repeated
valid source rows. Unresolved row splits, merges, insertions, omissions,
unmatched or ambiguous repeat relations stay unresolved, with no
fabricated positive label. This v1 supports one source line;
multi-line verification needs future #126 and a reviewed schema extension.
For text scope verify exact normalized before/after string is unchanged
and each unit's characters/rest match its span. Text-only segmentation
after spans are untimed; time values are null in its mapping and omitted
from its task view. Timing-only maps contain no lyrics or raw text.

## Task-scoped decision table

All routes require F5 eligibility and exact unit map. These are
synthetic mechanics routes, not permission to fit. No examples from
history, drafts, original AI, personal style, revoked, held-out, unpaired,
conflicted or unsupported records.

| View | F5 gate | Extra KA02 requirement |
|---|---|---|
| alignment / KA03 (#134) | acoustic_timing | same source unit IDs/text/rest; exact scoped before/after times, legal monotone spans and locks |
| duration / KA04 (#133) | acoustic_timing | alignment constraints plus unchanged line bounds and explicit rest timings |
| sustain / KA05 (#138) | acoustic_timing | alignment constraints plus independently annotated held/repeated/silence on an existing spoken unit; uncertain or absent abstains |
| pause / KA06 (#136) | acoustic_timing | positive timed explicit rest change or existing rest timing correction; inserted rest uses proposal ID |
| segmentation / KA07 (#135) | text_only | exact conserved normalized content and explicitly changed unlocked cuts; no rest-altering split/merge |

Acoustic descriptor and scope come from F5 (authorized synthetic
features/audio, exact track/recording/decoder/timebase, extractor and
frame support); waveform preview, missing/deleted acoustic receipt
or incompatible clock cannot qualify. No actual acoustic bytes or
arrays in this label manifest. Future #127 must independently verify
real content, extractor, expiry/deletion and authorization. Sustain
classes are separate fixture annotations, never inferred from long
duration; future actual labels need verified annotation and consent.
F5 timing agreement is insufficient for opposing sustain labels:
independently verified duplicates carrying contradictory annotations
quarantine sustain for both, while the single F5 timing target remains.
Missing/uncertain annotations are not extra votes; a duplicate cannot
replace a missing/invalid chosen F5 mapping.

F5 chooses one generic target per family/normalized source range/task
using independent authority. KA02 preserves that winner, never elects
duplicates, including manual/import. Distinct source rows in one
recording supply distinct targets, still one independent group.
Unequal/overlapping timing or cut labels remain F5 conflicts.
Duration rejects line-bound or explicit-rest changes. Added rests
and changed cuts are suggestion_only, never bypassing KA09's fixed
identity/lock gates. KA07 additionally enforces legal grapheme cuts;
KA02 records reviewed code-point positions, not a new tokenizer.

## Manifest and read-only downstream interface

The fixture generator accepts no input paths and does not load files,
audio, models, datasets or feedback stores. It constructs invented F0
records, F5 authority, numeric layouts and mappings:

    from aegisub_ai.v2.ka02_fixtures import fixture_inputs
    from aegisub_ai.v2.ka02_unit_dataset import build_unit_manifest, read_task
    data = fixture_inputs()
    args = tuple(data[k] for k in (
        "submissions", "authority", "mappings", "source_layouts"))
    manifest = build_unit_manifest(*args)
    view = read_task(manifest, "duration", *args)

build_unit_manifest recomputes actual F5 and validates mappings.
Result has manifest (ka02-unit-manifest-v1, synthetic_only,
training_allowed false, F5/source/mapping registry receipts, entries),
manifest_receipt and aggregate report. Each input gets exactly one
disposition per task (eligible, duplicate, quarantined, blocked,
excluded, not_applicable), reason and one scope-minimized example or
null. Examples contain synthetic recording, family, source line/unit
IDs, source/edited revisions, track, timebase, normalized source unit
and character ranges, relation, locks, scopes, binding/label/map
evidence receipts. Acoustic timing views contain exact original/
corrected line and unit bounds, rest flags, clock and authorized
synthetic descriptor; timing-only records carry no raw text.
Segmentation views contain before/after cuts and numeric structures
only, not raw text, timestamp payload, clock or acoustic descriptor.
Every example sets evidence_status synthetic_verified and
training_authorized false. These identifiers/receipts are synthetic;
never publish actual contributor IDs, timing, text or raw digests.

read_task(previous, task, submissions, current_authority, mappings,
source_layouts) checks previous canonical digest, rebuilds from fresh
authority and rejects any changed receipt (changed_rebuild_required).
No stale label is used after withdrawal, consent, evidence or mapping
change. Rebuild/review is explicit; a distinct independently consented
F5 event may still be eligible on a new manifest after another event's
withdrawal, but old manifest is invalidated. Tampered manifests or
missing F5 refused. Returns defensive copy, no fitting permission or
writes. Noncanonical/budget-invalid or corrupt registry fails closed.

The fixture generator includes invented reference objects for synthetic
unit tests. These are target fixtures, not inference input or oracle.
#133/#134/#138/#136 must independently construct acoustic stimuli
without reading corrected target timing at inference; #135 suggestions
remain reversible, #131 pre-outcome protocol lock unchanged.

## Exact synthetic results

34 submissions, 30 structurally mapped source line references,
58 source unit references, 25 distinct mapped families and four
unattributed inputs (three nonlabel observations and unavailable
mapping). Source-reference occurrences include excluded/duplicate
rows, not independent training samples. A family with multiple
dispositions has one reporting primary (eligible > quarantined >
blocked > duplicate > excluded > not_applicable); each record's reason
remains visible. Task dispositions reconcile to all 34 inputs,
mapped references to 30/58, family primary counts to 25.

| Task | Eligible examples | Eligible families | Eligible source units | Label targets | Duplicate | Quarantined | Blocked | Excluded | Not applicable |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Alignment | 8 | 7 | 17 | 17 unit intervals | 2 | 11 | 3 | 5 | 5 |
| Duration | 6 | 5 | 12 | 12 spoken intervals | 2 | 11 | 5 | 5 | 5 |
| Sustain | 3 | 2 | 6 | 3 annotations | 1 | 13 | 7 | 5 | 5 |
| Pause | 2 | 2 | 5 | 2 rest targets | 0 | 11 | 3 | 5 | 13 |
| Segmentation | 2 | 2 | 3 | 2 changed cuts | 0 | 11 | 0 | 5 | 16 |

Manifest SHA-256: dbaa157f6a4a420a0f838a2461c079eb79aa3a247ebd1850c9ee7834b831d0e1

Identical independently regenerated and reordered inputs yield the
same digest. Held-out collision, shifted recording, unpaired,
missing/deleted evidence, incompatible feature clock, unknown producer,
withdrawn, missing unit map, ambiguous repeating lines, omission/
unmatched, locked anchors/cuts, conflicting timing and alternate cuts
all remain noneligible. Repeated save/import yields one timing vote;
contradictory sustain annotations preserve that timing vote but neither
sustain label. Rest insertion and existing rest retime remain explicit.
Positive families are entirely invented; no actual eligibility.

An additional test uses the actual checked-in #99 F0 local-only/unpaired
projection, zero KA samples. Another transforms KA01 anchored_gap
l1/l1:u1/l1:u2 into exact numeric 3..155 cs anchored layout.
Tampered mapping receipt, forged binding with contradictory exact F0
payload, source-ID reuse, neighboring line overlap, unresolved row
split, withdrawal and stale/tampered manifest refused.

## Reproduction and handoff

Run after merged #105 in the same checkout:

    python -m unittest discover -s tests -p test_ka02_unit_dataset.py -v
    python -m aegisub_ai.v2.ka02_fixtures
    python -m aegisub_ai.v2.ka02_fixtures --view duration

Default CLI prints aggregate counts/receipt; --view prints a selected
synthetic-only projection. No input path, disk dataset scan or fitting.
Local 12 focused tests pass with exact merged F5 source (main a4a3153)
loaded read-only into isolated KA02 worktree before integration;
ordinary commands run after rebase. Public aggregate fixture contains
only synthetic counts. Actual producer/evidence integration, owner-
authorized fitting, paired family measurement and serving decisions
remain separate. Preserve 108 train pairs/104 groups, 12 validation,
12 frozen test, stable existing model and no frozen scoring.
