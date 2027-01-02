"""Input contracts for the authenticated legacy desktop API."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import parse_options_header
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException, MultiPartParser


# Integer centiseconds; stay well within all supported clients' exact range.
MAX_TIMESTAMP_CS = 2**31 - 1
Time = Annotated[int, Field(strict=True, ge=0, le=MAX_TIMESTAMP_CS)]


def _utf8_text(value):
    # JSON escapes can create lone surrogates even in otherwise valid JSON.
    # They cannot be serialized in a UTF-8 ASS response.
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Invalid Unicode text") from None
    return value


Text = Annotated[str, Field(strict=True), AfterValidator(_utf8_text)]
Flag = Annotated[bool, Field(strict=True)]


class TimedWord(BaseModel):
    start: Time
    end: Time
    text: Text
    plain: Flag


class TimedLine(BaseModel):
    start: Time
    end: Time
    text: Text
    review: Flag
    words: list[TimedWord] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_intervals(self):
        if self.end <= self.start:
            raise ValueError("Invalid dialogue interval")
        previous = self.start
        for word in self.words:
            # Adjacent units and zero-duration units are legitimate ASS timing.
            # Gaps are preserved by the renderer. Overlap between separate
            # dialogue rows is allowed; only units in this line are ordered.
            if not previous <= word.start <= word.end <= self.end:
                raise ValueError("Invalid karaoke word interval")
            previous = word.end
        return self


class RenderRequest(BaseModel):
    lines: list[TimedLine] = Field(min_length=1, max_length=10000)
    karaoke: Flag = False
    tag: Literal["k", "kf"] = "kf"

    @model_validator(mode="after")
    def karaoke_has_words(self):
        if self.karaoke and any(not line.words for line in self.lines):
            raise ValueError("Karaoke requires timed words")
        return self


Probability = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]


class TrainingWord(TimedWord):
    prob: Probability
    dip: Probability
    segment: Annotated[int, Field(strict=True, ge=0)]


class TrainingData(BaseModel):
    format: Literal["aegisub-words-1"]
    duration: Time
    words: list[TrainingWord] = Field(min_length=1)

    @model_validator(mode="after")
    def valid_words(self):
        previous = 0
        for word in self.words:
            if not previous <= word.start < word.end <= self.duration or not word.text.strip():
                raise ValueError("Invalid recognition word")
            previous = word.end
        return self


# The desktop trainer accepts pairs of small text files, not media uploads.
TRAIN_MAX_FILES = 256
TRAIN_MAX_FILE_BYTES = 8 * 1024 * 1024
TRAIN_MAX_TOTAL_BYTES = 64 * 1024 * 1024
TRAIN_MAX_OVERHEAD_BYTES = 1024 * 1024
TRAIN_MAX_HEADER_BYTES = 16 * 1024
TRAIN_CHUNK_BYTES = 64 * 1024


class _TrainLimit(MultiPartException):
    """An explicit byte/count limit, distinct from malformed multipart."""


async def _bounded_stream(request):
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > TRAIN_MAX_TOTAL_BYTES + TRAIN_MAX_OVERHEAD_BYTES:
            raise _TrainLimit("Multipart body too large")
        # Bound parser callback and transient copy sizes even if the server
        # passes a large ASGI body message.
        for offset in range(0, len(chunk), TRAIN_CHUNK_BYTES):
            yield chunk[offset:offset + TRAIN_CHUNK_BYTES]


class _TrainingMultipart(MultiPartParser):
    """Check file/count limits before Starlette writes any excess bytes."""

    def __init__(self, request):
        super().__init__(request.headers, _bounded_stream(request),
                         max_files=TRAIN_MAX_FILES, max_fields=0)
        self.parts = self.part_bytes = self.total_bytes = self.header_bytes = 0
        self.finished = False

    def on_part_begin(self):
        self.parts += 1
        if self.parts > TRAIN_MAX_FILES:
            raise _TrainLimit("Too many files")
        self.part_bytes = self.header_bytes = 0
        super().on_part_begin()

    def on_part_data(self, data, start, end):
        count = end - start
        self.part_bytes += count
        self.total_bytes += count
        if self.part_bytes > TRAIN_MAX_FILE_BYTES or self.total_bytes > TRAIN_MAX_TOTAL_BYTES:
            raise _TrainLimit("Training files too large")
        super().on_part_data(data, start, end)

    def _count_header_bytes(self, count):
        self.header_bytes += count
        if self.header_bytes > TRAIN_MAX_HEADER_BYTES:
            raise _TrainLimit("Multipart headers too large")

    def on_header_field(self, data, start, end):
        self._count_header_bytes(end - start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data, start, end):
        self._count_header_bytes(end - start)
        super().on_header_value(data, start, end)

    def on_end(self):
        self.finished = True
        super().on_end()

    async def parse(self):
        try:
            form = await super().parse()
            if not self.finished:
                # Some multipart releases do not reject a truncated body
                # from finalize(); require the actual closing boundary.
                raise MultiPartException("Incomplete multipart request")
            return form
        except BaseException:
            # Older supported Starlette versions close these only for
            # MultiPartException, not malformed parser input/disconnects.
            # Use the parser's own spool registry (close is idempotent).
            for file in self._files_to_close_on_error:
                file.close()
            raise


async def training_form(request):
    raw_type = request.headers.get("content-type", "")
    if len(raw_type) > TRAIN_MAX_HEADER_BYTES:
        raise HTTPException(413)
    content_type, _ = parse_options_header(raw_type)
    if content_type != b"multipart/form-data":
        raise HTTPException(422)
    try:
        form = await _TrainingMultipart(request).parse()
    except _TrainLimit:
        raise HTTPException(413) from None
    except (MultiPartException, FormParserError):
        raise HTTPException(400) from None
    if not form or any(name != "files" or not isinstance(file, UploadFile)
                       for name, file in form.multi_items()):
        await form.close()
        raise HTTPException(422)
    return form


def read_training_text(file, remaining):
    """Defence in depth: never read unboundedly from an upload spool."""
    accepted = bytearray()
    limit = min(TRAIN_MAX_FILE_BYTES, remaining)
    while True:
        chunk = file.read(min(TRAIN_CHUNK_BYTES, limit - len(accepted) + 1))
        if not chunk:
            break
        if len(accepted) + len(chunk) > limit:
            raise HTTPException(413)
        accepted.extend(chunk)
    return accepted.decode("utf-8-sig"), len(accepted)