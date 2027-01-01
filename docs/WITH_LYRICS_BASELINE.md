# KA01: With Lyrics comparator and input contract

Status: **synthetic comparator frozen; no real-data performance result**.

Issue #130 / Roadmap #96. Source entry point is
[01be181](https://github.com/VoBaLoc2212/auto-subtitle-timing/commit/01be1810951e774a4e21bc06721c6ce9edd9d231).
This specification records the existing implementation, not a candidate.
The stable Timing V2 behavior, local models, legacy jobs and API/CLI remain
unchanged. No recognition training, private data, frozen holdout, checkpoint
load, provider call or rollout is authorized or performed.

## End-to-end contract

1. Studio's TXT importer (frontend/studio.js readLyrics) decodes bounded
   UTF-8, strips an optional BOM and assigns the exact decoded text to the
   lyrics field. Paste uses the same field. submit trims the outer whitespace,
   rejects blank/oversize lyrics before upload, validates selected audio track,
   and always sends mode align_romaji, lyrics_format, timing_model,
   manual_fusion, track, device, and karaoke=false. The API also accepts a
   direct UTF-8 TXT multipart field; unlike the Studio submit trim, that
   transport retains outer whitespace in its job input. The synthetic receipt
   records the exact source supplied to each tested transport.
2. The /api/v1/subtitles/jobs handler validates lyrics vs mode, stores media
   and lyrics in an isolated job, and captures the track and model ID in
   params. The worker resolves the Timing V2 checkpoint, hashes its bytes, and
   normalizes each nonblank source row (worker.normalize_lyrics). Romaji
   remains original case, punctuation, internal spaces and pipes; Japanese or
   auto-detected Japanese is converted locally by Sudachi readings to Romaji
   units. An uncertain reading adds CHECK independently of acoustic timing.
   Blank lines are not output phrases. A reading is not an invertible
   transliteration: keep exact source alongside the resulting reading.
3. v2.align.parse_lyrics tokenizes normalized lines. A pipe in a Romaji line
   disables automatic segmentation; all pipe parts require Latin characters.
   Anchors use full ASS centisecond times and require **all** nonblank rows
   to be anchored, monotonic and nonoverlapping. Duplicate lyric rows are
   distinct source positions. v2.align.run calls recognize.decode(path,track)
   for 16 kHz mono, obtains 20 ms acoustic features, loads Timing V2 and
   predicts phoneme/onset/offset scores. This imports a decoder utility,
   **not** speech transcription. The supplied text is the only unit sequence.
4. Default calls manual_fusion.apply_installed if enabled. The validated
   manual-acoustic-fusion-1 configuration is [0.75, 1.6, 4.0, 0.0] (boundary
   mix, onset scale, duration weight, lexical weight). Its timing, onset and
   duration SHA-256 bindings are declared in manual_fusion.BINDINGS and
   setup-assets.json; encoder revision is pinned in lyrics.encoder.REVISION.
   The real job receipt identifies timing model ID/digest, and applied fusion
   version, configuration, binding digests, device and anchored flag. Missing
   optional assets, incompatible binding or extraction failure return audited
   unavailable/incompatible/fallback and rerun the ordinary Timing V2
   projection; fusion disabled reports off. No lyric replacement, alternate
   unit generation or transcription occurs. Required Timing V2/base encoder
   absence is a job failure, **not** successful fallback. Preserve this
   distinction. The baseline records declared production bindings without
   touching real assets and separates them from dummy fixture digests.
5. align.project yields monotonic line/word spans in integer centiseconds;
   within_lines preserves supplied line anchors. A natural inter-unit gap is
   separate time, not an invented lyric. worker.execute writes result.json,
   words.json, lyrics.txt and plain ASS when karaoke=false. Reopening loads
   the saved artifact without invoking alignment. /render applies the chosen
   plain/k/kf renderer to saved lines (no model execution). The real ASS
   renderer emits leading/internal/trailing empty karaoke tags for gaps and
   preserves line duration. First-word leading whitespace is display-trimmed;
   override characters are escaped, a renderer safety policy not lexical
   substitution. Manual Editor's editResultRows derives a separate editable
   revision from saved lines; Save commits browser-local edited timing and
   the same revision powers preview and editExportPayload. The original
   result remains available. Existing auto_romaji/multilingual histories
   still reopen and export their saved results without new recognition jobs.

## Dependencies and what may be removed

| Component | Current With Lyrics role | Classification |
|---|---|---|
| FastAPI worker, media job store, FFmpeg or imageio-ffmpeg | job input, selected audio stream, decode, artifacts | required |
| numpy, torch CPU Timing V2, local romaji-v2.pt | 20 ms score projection and centisecond DP | required; custom compatible timing model may use fallback |
| faster-whisper Base acoustic feature extractor/encoder (512 hidden + 80 mel, total WIDTH 592) | frozen acoustic evidence, **no transcription** | required for current real default AND fallback |
| SudachiPy and SudachiDict-core | Japanese reading and auto format | required for Japanese; not pure Romaji |
| romaji-duration.json, romaji-onset.pt, pinned Whisper Small encoder, safetensors/huggingface_hub | bound optional onset/duration fusion; no lexical classifier weight | optional enhancement, missing/incompatible/failing returns fallback |
| CUDA | optional Small encoder device; Timing V2 score network CPU | optional |
| ASR decoder, automatic recognition and CTC lyric model, automatic confidence/recovery | legacy/other API/CLI flows | **not** new With Lyrics path; removal requires usage audit |
| Studio JavaScript, ASS renderer | preview, Manual Editor, export | required for Studio |

Existing acoustic loaders contain download fallback behavior when local caches
are absent, so real experiments require explicit offline/cached preflight and
owner approval. The synthetic comparator patches those loaders completely
and does not attempt network access. This issue is not a dependency removal
or a model asset operation.

## Synthetic manifest and golden fixtures

The executable [with_lyrics_baseline.py](../aegisub_ai/v2/with_lyrics_baseline.py)
accepts no user-data or model-file arguments. It creates small synthetic job
inputs, dummy binary/text assets and scores only inside a temporary
checkout outputs/ subdirectory. It drives the real HTTP enqueue via the
in-process TestClient, Store claim, worker.execute, Store finish, saved
result reopen/artifact API and /render endpoint. It uses actual
normalize_lyrics, tokenize, parse_lyrics, project/within_lines, bound
manual_fusion.apply_installed logic (fixture binding/path substitution),
onset fusion and duration prior, review reasons, writer, and ASS renderer.
Only the acoustic-producing boundaries are mocked: decode, base feature
extraction, timing model loading/prediction, optional Small frontend/features
and onset detector/evidence. ASR recognition, automatic run_auto and
transcriber have fail-fast guards; a real base encoder call also fails.
Fixture score/evidence arrays are hand constructed for known synthetic spans;
the optional duration profile is neutral, not trained. The default path
exercises applied fusion but cannot establish installed weight quality.

The [manifest schema](with-lyrics-baseline-v1.schema.json) is JSON Schema
2020-12. Static synthetic inputs/references are the CASES table in the
module; [golden outputs](../tests/fixtures/with_lyrics_baseline_expected.json)
lock structural outcomes, aggregate counts and exact integer timings,
excluding environment-dependent wall time. Fixture versions are captured
from local Python distributions. Stable local fixture IDs never come from
text matching or timing inference:

- recording_id/family_id isolate independent synthetic cases. Reference
  l1, l2 etc. identify nonblank source rows by position; l1:u1 etc. are
  unique within a recording; repeated words/rows do not merge. Source mapping
  includes one-based source_row, exact source_line, exact source_text,
  normalized_input, explicit_boundaries, uncertainty and anchors_cs.
- For Romaji, source_span is a half-open code-point substring of the original
  line, excluding pipe delimiters but including meaningful spaces and
  punctuation. Full raw surface is preserved so the mapping is reversible.
  For Japanese, mapping_kind=reading-row records original surface and
  normalized reading together; unit source_span is null (no invented
  character correspondence).
- Reference and prediction records use recording_id, family_id, duration_cs
  and lines with id, text, start_cs/end_cs, review and units. Units carry id,
  identical normalized text, start_cs/end_cs and rest flag. Expected line
  anchors are locked_start_cs/locked_end_cs. Natural gaps are the time
  between spoken-unit spans; they are not synthetic source unit IDs.
- Prediction identity is attached only after row/unit count, exact text,
  ordering, positive contained intervals, anchor equality and review type
  validate. Missing, extra, malformed, changed text, invalid spans or
  violated anchors must not acquire convenient source identities.
- Each requested path carries actual effective fusion status and reason,
  requested track, timing identity, fixture-only checkpoint receipts,
  counters and positive runtime_ms. The wall timer spans the synthetic HTTP
  job, mock acoustic steps, worker and reopen/export; it is **not** real
  inference latency. No raw paths, real data or private identifiers appear.
  score_eligible denotes a supported, reference-bearing synthetic input,
  not training admission or model eligibility.
- Invalid or missing predictions for supported input remain misses when
  scored by KA09. Expected rejected inputs and unsupported Japanese
  explicit-pipe probes lack a valid reference and remain separate
  dispositions; never drop them from job totals. No prediction IDs are
  fabricated for these probes.

## Execution results

| Requested control | Jobs | Valid | Invalid | Missing | Expected rejected | All predicted lines / units | CHECK lines | ASR calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Default (bound fixture fusion) | 12 | 7 | 1 | 0 | 4 | 10 / 25 | 1 | 0 |
| Fusion disabled | 12 | 7 | 1 | 0 | 4 | 10 / 25 | 1 | 0 |
| Enhancement unavailable | 12 | 7 | 1 | 0 | 4 | 10 / 25 | 1 | 0 |

Overall 36 jobs; 21 valid outputs, 3 invalid boundary probes, 12 expected
rejections. Each path has 9 valid rows / 21 valid units, with 1 CHECK (uncertain
Japanese reading). The invalid output contributes 1 predicted row / 4 units
and no CHECK; it stays in total output counts. All seven supported inputs
per path re-open and render plain/k/kf; exported events retain centisecond
line anchors and exact spoken-unit tag durations/gap lengths. Default had
8 applied results; explicitly disabled 8 off, unavailable 8 unavailable
with required_local_assets_missing; each had 4 non-results. Unavailable
and fusion-disabled valid line/unit predictions are identical on all seven
comparable inputs. Zero ASR calls; valid cases use exactly one selected-track
decode and timing prediction, only default invokes the synthetic Small
encoder. Blank lyrics return HTTP 422 without decoding or prediction. Invalid
input parser probes also reject before decode.

| Input | Disposition on all 3 controls |
|---|---|
| Romaji automatic splitting, explicit pipe incl punctuation/space, Japanese kana, mixed auto, repeated rows | supported; exact normalized rows and IDs |
| Japanese non-kana reading marked uncertain | supported, CHECK remains |
| Anchored line 3–155 cs with inter-unit silence | supported, bounds preserved, gap retained in karaoke tags |
| Japanese compound pipe (カナ\|アイ) | **structural failure**: current reading normalization converts to ka/na/a/i, loses explicit compound boundary; actual job succeeds but comparator invalidates its output. No valid reference or candidate approval. |
| Empty pipe (ka\|\|na) explicit rest syntax | unsupported and parser rejects; no fabricated rest unit |
| Mixed anchored/unanchored input | unsupported and parser rejects |
| Blank lyrics | rejects HTTP upload; Studio also rejects before upload |
| Too-short synthetic audio for two units | expected alignment rejection; no completed result |

This does **not** establish real accuracy or improvement. Current limitations
are part of the baseline: explicit Japanese compound boundaries are not
preserved by the existing reading conversion; a user-authored empty pipe
does not express a rest in this grammar; real acoustic inference,
video-stream decoding, model binding and real timing quality were not tested.
The Manual Editor can represent rests independently of the input grammar.
Future candidate work must not disguise these limitations as a passing
benchmark or optimize CHECK simply by suppressing flags.

## Handoff to KA02/KA09

KA09 locks scoring and thresholds independently before measured candidates:
exact source identity; line/unit start, end and joint inclusive 50/100 ms
hits, missing references as misses, extra predictions, median and p90
absolute error on matched pairs; CHECK numerator and denominator, review
units and severe unchecked errors/unchecked miss denominator; invalid jobs,
runtime and fallback. Review workload uses counted review lines and units,
not automatic CER or the status EDITED. Reference/prediction shapes are
shared with KA09; retain failed input dispositions, dependency/configuration
and source revision. Never treat these synthetic families as evidence of
generalization, a new corpus or independent real feedback admission.

KA02 may proceed with a synthetic,
traceable correction contract; downstream candidate mechanics require the KA09
protocol lock. Real
data, fitting, frozen scoring, weights, and activation remain blocked
pending explicit approval, independent provenance and eligible evaluation.

## Reproduction

From the isolated checkout with its normal Python dependencies installed:

    python -m unittest discover -s tests -p test_with_lyrics_baseline.py -v
    node --test tests/studio_with_lyrics.test.js
    python -m aegisub_ai.v2.with_lyrics_baseline

On the local Windows machine use the workspace CUDA wrapper for the existing
PyTorch environment and invoke these from the checkout under F:\aegisub-ai.
The module prints a synthetic-only receipt JSON. Local fixture versions were
NumPy 2.6.0, PyTorch 2.8.0+cu128, SudachiPy 0.6.11 and SudachiDict-core
20260723. The local environment lacks jsonschema; schema fields and golden
data are checked with stdlib tests, not a complete external schema validator.
Its temporary SQLite, job
artifacts, dummy bytes and scores are cleaned at end. The golden projection
excludes timing of the execution itself. Node tests run the actual TXT and
submit/openJob JavaScript entry functions in a controlled VM without real
uploads, plus existing Manual Editor/export regression tests in CI. Synthetic saved
auto_romaji and multilingual jobs also reopen and render through the real
API while both recognition and alignment calls are forbidden.

No source media or actual checkpoint was read. No model was trained or promoted.

### Supplemental offline loader sentinel

The 36-job comparator does not change. A separate synthetic unit test exercises
the actual optional Small encoder's cache-first loader with the Hub calls mocked
to fail for both local-cache and offline paths under HF_HUB_OFFLINE=1. It verifies
fallback with OSError, unchanged pinned revision, no acoustic feature invocation
and no socket connection. This proves error routing without contacting Hub or
reading any real cached weights; it does not certify a real cold-cache download
or acoustic inference. The shared encoder remains required for supported paths.
