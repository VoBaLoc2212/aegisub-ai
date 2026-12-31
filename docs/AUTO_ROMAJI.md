# Automatic Japanese karaoke

[README](../README.md) · [Timing model](ROMAJI.md) · [Architecture](ARCHITECTURE.md) · [Lyrics fine-tuning](LYRICS_FINE_TUNING.md)

Start with an audio or video file containing Japanese vocals. The automatic mode recognizes the words, generates Romaji and estimates timed units for an editable Aegisub track. Karaoke is optional; ordinary ASS is the desktop and new backend default. It requires no transcript, ASS input or lyrics lookup.

## Set up a new machine

Use Python 3.12 in the project environment. Run these commands from the repository root.

```bash
python -m pip install -r requirements-v2.txt
python app.py
```

Place a trusted local v2 timing checkpoint at `models/romaji-v2.pt` or [train a model](ROMAJI.md) on paired recordings. Keep a backup before retraining. A fresh clone excludes personal weights, labels, recordings and output files. The Japanese dictionary is installed with the v2 requirements. The first run can download Whisper Base, the selected multilingual transcription model and, if enabled, the UVR separation model. Media and lyrics are processed locally.

The optional [duration model](DURATION.md) runs automatically with a matching
installed timing and CTC pair after successful refinement. The review panel
indicates when this extra timing pass is active.

A compatible [onset detector](ONSET.md) runs during the final timing pass. Use `--no-onset` with the auto CLI for the previous duration-only decoder.
The [quality stages](QUALITY.md) detect uncovered vocal regions, recover
possible missing lyrics and estimate line confidence. Use `--no-recovery`
or `--no-confidence` to disable the respective stage; the UI has matching
controls. Recovered lines remain CHECK. Compatible validated profiles
are applied by default. The subsequent [phrase-end stage](PRIORITY.md)
can refine sustained note releases without moving unit starts. Use
`--no-phrase-end` to retain the original endpoints and calibration.

## Create and review a track

1. Run `start.bat` on Windows or `python app.py` from the project root.
2. Choose an audio or video file. In the mode selector, choose the v2 option with the arrow pointing to Romaji. Select the audio track, starting at zero.
3. Start with multilingual Whisper Small and the original mix. The CPU option works without CUDA. For NVIDIA recognition, use compatible CUDA and cuDNN libraries. The Windows launcher also checks for the local CUDA runtime under `.tools/torch-cu128/torch/lib`.
4. Keep ordinary ASS, or enable karaoke and choose `\k` for discrete highlights or `\kf` for sweeps. Start the run. You can change the output type after timing without rerunning AI. For quiet vocals, try UVR separation and compare the words.
5. Click a line to replay it. Expand the Japanese transcript to see which recognition segments supplied each numbered line. The counter reports discarded segments. Check every chorus and the beginning and end of the song, including lines without a review flag.
6. Download the ASS file and open it with the original recording in Aegisub. The Romaji text download is plain text. The words JSON includes timed units, Japanese recognition segments and zero-based output row indices. To correct the draft, use the edit action. It transfers the recognized units to the manual editor with pipe separators and keeps the selected recording. Save the draft before switching modes. A manual rerun can change line times.

## Command line

```bash
python -m aegisub_ai.v2 auto song.mp4 --size small --track 0 --tag k -o outputs/song.auto.ass
python -m aegisub_ai.v2 auto song.flac --vocals --device cuda --tag kf -o outputs/song.vocals.ass
```

Choose a new output filename for each command. Use `--model` for a different timing checkpoint. The `--size` and `--device` options affect transcription. The v2 timing path always runs on CPU with the original mix. Use the multilingual recognition mode for other languages.

## What the system estimates

Whisper transcribes in Japanese with a fixed language and no text prompt. The application uses its coarse segment ranges to bound the timing search. Sudachi resolves dictionary readings and grammatical particles. The converter keeps contracted sounds together, doubles consonants and expands long vowels into separate units. Latin words remain visible and are flagged for review.

The timing network supplies vocal activity and boundary evidence in 20 ms frames. The decoder groups nearby phrases, excludes long gaps from the search and refines the timing of individual units. Weak vocal evidence, low recognition confidence, suspicious durations and uncertain readings can produce a `CHECK` marker. Each V2 line now carries independent `review_reasons`: `LOW_ONSET_STRENGTH`, `UNIT_DURATION`, `LOW_ASR_CONFIDENCE`, `UNCERTAIN_READING`, and `TIMING_DRIFT`. Recovered lines also carry `RECOVERED_LYRICS`. After CTC realignment, timing flags are recalculated and unresolved source warnings are retained. Unusable or implausibly dense segments may be skipped. If the application finds no usable vocals, it reports an error. Split recordings longer than 21 minutes into smaller sections.

## Limitations

Dictionary readings can differ from the singer's pronunciation. Names, creative Kanji readings, code-switching, harmonies and live recordings are particularly difficult. Whisper can omit, repeat or mishear words. A correct word can still be mistimed. The accuracy numbers for supplied lyrics do not measure automatic transcription. Check the result by listening.
