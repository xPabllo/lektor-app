from unittest.mock import Mock

import pytest
import requests
import youtube_transcript_api as yt

from app.youtube_captions import _PublicSession, fetch_captions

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
        (2, 4, 7.5, "The sun is out."),
        (3, 9, 10, "Much later."),
    ]
    automatic.fetch.assert_not_called()
    polish.fetch.assert_not_called()


def test_polish_can_be_used_directly(monkeypatch) -> None:
    tracks = [track("fr", auto=True), track("pl_PL", Cue("(Muzyka) Dzień dobry.", 3, 2))]
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(return_value=tracks))
    items, source = fetch_captions(VIDEO_ID)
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
