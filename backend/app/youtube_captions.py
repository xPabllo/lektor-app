"""Import publicly available subtitle text and timestamps, never media streams."""

import math
import re
from collections.abc import Iterable
from html import unescape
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


def _segments(captions: Iterable[yt.FetchedTranscriptSnippet]) -> list[Segment]:
    cues = []
    for cue in sorted(captions, key=lambda c: c.start):
        start, end = cue.start, cue.start + cue.duration
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start <= end):
            continue
        text = " ".join(_CUE.sub(" ", unescape(cue.text)).split()).removeprefix(">>").strip()
        if not any(char.isalnum() for char in text):
            continue
        if cues and start == cues[-1][0]:
            _, old_end, old_text = cues.pop()
            text = old_text if text == old_text else old_text + " " + text
            end = max(end, old_end)
        cues.append((start, end, text))

    items: list[Segment] = []
    for i, (start, end, text) in enumerate(cues):
        # YouTube's display windows often overlap. Split a cue containing the end
        # of one sentence and the start of another within its own time window.
        next_start = cues[i + 1][0] if i + 1 < len(cues) else None
        if start == end:
            end = next_start or start + 1
        if next_start is not None:
            end = min(end, next_start)
        parts = sentences(text)
        position = 0
        for part in parts:
            position = text.index(part, position)
            left = start + (end - start) * position / len(text)
            position += len(part)
            right = end if position == len(text) else start + (end - start) * position / len(text)
            if items:
                previous = items[-1]
                adjacent = left - previous.end < 0.6
                if (
                    adjacent
                    and not _STOP.search(previous.text)
                    and (len(previous.text) + len(part) <= 235 and right - previous.start <= 19)
                ):
                    previous.text += " " + part
                    previous.end = right
                    continue
            items.append(Segment(id=len(items) + 1, start=left, end=right, text=part))
    return items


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
                items = _segments(track.fetch())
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
