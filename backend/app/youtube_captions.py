"""Import publicly available subtitle text and timestamps, never media streams."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from html import unescape
from itertools import pairwise
from typing import Any
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError

import requests
import youtube_transcript_api as yt

from .models import Segment
from .translate.nllb_tr import LANGUAGES
from .translate.parts import sentences


class _PublicSession(requests.Session):
    """Keep the text client anonymous, including on redirects."""

    original_lang: str | None = None

    def send(self, request: requests.PreparedRequest, **kwargs: Any) -> requests.Response:
        url = urlsplit(request.url or "")
        if (
            url.scheme != "https"
            or url.hostname not in {"www.youtube.com", "youtube.com"}
            or url.path not in {"/watch", "/youtubei/v1/player", "/api/timedtext"}
        ):
            raise yt.YouTubeTranscriptApiException()
        request.headers.pop("Cookie", None)
        kwargs["timeout"] = (5, 15)
        response = super().send(request, **kwargs)
        # TranscriptList exposes the languages but drops the default audio track.
        # Read only the metadata on the existing response, without another request.
        if url.path == "/youtubei/v1/player" and response.ok:
            try:
                self.original_lang = _original_language(response.json())
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                self.original_lang = None
        return response


def _code(value: str) -> str:
    code = re.split(r"[-_.]", value.lower())[0]
    return {"iw": "he", "in": "id", "nb": "no", "fil": "tl"}.get(code, code)


def _language(track: yt.Transcript) -> str:
    return _code(track.language_code)


def _original_language(player: dict) -> str | None:
    captions = player.get("captions", {}).get("playerCaptionsTracklistRenderer", {})
    audio = captions.get("audioTracks", [])
    index = captions.get("defaultAudioTrackIndex", 0 if len(audio) == 1 else None)
    if isinstance(index, int) and 0 <= index < len(audio):
        default = audio[index]
        if track_id := default.get("audioTrackId"):
            code = _code(track_id)
            if re.fullmatch("[a-z]{2,3}", code):
                return code
        sub = default.get("defaultCaptionTrackIndex")
        tracks = captions.get("captionTracks", [])
        if isinstance(sub, int) and 0 <= sub < len(tracks):
            return _code(tracks[sub]["languageCode"])
    return None


def _ordered(tracks: Iterable[yt.Transcript], preferred: str | None = None) -> list[yt.Transcript]:
    candidates = [t for t in tracks if _language(t) in LANGUAGES]
    generated = {_language(t) for t in candidates if t.is_generated}
    languages = {_language(t) for t in candidates}
    # A single ASR track is a useful hint. With multiple dubs, API order is arbitrary.
    if not preferred:
        if len(generated) == 1:
            preferred = next(iter(generated))
        elif "en" in languages:
            preferred = "en"
        elif len(languages) == 1:
            preferred = next(iter(languages))
    return sorted(
        (track for track in candidates if _language(track) == preferred),
        key=lambda track: track.is_generated,
    )


_CUE = re.compile(
    r"[\[(]\s*(?:(?:dramatic|background|upbeat|soft|instrumental)\s+)?"
    r"(?:music|muzyka|musik|musique|música|applause|laughter|oklaski|śmiech|silence|cisza)"
    r"\s*[\])]|[♪♫♬]|</?(?:i|b|u|font|c|ruby|rt)(?:\s+[^>]*)?>|[\x00-\x1f\u200b\u200e\u200f\ufeff]",
    re.IGNORECASE,
)
_STOP = re.compile(r"""[.!?…。！？]["’”'»)]*$""")


@dataclass
class _Line:
    start: float
    end: float
    text: str
    marks: dict[int, float] = field(default_factory=dict)


def _line(parts: list[tuple[str, float | None]], start: float, end: float) -> _Line | None:
    """Map the first character of each timed piece to the cleaned caption."""
    text = ""
    marks: dict[int, float] = {}
    for value, stamp in parts:
        # Keep spaces supplied by YouTube. Adjacent pieces can be punctuation
        # or parts of the same word, especially in scripts without spaces.
        value = _CUE.sub(" ", unescape(value))
        if not text.strip():
            value = value.lstrip().removeprefix(">>").lstrip()
        if text.endswith(" "):
            value = value.lstrip()
        value = re.sub(r"\s+", " ", value)
        if value.strip() and stamp is not None:
            marks[len(text) + int(value.startswith(" "))] = stamp
        text += value
    text = text.strip()
    if not any(char.isalnum() for char in text):
        return None
    return _Line(start, end, text, marks)


def _timed_lines(events: list[dict]) -> list[_Line]:
    lines = []
    for event in events:
        parts = event.get("segs")
        if not parts:
            continue
        start, duration = event["tStartMs"], event.get("dDurationMs", 0)
        if not all(type(ms) is int and ms >= 0 for ms in (start, duration)):
            raise ValueError("Invalid caption time")
        pieces = []
        last = 0
        for i, part in enumerate(parts):
            offset = part.get("tOffsetMs", 0 if i == 0 else None)
            stamp = None
            if offset is not None:
                if type(offset) is not int or not last <= offset <= duration:
                    raise ValueError("Invalid word time")
                stamp = (start + offset) / 1000
                last = offset
            pieces.append((part["utf8"], stamp))
        if line := _line(pieces, start / 1000, (start + duration) / 1000):
            lines.append(line)
    if not any(t > line.start for line in lines for t in line.marks.values()):
        # A JSON3 track may only have whole rows. Their first timestamps are
        # not evidence that the final words were individually located.
        for line in lines:
            line.marks.clear()
    return lines


def _word_captions(session: _PublicSession, track: yt.Transcript) -> list[_Line]:
    # The library flattens automatic captions to display rows. Request the
    # same public text track in JSON3 when its URL is available in 1.x.
    url = getattr(track, "_url", None)
    if not track.is_generated or not isinstance(url, str):
        return []
    target = urlsplit(url)
    if target.path != "/api/timedtext" or "exp=xpe" in target.query:
        return []
    response = session.get(url, params={"fmt": "json3"})
    if response.status_code == 429:
        raise yt.RequestBlocked(track.video_id)
    if response.status_code in {400, 404, 406}:
        return []
    response.raise_for_status()
    try:
        return _timed_lines(response.json()["events"])
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        # Unsupported format or incomplete timestamps: use the plain transcript.
        return []


def _segments(captions: Iterable[yt.FetchedTranscriptSnippet | _Line]) -> list[Segment]:
    cues: list[_Line] = []
    for cue in sorted(captions, key=lambda c: c.start):
        if isinstance(cue, _Line):
            line = cue
        else:
            line = _line([(cue.text, None)], cue.start, cue.start + cue.duration)
        if line is None or not 0 <= line.start <= line.end < math.inf:
            continue
        if cues and line.start == cues[-1].start:
            previous = cues[-1]
            if previous.text != line.text:
                previous.text += " " + line.text
                previous.marks.clear()
            previous.end = max(previous.end, line.end)
        else:
            cues.append(line)

    items: list[Segment] = []
    for i, line in enumerate(cues):
        start, end, text = line.start, line.end, line.text
        next_start = cues[i + 1].start if i + 1 < len(cues) else None
        if start == end:
            end = next_start or start + 1
        if next_start is not None:
            end = min(end, next_start)
        # Keep the word marks inside the visible row. Overlapping subtitle
        # windows should never produce an inverted or zero-length sentence.
        marks = {p: t for p, t in line.marks.items() if start <= t < end}
        boundaries = {0}
        position = 0
        for part in sentences(text):
            position = text.index(part, position)
            boundaries.add(position)
            position += len(part)
        previous_stamp = None
        for p, stamp in marks.items():
            if previous_stamp is not None and _clause_pause(text[:p], previous_stamp, stamp):
                boundaries.add(p)
            previous_stamp = stamp

        # Interpolate only where there is no individual word timestamp.
        starts = sorted(boundaries)
        times = [marks.get(p, start + (end - start) * p / len(text)) for p in starts]
        if any(a >= b for a, b in pairwise(times)):
            times = [start + (end - start) * p / len(text) for p in starts]
        for j, left in enumerate(times):
            right = times[j + 1] if j + 1 < len(times) else end
            lo, hi = starts[j], starts[j + 1] if j + 1 < len(starts) else len(text)
            part = text[lo:hi].strip()
            last = max(
                (t for p, t in marks.items() if lo <= p < hi and left <= t < right), default=None
            )
            if items:
                previous = items[-1]
                if (
                    j == 0
                    and left - previous.end < 0.6
                    and not _STOP.search(previous.text)
                    and not _clause_pause(previous.text, previous.last_word_start, left)
                    and len(previous.text) + len(part) <= 235
                    and right - previous.start <= 19
                ):
                    previous.text += " " + part
                    previous.end = right
                    previous.last_word_start = last
                    continue
            items.append(
                Segment(id=len(items) + 1, start=left, end=right, text=part, last_word_start=last)
            )
    return items


def _clause_pause(text: str, previous: float | None, start: float) -> bool:
    # Word times are onsets, so allow for the duration of the preceding word.
    return (
        previous is not None
        and start - previous >= 1.5
        and text.rstrip().endswith((",", ";", ":", "，", "、", "；", "—"))
    )


def fetch_captions(video_id: str, source_lang: str | None = None) -> tuple[list[Segment], str]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Nieprawidłowy identyfikator filmu YouTube.")
    try:
        with _PublicSession() as session:
            session.trust_env = False
            tracks = list(yt.YouTubeTranscriptApi(http_client=session).list(video_id))
            if not tracks:
                raise yt.TranscriptsDisabled(video_id)
            preferred = source_lang or session.original_lang
            available = _ordered(tracks, preferred)
            for track in available:
                items = _segments(_word_captions(session, track) or track.fetch())
                if items:
                    return items, _language(track)
    except (yt.TranscriptsDisabled, yt.NoTranscriptFound):
        raise ValueError(
            "Brak publicznych napisów. Wybierz inny film lub wgraj własne audio."
        ) from None
    except (yt.VideoUnavailable, yt.VideoUnplayable, yt.AgeRestricted):
        raise ValueError("Film jest niedostępny, prywatny lub wymaga zalogowania.") from None
    except (yt.RequestBlocked, yt.PoTokenRequired, yt.FailedToCreateConsentCookie):
        raise ValueError(
            "YouTube ograniczył dostęp do napisów. Spróbuj później lub wgraj własne audio."
        ) from None
    except (requests.RequestException, yt.YouTubeRequestFailed):
        raise ValueError(
            "Nie udało się połączyć z YouTube. Sprawdź internet i spróbuj ponownie."
        ) from None
    except (
        yt.YouTubeTranscriptApiException,
        ParseError,
        LookupError,
        TypeError,
        AttributeError,
        ValueError,
    ):
        raise ValueError(
            "YouTube nie udostępnił czytelnych napisów. Wybierz inny film lub wgraj własne audio."
        ) from None
    if not available:
        languages = sorted({_language(t).upper() for t in tracks if _language(t) in LANGUAGES})
        if not languages:
            raise ValueError("Ten film nie ma napisów w języku obsługiwanym przez tłumacza.")
        reason = (
            "Brak napisów dla wybranego języka."
            if preferred
            else "Nie można ustalić języka oryginału."
        )
        raise ValueError(
            f"{reason} Wybierz dostępny język ({', '.join(languages)}) i spróbuj ponownie."
        )
    raise ValueError("Napisy nie zawierają wypowiedzi do przeczytania. Wybierz inny film.")
