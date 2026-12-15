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


class _PublicSession(requests.Session):
    """Keep the text client anonymous, including on redirects."""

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
        return super().send(request, **kwargs)


def _language(track: yt.Transcript) -> str:
    code = re.split("[-_]", track.language_code.lower())[0]
    return {"iw": "he", "in": "id"}.get(code, code)


def _ordered(tracks: Iterable[yt.Transcript]) -> list[yt.Transcript]:
    candidates = [t for t in tracks if _language(t) in LANGUAGES]
    native = {_language(t) for t in candidates if t.is_generated}

    def priority(track: yt.Transcript) -> int:
        lang = _language(track)
        if not track.is_generated:
            if lang in native:
                return 0
            if lang == "pl":
                return 1
            if lang == "en" and not native:
                return 2
        return 3 if lang in native else 4

    return sorted(candidates, key=priority)


_CUE = re.compile(
    r"\[[^\]\n]{1,100}\]|\((?:[^()\n]{0,40}\b)?"
    r"(?:music|muzyka|musik|musique|música|applause|laughter|oklaski|śmiech|silence|cisza)"
    r"\b[^()\n]{0,40}\)|[♪♫♬]|<[^>]{1,200}>|[\x00-\x1f\u200b\u200e\u200f\ufeff]",
    re.IGNORECASE,
)
_STOP = re.compile(r"""[.!?…。！？]["’”'»)]*$""")
_SOUND = re.compile(
    r"(?:music|muzyka|musik|musique|música|applause|laughter|oklaski|śmiech)[.!]?", re.IGNORECASE
)


def _segments(captions: Iterable[yt.FetchedTranscriptSnippet]) -> list[Segment]:
    items: list[Segment] = []
    for cue in sorted(captions, key=lambda c: c.start):
        start, end = cue.start, cue.start + cue.duration
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            continue
        text = " ".join(_CUE.sub(" ", unescape(cue.text)).split()).removeprefix(">>").strip()
        if not any(char.isalnum() for char in text) or _SOUND.fullmatch(text):
            continue
        if items:
            prev = items[-1]
            if start < prev.end and prev.text == text:
                prev.end = max(prev.end, end)
                continue
            # Caption duration describes screen visibility and may overlap the next line.
            if start - prev.start < 0.1 or (
                start <= prev.end + 0.4
                and end - prev.start <= 7
                and len(prev.text) + len(text) <= 135
                and not _STOP.search(prev.text)
            ):
                prev.text += " " + text
                prev.end = max(prev.end, end)
                continue
            prev.end = min(prev.end, start)
        items.append(Segment(id=len(items) + 1, start=start, end=end, text=text))
    return items


def fetch_captions(video_id: str) -> tuple[list[Segment], str]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("Nieprawidłowy identyfikator filmu YouTube.")
    try:
        with _PublicSession() as session:
            session.trust_env = False
            tracks = list(yt.YouTubeTranscriptApi(http_client=session).list(video_id))
            if not tracks:
                raise yt.TranscriptsDisabled(video_id)
            available = _ordered(tracks)
            for track in available[:3]:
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
        raise ValueError("Ten film nie ma napisów w języku obsługiwanym przez tłumacza.")
    raise ValueError("Napisy nie zawierają wypowiedzi do przeczytania. Wybierz inny film.")
