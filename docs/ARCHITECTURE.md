# Aegisub AI architecture

[README](../README.md) · [User guide](USAGE.md) · [Data and evaluation](DATA.md) · [Job backend](BACKEND.md)

## Deployment

Aegisub AI runs on one computer. The browser connects to FastAPI on a randomly assigned port at `127.0.0.1`. The command-line interface and batch trainer call the Python modules directly. JSON files carry results between runs, so the application needs neither a database nor a remote transcription service. Installing dependencies and downloading missing models require network access.

```mermaid
flowchart TD
    UI["index.html"] --> API["app.py · FastAPI"]
    CLI["python -m aegisub_ai"] --> ASR["recognize.py"]
    API --> ASR
    ASR -->|Optional separation| UVR["vocals.py"]
    UVR -->|Isolated vocals| W["Whisper"]
    ASR -->|Original mix| W
    W --> D["Word timings"]
    D --> P["pipeline.py"]
    API -->|Export saved timings| P
    CLI -->|Reflow saved timings| P
    P --> T["timing.py"]
    T --> L["Timed lines"]
    L --> A["ass.py"]
    A --> S["Karaoke ASS"]
```

## Asynchronous job backend

The optional authenticated local FastAPI service uses SQLite for its persistent queue and isolated worker subprocesses for dataset preparation, training and karaoke generation. Training outputs are versioned by job ID; generation selects exact checkpoint IDs and reports hashes. The shared compute lock serializes backend jobs and desktop inference. See [backend architecture and API](BACKEND.md).

## Automatic Japanese karaoke

The [automatic workflow](AUTO_ROMAJI.md) uses the same v2 checkpoint as manual alignment. The FastAPI handler accepts the media, track and recognition settings. The CLI calls the same Python function.

```mermaid
flowchart TD
    A["Selected audio track"] --> B["Original mix"]
    A --> C["Optional vocal separation"]
    B --> D["Japanese Whisper transcription"]
    C --> D
    D --> E["Sudachi readings and Romaji units"]
    B --> F["Whisper Base encoder and trained timing network"]
    F --> G["Local alignment windows"]
    E --> G
    G --> H["Timed units and review flags"]
    H --> I["ASS export"]
    H --> J["Transcript and correction view"]
```

The browser selects one recognition source. Vocal separation does not replace the original mix used to estimate boundaries. The dictionary is loaded on demand. A separate tokenizer handles each request. Automatic phrases are aligned in bounded groups so a missed verse has limited influence on later phrases.

## Supervised Romaji alignment

The [v2 guide](ROMAJI.md) covers data preparation, evaluation and the pilot results. Both modes share FFmpeg decoding, the local upload lock and the ASS renderer. The v2 route preserves supplied line breaks and bypasses the word regrouping pipeline.

```mermaid
flowchart TD
    A["Media"] --> B["16 kHz mono PCM"]
    B --> C["Frozen Whisper Base and log Mel features"]
    C --> D["Temporal convolution network"]
    E["Manual karaoke spans"] --> F["Frame targets"]
    F --> G["Supervised training"]
    C --> G
    G --> H["Best validation checkpoint"]
    H --> D
    D --> I["Monotone alignment"]
    J["Romaji units and optional line ranges"] --> I
    I --> K["ASS events and review flags"]
```

| Module in `aegisub_ai/v2` | Responsibility |
|---|---|
| `dataset.py` | Validate a curated CSV, decode recordings and write a new dataset |
| `features.py` | Check audio identity and group isolation, cache the 592 input channels |
| `units.py` | Preserve display text and derive initial and vowel categories |
| `network.py` | Generate frame labels, train and load the temporal classifier |
| `align.py` | Score ordered unit spans with optional pauses, honor supplied windows and mark drafts for review |
| `evaluate.py` | Compare full-song, fixed-line and uniform timings by unit index |

## Module responsibilities

| Module | Inputs and outputs | Responsibilities |
|---|---|---|
| [app.py](../app.py) and [index.html](../index.html) | User files and settings → preview and downloads | Serve the page, restrict accepted hosts, check the process token, manage temporary uploads, and deliver results. |
| [CLI entry point](../aegisub_ai/__main__.py) | Arguments and paths → files or console output | Dispatch `time`, `reflow`, `train`, `eval`, and `audit`. Reject existing output paths. |
| [pipeline.py](../aegisub_ai/pipeline.py) | Word timings, settings, and optional profile → lines and ASS | Share export logic between the browser and CLI. Resolve local model directories before falling back to a model name. |
| [recognize.py](../aegisub_ai/recognize.py) | Media → word timings | Select the audio track with FFmpeg, preserve the initial track delay, calculate root mean square energy, and request word timestamps from faster-whisper. |
| [vocals.py](../aegisub_ai/vocals.py) | 44.1 kHz stereo → 16 kHz mono | Verify UVR weights, process 45-second blocks with up to two seconds of context on each side, and discard the margins. |
| [timing.py](../aegisub_ai/timing.py) | Word timings → grouped lines | Validate time order, compute features, select line breaks, and constrain boundary shifts. |
| [ass.py](../aegisub_ai/ass.py) | ASS → reference intervals, or timed lines → ASS | Filter by style, validate intervals, handle Unicode text, escape control characters, and generate karaoke tags. |
| [learn.py](../aegisub_ai/learn.py) | Word timings and reference subtitles → profile or metrics | Assign labels, fit weights, and calculate line-level F1. |
| [train_batch.py](../train_batch.py) and [batch.py](../aegisub_ai/batch.py) | Paired files → report, cache, and profile | Collect options, discover pairs, detect duplicates, reuse cached recognition results, and coordinate training and evaluation. |

## Recognition and export

```mermaid
sequenceDiagram
    participant U as Browser
    participant S as FastAPI
    participant R as Recognition
    participant P as Timing and ASS export
    U->>S: POST /read with media and settings
    S->>R: Pass temporary file, track and model
    R-->>S: Word timestamps in 10 ms units
    S-->>U: Return JSON after temporary file cleanup
    U->>S: POST /export with timestamps and optional profile
    S->>P: Validate timings, group words and generate tags
    P-->>S: Timed lines and ASS text
    S-->>U: Return preview and subtitle data
    Note over U,S: Changing the pause threshold or karaoke mode only repeats /export
```

Each web process caches the most recently used Whisper model. A lock serializes recognition requests within that process. CLI and batch jobs run independently and can compete for system or GPU memory. The decoder holds the full PCM stream in memory. Test a short clip before processing a long video on a machine with limited RAM.

### Local HTTP API

| Endpoint | Request | Response |
|---|---|---|
| `GET /` | No body | HTML containing the process token |
| `GET /demo` | No body | Simulated word timings |
| `POST /read` | Multipart form with `media`, `language`, `size`, `device`, `vocals`, `track`, and `prompt` | An `aegisub-words-1` document |
| `POST /export` | JSON with `data`, optional `model`, `tag`, `gap`, and `chars` | An object containing `lines` and `ass` |
| `POST /train` | Multipart `files` field with matching `.words.json` and `.ass` files | An `aegisub-break-1` profile |

The browser supplies the `X-Aegisub` header for every POST request. An invalid host or token returns HTTP 403. FastAPI returns 422 for request validation errors. The middleware converts processing exceptions into HTTP 400 responses with an `error` field. This local API has no multi-user authentication.

## Batch training and cache reuse

```mermaid
flowchart TD
    D["Training and test folders"] --> V{"Valid pair?"}
    V -->|No| S["Log the reason in skipped"]
    V -->|Yes| C{"Cached timings?"}
    C -->|No| R["Run Whisper"]
    R --> W["Word timings"]
    C -->|Yes| W
    W --> T{"Which split?"}
    T -->|Training| L["Assign labels and fit the profile"]
    L --> P["timing.profile.json"]
    T -->|Test| E["Compare default and trained results"]
    P --> E
    E --> B["Write evaluation to report.json"]
```

Each run writes to a separate directory. The cache key incorporates the SHA-256 digest of the media, the recognition settings, and the cache format version. Editing an ASS file leaves cached word timings valid. Replacing model weights at the same path requires clearing the affected cache.

The trainer processes training pairs before test pairs. For byte-identical media, the first accepted copy takes precedence. Alternate encodings and different recordings of the same song require manual split management. When a pair fails validation, the trainer records the reason and continues with other pairs. If the training split contains too few labels, the run records an error and produces no new profile.

## Extending the system

- **Recognition backend.** Return the [word timing schema](DATA.md#word-timings) from a replacement recognizer. Change the cache version if timestamp generation changes.
- **Profile features.** If the feature count or order changes, increment the profile format version and add compatibility tests. Reusing weights in a different order can silently change line break scores.
- **Syllable alignment.** Learning from karaoke tags would require syllable labels, alignment between lyrics and vocals, and a separate measure of timestamp error. The current line-level F1 score cannot measure syllable accuracy.
