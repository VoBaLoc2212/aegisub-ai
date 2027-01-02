# User guide

[README](../README.md) · [System architecture](ARCHITECTURE.md) · [Data and evaluation](DATA.md)

Auto Subtitle Timing runs on your computer. You can create subtitles for a new song, train a line timing profile from manually timed recordings, or reuse word timings you have already exported.

## Start the application

### Windows

1. Clone the repository or extract the entire ZIP to a writable folder such as `D:\auto-subtitle-timing`. If you downloaded a ZIP, open the extracted folder before running the launcher.
2. Install [64-bit Python 3.12](https://www.python.org/downloads/windows/) with the Python launcher or add Python to your PATH.
3. Double-click `start.bat`. On the first run, the launcher creates a virtual environment and installs the required packages. If the browser does not open automatically, copy the local address beginning with `http://127.0.0.1` from the terminal.
4. Keep the terminal open while you work. Download anything you want to keep before closing or refreshing the page. Press **Ctrl+C** in the terminal when you are finished.

If you already have recordings and manually timed ASS files, you can run `train.bat` directly. It sets up the same environment.

### Linux and macOS

From the project root, use a Python 3.12 installation with compatible dependency packages.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

## Find the controls

The application displays Vietnamese labels. The first tab handles timing and the second handles training. Use the following landmarks to navigate the interface.

| Task | Where to look |
|---|---|
| Try the demo | The link at the bottom of the source panel loads eight simulated lines without audio. You can also open [karaoke.ass](../examples/karaoke.ass) in Aegisub. |
| Select a file | Use the dashed box at the top of the first tab. |
| Choose an audio track | Expand the first settings section below the karaoke options. The first track is 0. |
| Load a profile | Expand the second settings section and use the `.profile.json` file picker. |
| Start recognition | Click the wide green button below the two settings sections. |
| Save the results | Use the `.ass` and `.words.json` download buttons below the line list. |

## Time a new song

1. Drag an audio or video file into the source panel. Common formats include MP3, WAV, FLAC, M4A, MP4, and MKV. The available formats depend on the installed FFmpeg decoder.
2. Select the language being sung. Start with Whisper `small` on CPU. Use `tiny` for a quick test. NVIDIA CUDA requires compatible GPU drivers and CTranslate2 libraries.
3. Choose the original mix first. If the backing track overwhelms the vocals, try the second source option, UVR. Separation runs on CPU and adds processing time. The preview always plays the original recording. A keyword prompt can help with names and unusual words, but it cannot force the recording to align with supplied lyrics.
4. Keep **ordinary ASS** for line timing or enable karaoke, then select `\kf` for a color sweep or `\k` for an instant change. Start recognition. The first use of each model requires an internet connection to download its weights. No API key is needed.
5. Click any line to replay it. Orange segments and `CHECK` flags identify lines worth reviewing. The browser highlights words at their start times. Preview the actual color sweep in Aegisub or a player with libass support.
6. Enable or disable karaoke, change its tag, or adjust the character limit, pause threshold or timing profile without rerunning Whisper. V2 reuses the saved timeline for output-only changes. The default settings force a break at 650 ms of silence between words and limit lines to 44 characters and 7 seconds. A single long word or a segment with no individual timestamps stays intact.
7. Download both files. Open the ASS file and the matching recording in Aegisub. Check the Actor column, long notes, introductions, and repeated choruses. Keep the `.words.json` file for training or regrouping lines.

## Train from recordings and manually timed ASS files

You can start with your own reference subtitles. Batch training generates the word timestamps automatically.

1. **Pair the files.** Put copies such as `Rain.mp3` and `Rain.ass` directly in `dataset/train`. Each filename stem must identify exactly one recording and one ASS file. Use the recording you timed, including the original intro. Keep your originals separately.
2. **Set aside test songs.** Place different songs in `dataset/test`. Keep alternate encodings and excerpts of the same song in the same split. Automatic duplicate detection catches only byte-identical media.
3. **Run the trainer.** On Windows, double-click `train.bat`. The prompts ask for the language, the ASS style, and whether to separate vocals, in that order. Language options include `vi`, `ja`, `en`, and `auto`. Press Enter at the style prompt if all dialogue lines contain lead vocals. Otherwise enter the lead vocal style, such as `Romaji`.
4. **Choose the audio source.** Enter `y` for UVR or press Enter to use the original mix. The interactive defaults are Whisper `small` and CPU. Each run trains on all valid training pairs and rereads the ASS files. Editing the subtitles alone lets the trainer reuse word timings in `outputs/cache`. Clear that cache if you replace local weights at the same path. Cached transcripts are private.
5. **Read the results.** Open the newest `outputs/run-…` folder. Check `report.json` for skipped songs and the reasons for skipping them. A successful run produces `timing.profile.json`. If the trained F1 score falls below the default score on the same test songs, keep the default settings and review the reference timings.
6. **Apply the profile.** Open `start.bat` and load the profile in the line break settings. Use recognition settings similar to those used for training. The trainer leaves your original subtitles unchanged.

The style filter applies to both splits. If songs use different style names, standardize the names on working copies. If translations and lead vocals share a style, remove translations from those copies before training. Selected dialogue lines must not overlap. The trainer ignores comment events.

For command-line training, run the following from the project root. Omit `--style Lyrics` if you have already filtered the subtitles. Add `--vocals` to enable separation.

```bash
python train_batch.py --language vi --style Lyrics --model small --track 0 --device cpu
```

## Train from corrected exports

Use this workflow when you already have a pair such as `Rain.words.json` and `Rain.ass`.

1. Keep a backup of the original export. Correct the ASS line timings in Aegisub and save the training copy as UTF-8 ASS. Restore matching filename stems if the browser added suffixes to your downloads.
2. Keep only the lead vocal line at each point in time. Remove translations, effect layers, and overlapping backing vocals from the training copy.
3. In the second tab, select all matching `.words.json` and `.ass` files together. Click the leftmost button to train. To try the workflow, select just [demo.words.json](../examples/demo.words.json) and [demo.ass](../examples/demo.ass).
4. The middle button downloads the profile. The rightmost button applies it immediately. Save the profile if you want to reload it later.
5. Each run trains a fresh profile from the selected files. Include earlier pairs if you want them to contribute again. Keep the simulated examples out of your real training set.

### Legacy desktop API input limits

The desktop trainer accepts **up to 256 files (128 pairs)**, **8 MiB per
file**, and **64 MiB of file content total**, in one multipart request.
Multipart framing and headers have a further 1 MiB wire-budget allowance;
each part's header names and values are capped at 16 KiB. The server
enforces the limits while parsing actual received bytes, not just a declared
Content-Length. Excess count or bytes return HTTP 413. Use fewer complete
pairs if a request exceeds these limits. Do not upload audio/video to this
endpoint. It accepts UTF-8 (including BOM) `.words.json` and `.ass` files
with matching case-insensitive names. Invalid recognition structure, pairing,
or encoding produces a safe HTTP 400; wrong file field names or nonmultipart requests
produce a safe HTTP 422.

Desktop re-rendering (`POST /render/ass`) accepts 1–10,000 timed dialogue
rows with integer centisecond start/end, string text and boolean review flag
(up to 2,147,483,647 centiseconds). End must exceed start. Karaoke requires
timed words with string text and boolean plain flag. Units must be in order,
non-overlapping and contained in their dialogue; adjacent and zero-duration
units are allowed, as are leading, internal and trailing pauses. Plain
subtitles may omit words. Independent dialogue rows may overlap. Recognition
metadata that the renderer does not use is accepted for compatibility.
Malformed timing is HTTP 422, rather than an internal renderer failure. These
desktop limits do not change the persistent Studio backend API.

### What the profile learns

The trainer assigns each recognized word to the reference line containing its midpoint. Adjacent words supply examples of line breaks and words that belong together. A regularized logistic regression model learns from pauses, word lengths, punctuation, energy dips, recognition confidence, and Whisper segment boundaries. The profile also stores median offsets for line starts and ends.

Training requires at least three observed line breaks and five adjacent word pairs within lines. These are minimum input checks. Use several songs with varied phrasing and evaluate on separate recordings. Correcting text or karaoke tags in ASS does not retrain Whisper or adjust its individual word timestamps.

## Command-line examples

Run these commands from the project root. On Windows, replace `python` with `.\.venv\Scripts\python.exe` if the environment is not active. Use fresh output paths to avoid collisions.

```bash
python -m aegisub_ai time "song.mp4" -o outputs/song.ass --language vi --model small --tag kf
python -m aegisub_ai time "mix.wav" -o outputs/vocals.ass --language vi --vocals
python -m aegisub_ai train examples -o outputs/example.profile.json
python -m aegisub_ai reflow examples/demo.words.json --profile outputs/example.profile.json -o outputs/example.ass
```

For the next commands, place matching `.words.json` and `.ass` pairs directly in `training/train` and `training/test`. The `train` and `eval` subcommands expect saved word timings. Use `train_batch.py` for raw recordings.

```bash
python -m aegisub_ai train training/train -o outputs/personal.profile.json
python -m aegisub_ai eval training/test
python -m aegisub_ai eval training/test --profile outputs/personal.profile.json
python -m aegisub_ai time "new-song.mp3" --profile outputs/personal.profile.json -o outputs/new-song.ass
```

The `eval` command matches each predicted line to at most one reference line. Both endpoints must be within 250 ms. F1 measures line timing only. The CLI uses centiseconds for `--gap`, so `--gap 65` corresponds to 650 ms in the browser.

To run the automated tests, install the development dependencies first.

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## Troubleshooting and limitations

| Symptom | What to check |
|---|---|
| No audio or the wrong voice | Verify that the selected track exists and contains the vocals. The first track is 0. |
| Browser playback fails | The browser may lack a codec that FFmpeg can decode. Open the exported ASS and original recording in Aegisub. |
| Missing or incorrect words | Listen for rapid delivery, sustained notes, harmonies, and loud backing tracks. Try UVR or a different recognition model. Whisper may also transcribe dialogue or invent words during instrumental passages. |
| A line has no karaoke tags | Ordinary ASS deliberately has no karaoke tags. With karaoke enabled, if individual timestamps are unavailable the exporter still retains line timing. Review CHECK lines; one recognized unit can span multiple syllables. |
| GPU initialization fails | Switch to CPU and check CUDA compatibility before retrying on the GPU. |
| A model download fails | Check connectivity. For offline use, place a complete CTranslate2 model in `models/small/` and choose `small`. Other sizes follow the same convention. The CLI also accepts a model directory through `--model`. |
| A long video exhausts memory | The application decodes the full audio stream in memory and needs temporary storage. Try a short excerpt first. |

Auto Subtitle Timing exports files for you to open in Aegisub. It does not control the editor or detect instrumental sections. Karaoke durations use 0.01-second units. Empty duration tags preserve pauses. Review all lines, including those without a flag.

## Local processing and model sources

The server listens on `127.0.0.1` and processes temporary copies locally. It does not send recordings to a remote transcription service. Keep the server off the public internet. Whisper models download from Hugging Face. UVR weights download from GitHub into `models/` and undergo a SHA-256 check before use.

The project has been tested with spoken FLAC and MP4 files on CPU, with vocal separation, and with ASS rendering through libass. The Vietnamese examples use simulated timestamps. Accuracy on a real singing dataset has not been measured.

- [faster-whisper word timestamps](https://github.com/SYSTRAN/faster-whisper#word-level-timestamps)
- [Aegisub karaoke tags](https://aegisub.org/docs/latest/ass_tags/#karaoke-effect)
- [Source separation with sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/source-separation/models.html)
- [UVR model releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/source-separation-models)

The repository excludes third-party model weights. Check the applicable licenses before redistributing them.
