# Auto Subtitle Timing

Formerly named Aegisub AI. The source repository is now auto-subtitle-timing; existing workspace folders, Python imports (aegisub_ai), local Docker service/image identities and the separate private model repository remain compatible.

Create an editable subtitle track from an audio or video file, with optional karaoke highlighting. Auto Subtitle Timing estimates word timings, groups words into lyric lines, and exports an Advanced SubStation Alpha (ASS) file. You can also train a timing profile from songs you have already timed by hand.

[Training V4](docs/TRAINING_V4.md) · [Singing V3 timing calibration](docs/SINGING_TIMING_V2.md) · [Singing V3 preview](docs/SINGING_V3.md) · [Segmentation](docs/RECOGNITION_SEGMENTS.md) · [100-pair corpus](docs/TRAIN100_CORPUS.md) · [Fresh-clone setup](docs/SETUP.md) · [Studio frontend](docs/FRONTEND.md) · [Selective CHECK retry](docs/CHECK_RETRY.md) · [Enhanced supplied-lyrics timing](docs/MANUAL_TIMING.md) · [Docker Compose](docs/DOCKER.md) · [Strict local workspace](docs/WORKSPACE.md) · [Priority quality report](docs/PRIORITY.md) · [VAD, recovery and confidence](docs/QUALITY.md) · [Onset detection](docs/ONSET.md) · [Duration model](docs/DURATION.md) · [Automatic Japanese karaoke](docs/AUTO_ROMAJI.md) · [Lyrics fine-tuning](docs/LYRICS_FINE_TUNING.md) · [Romaji alignment](docs/ROMAJI.md) · [User guide](docs/USAGE.md) · [System architecture](docs/ARCHITECTURE.md) · [Data and evaluation](docs/DATA.md) · [Backend API](docs/BACKEND.md) · [End-to-end workflow](docs/WORKFLOW.md) · [Current project status](docs/PROJECT_STATUS.md)

## Quick start — choose one way to run

### Prerequisites

- Git and Python **3.12 x64** (Windows is the validated native platform).
- Access to the separate [private model repository](https://github.com/VoBaLoc2212/aegisub-ai-models). Accept the owner's invitation and authenticate with GitHub CLI or Git Credential Manager. Alternatively, download the versioned model ZIP using an authorized browser account; see [private model access](docs/SETUP.md#private-model-access).
- Internet access and local disk space for first-time setup (the three public Whisper snapshots total about 1.6 GB). Inference runs offline after setup.
- Docker Desktop/Engine in Linux-container mode only if choosing the Docker deployment.

### 1. Native Windows Studio (recommended)

First installation:

```powershell
git clone https://github.com/VoBaLoc2212/auto-subtitle-timing.git
cd auto-subtitle-timing
.\setup.bat
.\setup.bat --check
.\studio.bat
```

Open [Studio](http://127.0.0.1:8765/studio) or [API docs](http://127.0.0.1:8765/docs).
Keep the local terminal open; press Ctrl+C to stop. No training is required.
To run again, simply launch `studio.bat`. To update an existing checkout:

```powershell
git pull --ff-only
.\setup.bat
.\studio.bat
```

Stop the previous backend before restarting it. If port 8765 is occupied,
use `.\studio.bat --port 8766` and open http://127.0.0.1:8766/studio.

### 2. Docker Compose — separate frontend and backend

From the cloned repository, first run `setup.bat` to stage and verify model
assets. Stop native Studio; do not run both deployments concurrently.
Docker's engine stores image layers outside the project folder by default;
only build/run after approving this storage and initial image downloads.

```powershell
.\setup.bat
.\setup.bat --check
docker compose config --quiet
docker compose build frontend backend
docker compose up -d --no-build
docker compose ps
```

Open the same [Studio URL](http://127.0.0.1:8765/studio). The frontend
(Nginx) publishes loopback port 8765; backend AI/API runs on the private
network, with models and outputs mounted only there. Docker is CPU-only.
For readiness, logs and shutdown:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/ready
docker compose logs --tail=100 frontend backend
docker compose down
```

The bind-mounted data persists after `down`. See the [Docker guide](docs/DOCKER.md)
for rebuilding either service, ports, storage constraints and verification
scope. Compose configuration is tested; image runtime has not been verified.

### 3. Generate and review subtitles

1. Import audio/video, then paste/import Romaji or Japanese lyrics, or select automatic recognition.
2. Generate timing; play the live karaoke preview using `k` or `kf`.
3. Review CHECK lines. Retry a selected CHECK or all CHECK lines, compare old/new timing, and apply selected candidates as a separate revision.
4. Export ordinary ASS or karaoke ASS. The export format is independent of preview and does not rerun AI.

[Detailed setup and troubleshooting](docs/SETUP.md) · [Studio workflow](docs/FRONTEND.md) · [CHECK regeneration](docs/CHECK_RETRY.md)

| What you have | Where to start | What you get |
|---|---|---|
| A Japanese recording and a trained v2 checkpoint | Select the automatic Japanese-to-Romaji mode | Romaji subtitles or karaoke, a Japanese transcript for review and editable timings |
| A recording, Romaji lyrics and a trained v2 model | Choose **V2** in the browser | One ASS event per supplied line; ordinary subtitles or optional karaoke |
| A song or video | Run `start.bat`, select the file, and start recognition | An editable `.ass` file and a `.words.json` file with word timings |
| Original recordings and manually timed subtitles | Match the filenames and run `train.bat` | A timing profile and a training report |
| Saved word timings and corrected subtitles | Open the training tab and select both files | A new profile without running recognition again |
| No media yet | Try the sample in the browser | Eight simulated lines with precomputed timings and no audio |

## Auto Subtitle Timing Studio

On Windows, run `setup.bat` after cloning to install dependencies, download
the authorized private model release and stage public Whisper assets.
Then launch `studio.bat`. See [fresh-clone setup](docs/SETUP.md)
for required private model-repository access.
The persistent frontend opens at `http://127.0.0.1:8765/studio`. Import media,
paste or import lyrics, monitor AI jobs, review line/unit timing, and download
ordinary ASS or optional karaoke. See the [Studio guide](docs/FRONTEND.md).
The [Docker Compose alternative](docs/DOCKER.md) separates the frontend and CPU-only AI backend.

## Legacy desktop interface (optional)

### Windows

For Studio, use the [fresh-clone setup](docs/SETUP.md) above. For the older basic recognition desktop UI, use 64-bit Python 3.12 with `venv` and `pip`; double-click **start.bat** or run these commands in PowerShell.

```powershell
git clone https://github.com/VoBaLoc2212/auto-subtitle-timing.git
cd auto-subtitle-timing
.\start.bat
```

The launcher installs dependencies in `.venv` on first use and opens a browser tab. If the tab does not open, use the `http://127.0.0.1` address printed in the terminal. Keep the terminal open while you work. Download your files before pressing **Ctrl+C** to stop the server.

The interface is in Vietnamese. The [user guide](docs/USAGE.md) describes the controls in English and shows how to run the same tasks from the command line.

### Linux and macOS

Use Python 3.12 on a platform with compatible dependency packages. From the project root, run the following commands.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

All Python commands below assume that you are using the project environment. On Windows, you can replace `python` with `.\.venv\Scripts\python.exe`.

## Start the asynchronous backend

Run `backend.bat` (Windows) or `python -m aegisub_ai.backend` from the project environment. The authenticated REST API and Swagger console listen on loopback at `http://127.0.0.1:8765/docs`; the same backend serves [Studio](http://127.0.0.1:8765/studio). Upload recordings and optional lyrics, prepare labeled datasets, train isolated candidates or continue compatible learned weights, monitor jobs, and download ASS or model artifacts. See the [backend guide](docs/BACKEND.md) for authentication and request examples, and the [stabilization report](docs/STABILIZATION.md) for checkpoint safety, worker readiness and review flags.

## Select subtitle or karaoke output

The timing engine produces reusable line and unit timestamps independently of the output type. The desktop UI defaults to **ordinary ASS**; enable karaoke only when you need it. Select `k` or `kf` after timing, without rerunning AI. The backend's `POST /api/v1/subtitles/jobs` uses the same default and can render karaoke later from the completed timing job. See the [workflow](docs/WORKFLOW.md) and [API guide](docs/BACKEND.md).

## Create Romaji subtitles from media alone

With the [v2 dependencies and local timing model](docs/AUTO_ROMAJI.md) installed, open the mode selector and choose the option with the arrow pointing to Romaji. Select a Japanese song, keep the original mix and start the run. Whisper transcribes the recording, Sudachi supplies readings and the trained timing model places karaoke boundaries. The app can show the Japanese transcript alongside the generated Romaji. No lyrics file is needed. With a verified local lyrics checkpoint, enable [personal Romaji refinement](docs/LYRICS_FINE_TUNING.md) for Whisper Small on the original mix.

## Align supplied Romaji lyrics with v2

Select **V2** in the mode selector, choose the original mix, and paste the entire song in performance order. Use one line per phrase. Use pipes to mark exact units, for example `ka|ra|o|ke`. The model predicts timestamps for the supplied text. If you know each line's time range, you can constrain the alignment to that range. Download the ASS file and check it against the recording.

This optional mode needs PyTorch and a locally trained `models/romaji-v2.pt`. The repository excludes the personal checkpoint and training songs. See [training, evaluation and input formats](docs/ROMAJI.md) for a fresh installation. General multilingual recognition works independently.

## Time your first song

1. Choose the language being sung and the audio track. Track numbering starts at 0. Start with the `small` model on CPU.
2. Try the original mix first. If the backing track masks the singer, enable UVR vocal separation and compare the results.
3. Keep ordinary ASS for line timing, or enable karaoke and choose `\kf` for a color sweep or `\k` for an instant color change. You can switch later without rerunning AI. Start recognition. The first run downloads the selected model. No API key is required.
4. Click a line to replay it. The **Actor** column in Aegisub marks uncertain lines with `CHECK`. Review the other lines too, especially long notes and overlapping vocals.
5. Download both files. Open the ASS file with the original recording in Aegisub. Keep the word timings for training or regrouping lines later.

The first command below runs recognition. The second reuses the saved timings, forces a line break at pauses of at least 550 ms, and limits lines to 40 characters where possible. Choose new output names if the files already exist.

```bash
python -m aegisub_ai time "song.mp4" --language vi --model small --tag kf -o outputs/song.ass
python -m aegisub_ai reflow outputs/song.words.json --gap 55 --chars 40 -o outputs/song-short.ass
```

## Train from manually timed subtitles

Place copies of each recording and its matching ASS file directly in the same folder. Use the same filename stem for both files.

| Split | Recording | Reference subtitles |
|---|---|---|
| Training | `dataset/train/Rain.flac` | `dataset/train/Rain.ass` |
| Training | `dataset/train/Sun.mp4` | `dataset/train/Sun.ass` |
| Test | `dataset/test/Wind.mp3` | `dataset/test/Wind.ass` |

Keep different versions of the same recording in one split. Check that the intro, playback speed, and edits match the version used for timing. If your subtitles include translations or effects, replace `Lyrics` below with the name of the lead vocal style. Omit `--style Lyrics` if every dialogue line belongs to the lead vocal.

```bash
python -m aegisub_ai audit dataset/train --style Lyrics
python -m aegisub_ai audit dataset/test --style Lyrics
python train_batch.py --language vi --style Lyrics --model small
```

1. **Check the pairs.** The `audit` command checks filenames, empty files, ASS structure, style selection, and overlapping lines. It does not decode audio. Skip the second audit if you have no test set yet.
2. **Train the profile.** Run the last command or use `train.bat`. Editing only the ASS file allows the next run to reuse cached word timings.
3. **Compare the results.** Open `report.json` in the latest `outputs/run-…` folder. Review `skipped` before comparing the default and trained F1 scores. Both ends of a predicted line must fall within 250 ms of the reference. Without valid test songs, the report has no evaluation score.
4. **Apply the profile.** In the browser, expand the line break settings and load `timing.profile.json` from the same run folder. Use it on a new song.

## How automatic recognition works

```mermaid
flowchart TD
    A["Audio or video"] --> B["FFmpeg and optional UVR"]
    B --> C["Whisper word timings"]
    C --> D["Group words and adjust line boundaries"]
    D --> E["Timed lines and units"]
    E --> F["Ordinary ASS"]
    E -->|Optional| K["Karaoke ASS"]
    E --> F["Edit in Aegisub"]
    F --> G["Train on corrected boundaries"]
    C --> G
    G --> H["Personal timing profile"]
    H --> D
```

The profile uses logistic regression to predict line breaks and median offsets to adjust line starts and ends. Whisper supplies word timestamps. This profile trains on line boundaries. The separate v2 model uses karaoke tags as supervision.

Fast rap, sustained notes, harmonies, and instrumental passages can lead to missing or incorrect words. Treat the exported subtitles as a draft.

## Development and testing

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m aegisub_ai train examples -o outputs/demo.profile.json
python -m aegisub_ai reflow examples/demo.words.json --profile outputs/demo.profile.json -o outputs/demo.ass
```

The [CI workflow](.github/workflows/tests.yml) runs on Ubuntu and Windows. The tests use simulated timings, silent audio, and mocked recognition responses. They require no personal recordings or model downloads. A score on the training examples cannot predict performance on new songs.

## Privacy

The web server listens on the local machine. Keep it off the public network. Git ignores the project environment, personal datasets, model weights, and generated outputs in their designated folders. Check `git diff --cached --name-only` before committing. Cached transcripts, reports, and word timings can contain private information.

See the [user guide](docs/USAGE.md) for model sources, offline setup, and troubleshooting.
