import json
from itertools import pairwise
from unittest.mock import Mock

import pytest
import requests
import youtube_transcript_api as yt

from app.youtube_captions import _original_language, _PublicSession, _segments, fetch_captions

VIDEO_ID = "abcdefgh123"
Cue = yt.FetchedTranscriptSnippet


def track(code: str, *snippets: Cue, auto: bool = False) -> Mock:
    result = Mock(language_code=code, is_generated=auto)
    result.fetch.return_value = snippets
    return result


def test_choose_original_manual_track_and_clean_captions(monkeypatch) -> None:
    polish = track("pl", Cue("Przykład", 1, 2))
    automatic = track("en", auto=True)
    original = track(
        "en-US",
        Cue("[Music]", 0, 0.9),
        Cue(">> <i>Here</i> we\n", 1, 0.8),
        Cue("go &amp; run!", 1.9, 2.5),
        Cue("Much later.", 9, 1),
        Cue("The sun is out.", 4, 3),
        Cue("The sun is out.", 5, 2.5),
        Cue("♪", 7.5, 0.7),
        Cue("Bad timestamp", 8.5, -1),
    )
    monkeypatch.setattr(
        yt.YouTubeTranscriptApi, "list", Mock(return_value=[polish, automatic, original])
    )
    items, source = fetch_captions(VIDEO_ID)
    assert source == "en"
    assert [(s.id, s.start, s.end, s.text) for s in items] == [
        (1, 1, 4, "Here we go & run!"),
        (2, 4, 5, "The sun is out."),
        (3, 5, 7.5, "The sun is out."),
        (4, 9, 10, "Much later."),
    ]
    automatic.fetch.assert_not_called()
    polish.fetch.assert_not_called()


def test_polish_can_be_used_directly(monkeypatch) -> None:
    tracks = [track("fr", auto=True), track("pl_PL", Cue("(Muzyka) Dzień dobry.", 3, 2))]
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(return_value=tracks))
    items, source = fetch_captions(VIDEO_ID, "pl")
    assert source == "pl" and items[0].text == "Dzień dobry."


def test_nonverbal_captions(monkeypatch) -> None:
    music = track("en", Cue("(dramatic music)", 0, 3), Cue("[Applause]", 4, 1))
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(return_value=[music]))
    with pytest.raises(ValueError, match="wypowiedzi"):
        fetch_captions(VIDEO_ID)


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (yt.RequestBlocked(VIDEO_ID), "ograniczył"),
        (yt.PoTokenRequired(VIDEO_ID), "ograniczył"),
        (yt.TranscriptsDisabled(VIDEO_ID), "Brak publicznych"),
        (yt.VideoUnavailable(VIDEO_ID), "niedostępny"),
        (requests.Timeout(), "internet"),
    ],
)
def test_errors_are_localized(monkeypatch, failure, message) -> None:
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(side_effect=failure))
    with pytest.raises(ValueError, match=message):
        fetch_captions(VIDEO_ID)


def test_public_client_restricts_requests(monkeypatch) -> None:
    send = Mock(return_value=requests.Response())
    monkeypatch.setattr(requests.Session, "send", send)
    with pytest.raises(ValueError, match="identyfikator"):
        fetch_captions("https://example.com")
    with _PublicSession() as session:
        with pytest.raises(yt.YouTubeTranscriptApiException):
            session.get("https://www.youtube.com/videoplayback")
        with pytest.raises(yt.YouTubeTranscriptApiException):
            session.get("https://example.com/api/timedtext")
        session.get("https://www.youtube.com/api/timedtext", headers={"Cookie": "test=1"})
    assert send.call_count == 1
    assert "Cookie" not in send.call_args.args[0].headers
    assert send.call_args.kwargs["timeout"] == (5, 15)


def test_default_audio_track_overrides_alphabetical_subtitles(monkeypatch):
    metadata = {
        "captions": {
            "playerCaptionsTracklistRenderer": {
                "audioTracks": [{"audioTrackId": "ar.10"}, {"audioTrackId": "en-US.4"}],
                "defaultAudioTrackIndex": 1,
            }
        }
    }
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps(metadata).encode()
    monkeypatch.setattr(requests.Session, "send", Mock(return_value=response))
    arabic = track("ar", Cue("نعم", 1, 1), auto=True)
    english = track("en", Cue("Hello!", 1, 1), auto=True)

    def api(http_client):
        http_client.post("https://www.youtube.com/youtubei/v1/player")
        client = Mock()
        client.list.return_value = [arabic, track("bn", auto=True), track("nl", auto=True), english]
        return client

    monkeypatch.setattr(yt, "YouTubeTranscriptApi", api)
    items, lang = fetch_captions(VIDEO_ID)
    assert lang == "en" and items[0].text == "Hello!"
    arabic.fetch.assert_not_called()
    metadata["captions"]["playerCaptionsTracklistRenderer"]["defaultAudioTrackIndex"] = 0
    response._content = json.dumps(metadata).encode()
    assert fetch_captions(VIDEO_ID)[1] == "ar"
    assert fetch_captions(VIDEO_ID, "en")[1] == "en"


def test_choose_track_by_metadata_or_hint(monkeypatch):
    assert (
        _original_language(
            {
                "captions": {
                    "playerCaptionsTracklistRenderer": {
                        "audioTracks": [{"defaultCaptionTrackIndex": 1}],
                        "captionTracks": [{"languageCode": "de"}, {"languageCode": "fr-CA"}],
                    }
                }
            }
        )
        == "fr"
    )
    french = track("fr", Cue("Bonjour.", 1, 2), auto=True)
    english = track("en", Cue("Hello.", 1, 2), auto=True)
    arabic = track("ar", Cue("نعم", 1, 2), auto=True)
    listing = Mock(return_value=[arabic, french, english])
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", listing)
    assert fetch_captions(VIDEO_ID)[1] == "en"
    with pytest.raises(ValueError, match="Brak napisów"):
        fetch_captions(VIDEO_ID, "de")
    listing.return_value = [arabic, french]
    with pytest.raises(ValueError, match="ustalić"):
        fetch_captions(VIDEO_ID)
    assert fetch_captions(VIDEO_ID, "fr")[1] == "fr"
    arabic.fetch.assert_not_called()


def test_no_spoken_words_lost_between_lines():
    parts = _segments(
        [
            Cue("First sentence. Here is", 0, 3),
            Cue("the next one.", 2, 1),
            Cue("Yes!", 3, 1),
            Cue("Yes!", 3.5, 2),
            Cue("Keep [this text] in full.", 5, 0),
        ]
    )
    assert [s.text for s in parts] == [
        "First sentence.",
        "Here is the next one.",
        "Yes!",
        "Yes!",
        "Keep [this text] in full.",
    ]
    assert all(i.end <= j.start for i, j in pairwise(parts))
    assert parts[-1].end > parts[-1].start
