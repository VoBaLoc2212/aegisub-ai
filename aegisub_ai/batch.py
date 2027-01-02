"""Pair original media with human-timed ASS and train the existing phrase profile."""

import hashlib
import json
import tempfile
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .ass import read_ass, references
from .learn import evaluate, examples, train
from .recognize import recognize
from .timing import validate

MEDIA = {
    "wav",
    "mp3",
    "m4a",
    "aac",
    "ogg",
    "opus",
    "flac",
    "wma",
    "aiff",
    "aif",
    "mka",
    "mp4",
    "mkv",
    "webm",
    "mov",
    "avi",
    "flv",
    "ts",
    "mpeg",
    "m4v",
}


def discover(folder):
    files = defaultdict(lambda: [[], []])
    if folder.is_dir():
        for path in sorted(folder.iterdir()):
            ext = path.suffix.lower()[1:]
            if path.is_file() and (ext == "ass" or ext in MEDIA):
                files[path.stem.casefold()][int(ext == "ass")].append(path)
    for name, (media, subs) in files.items():
        if len(media) != 1 or len(subs) != 1:
            yield (
                name,
                None,
                None,
                f"Cần đúng 1 media và 1 ASS, tìm thấy {len(media)} media, {len(subs)} ASS.",
            )
        else:
            yield name, media[0], subs[0], None


def media_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def dump(path, value):
    """Publish complete JSON from an exclusive temporary sibling.

    Close before replace (important on Windows), and only ever remove the
    unique temporary path owned by this call. The destination is never
    unlinked, even if serialization or publication fails.
    """
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".part", delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        # Windows MoveFileEx may return access-denied or a sharing/lock
        # violation while another writer replaces the same destination.
        # Give that native filesystem transition a short, finite window.
        # Never repeat recognition, and surface persistent/other I/O errors.
        for attempt in range(4):
            try:
                temporary.replace(path)
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 3:
                    raise
                time.sleep(0.01 * (attempt + 1))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _validate_recognition_data(data):
    """Validate the batch cache's complete consumed word schema.

    The shared timing validator checks ordering and bounds, but historically
    assumes a mapping and omits fields used by learn.examples/group. Check
    those structures before handing them to it.
    """
    if (
        type(data) is not dict
        or data.get("format") != "aegisub-words-1"
        or type(data.get("duration")) is not int
        or data["duration"] <= 0
        or type(data.get("words")) is not list
        or not data["words"]
        or (
            "language" in data
            and (type(data["language"]) is not str or not data["language"].strip())
        )
    ):
        raise ValueError("Invalid recognition cache schema.")
    if "language" in data:
        data["language"].encode("utf-8")
    for word in data["words"]:
        if (
            type(word) is not dict
            or type(word.get("start")) is not int
            or type(word.get("end")) is not int
            or type(word.get("text")) is not str
            or type(word.get("segment")) is not int
            or word["segment"] < 0
            or type(word.get("plain")) is not bool
            or type(word.get("prob")) not in (int, float)
            or type(word.get("dip")) not in (int, float)
        ):
            raise ValueError("Invalid recognition cache word schema.")
        # JSON escape sequences can produce unpaired UTF-16 surrogates.
        # A transcript must remain serializable as UTF-8.
        word["text"].encode("utf-8")
    validate(data)


def _reject_constant(value):
    raise ValueError("Nonstandard JSON constant in recognition cache.")


def _unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate JSON key in recognition cache.")
        data[key] = value
    return data


def _read_cache(path):
    # A missing entry and corrupt bytes/schema are recoverable misses.
    # Other OS errors (permissions, disappearing volume, wrong file type)
    # are not corruption and must propagate without invoking recognition.
    try:
        raw = path.read_text("utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return None
    try:
        data = json.loads(
            raw, parse_constant=_reject_constant, object_pairs_hook=_unique_object
        )
        _validate_recognition_data(data)
    except (ValueError, RecursionError):
        return None
    return data


def prepare(media, digest, config, cache):
    key = hashlib.sha256(
        json.dumps([digest, config, "batch-1"], sort_keys=True).encode()
    ).hexdigest()
    path = cache / (key + ".words.json")
    data = _read_cache(path)
    if data is not None:
        return data, True

    # Logically isolate bad contents: neither delete nor rename the cache
    # path, because another writer may already have replaced it. Recognize
    # at most once; any failed recognition or publication is surfaced.
    data = recognize(media, **config)
    _validate_recognition_data(data)

    # Prefer an already-published valid replacement. Two writers can still
    # race after this check; each publishes complete validated data atomically,
    # so the final entry is valid regardless of which write finishes last.
    replacement = _read_cache(path)
    if replacement is not None:
        return replacement, False  # this operation did execute recognition
    dump(path, data)
    return data, False


def run(dataset, output, config, style=""):
    run_dir = output / datetime.now().strftime("run-%Y%m%d-%H%M%S-%f")
    run_dir.mkdir(parents=True, exist_ok=False)
    print(f"Thư mục kết quả: {run_dir}", flush=True)
    cache = output / "cache"
    cache.mkdir(exist_ok=True)
    summary = {
        "config": config,
        "style": style,
        "files": [],
        "skipped": [],
        "evaluation": None,
    }
    parts = {"train": [], "test": []}
    seen = {}
    for split, pairs in parts.items():
        for name, media, subs, issue in discover(dataset / split):
            label = f"{split}/{name}"
            print(f"Đang xử lý {label} ...", flush=True)
            try:
                if issue:
                    raise ValueError(issue)
                ass = read_ass(subs, style)
                digest = media_digest(media)
                if digest in seen:
                    raise ValueError(
                        f"Media giống hệt {seen[digest]}, bỏ qua để tránh trùng."
                    )
                data, cached = prepare(media, digest, config, cache)
                refs = references(ass)
                if refs[-1][1] > data["duration"] + 100:
                    raise ValueError(
                        "Mốc cuối vượt thời lượng audio hơn 1 giây. Kiểm tra phiên bản media."
                    )
                if split == "train":
                    _, _, h, _ = examples(data, ass)
                    matched = len(h)
                else:
                    # Keep difficult test examples even if alignment is weak.
                    matched = None
                pairs.append((label, data, ass))
                seen[digest] = label
                summary["files"].append(
                    {
                        "source": label,
                        "lines": len(refs),
                        "matched_train_lines": matched,
                        "cached": cached,
                        "words": len(data["words"]),
                    }
                )
                print(
                    f"  OK · {len(refs)} câu"
                    + (" · dùng lại kết quả nhận diện" if cached else ""),
                    flush=True,
                )
            except (
                ValueError,
                RuntimeError,
                OSError,
                KeyError,
                TypeError,
                IndexError,
            ) as exc:
                summary["skipped"].append({"source": label, "reason": str(exc)})
                print(f"  Bỏ qua · {exc}", flush=True)
            dump(run_dir / "report.json", summary)
    try:
        if not parts["train"]:
            raise ValueError("Chưa có cặp hợp lệ trong dataset/train. Xem report.json.")
        profile = train(parts["train"])
        summary["stats"] = profile["stats"]
        if parts["test"]:
            results = {
                "default": evaluate(parts["test"]),
                "trained": evaluate(parts["test"], profile),
            }
            summary["evaluation"] = results
            print(
                f"F1 mốc câu (±250 ms) · mặc định {results['default']['f1']} · sau học {results['trained']['f1']}"
            )
        else:
            print("Chưa có bài kiểm tra hợp lệ. Chưa đánh giá trên bài mới.")
        dump(run_dir / "timing.profile.json", profile)
        print(
            f"Đã học từ {len(parts['train'])} bài. Đã bỏ qua {len(summary['skipped'])} mục."
        )
        print("Mở Tùy chỉnh ngắt câu và chọn", run_dir / "timing.profile.json")
        return run_dir
    except ValueError as exc:
        summary["error"] = str(exc)
        raise
    finally:
        dump(run_dir / "report.json", summary)


def audit(folder, style=""):
    """Check file pairing and timing labels only. Do not decode media or write anything."""
    issues = []
    ready = 0
    lines = 0
    if not folder.is_dir():
        issues.append({"error": "Không có thư mục dữ liệu."})
    for name, media, subs, issue in discover(folder):
        try:
            if issue:
                raise ValueError(issue)
            if media.stat().st_size == 0:
                raise ValueError("Tệp media rỗng.")
            lines += len(references(read_ass(subs, style)))
            ready += 1
        except (OSError, ValueError) as exc:
            issues.append({"name": name, "error": str(exc)})
    if not ready and not issues:
        issues.append({"error": "Chưa có tệp media hoặc ASS."})
    return {"ready": ready, "lines": lines, "issues": issues}
