import json
from itertools import pairwise
from unittest.mock import Mock

import pytest
import requests
import youtube_transcript_api as yt

from app.youtube_captions import (
    _original_language,
    _PublicSession,
    _segments,
    _timed_lines,
    fetch_captions,
)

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


def row(start, *pieces, duration=5000):
    return {
        "tStartMs": start,
        "dDurationMs": duration,
        "segs": [
            {"utf8": text, **({"tOffsetMs": offset} if offset is not None else {})}
            for text, offset in pieces
        ],
    }


def test_word_start_preserved_after_cleaning_and_merging(monkeypatch):
    # A long pause after a short word defeats character-based interpolation.
    events = [
        {"tStartMs": 0, "wWinId": 1},
        row(1000, (">> Look", None), (" here.", 500), (" [music]", 620), (" Now", 2450)),
        row(4010, ("\n", None)),
        row(4020, ("we", None), (" go.", 340), (" Yes!", 900), (" Yes!", 1550)),
    ]
    auto = track("en", auto=True)
    auto._url = "https://www.youtube.com/api/timedtext?v=abcdef&lang=en"
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(return_value=[auto]))
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({"events": events}).encode()
    send = Mock(return_value=response)
    monkeypatch.setattr(requests.Session, "send", send)
    items, _ = fetch_captions(VIDEO_ID)
    assert [(s.text, s.start, s.last_word_start) for s in items] == [
        ("Look here.", 1, 1.5),
        ("Now we go.", 3.45, 4.36),
        ("Yes!", 4.92, 4.92),
        ("Yes!", 5.57, 5.57),
    ]
    assert all(a.end <= b.start for a, b in pairwise(items))
    assert send.call_count == 1 and "fmt=json3" in send.call_args.args[0].url
    auto.fetch.assert_not_called()


def test_pause_between_clauses_within_and_across_rows():
    lines = _timed_lines(
        [
            row(1200, ("We", None), (" walk,", 350), (" then", 2800), (" stop,", 3300)),
            row(6600, ("then", None), (" listen", 1900), (" quietly.", 2500)),
        ]
    )
    items = _segments(lines)
    assert [(i.text, i.start) for i in items] == [
        ("We walk,", 1.2),
        ("then stop,", 4.0),
        ("then listen quietly.", 6.6),
    ]
    assert items[-1].last_word_start == 9.1


def test_json_rows_without_offsets_do_not_imply_word_precision():
    lines = _timed_lines([row(100, ("Here we", None)), row(1800, ("go again.", None))])
    items = _segments(lines)
    assert len(items) == 1 and items[0].text == "Here we go again."
    assert items[0].last_word_start is None


def test_word_marks_do_not_insert_spaces_or_keep_stage_directions():
    items = _segments(
        _timed_lines(
            [
                row(
                    1000,
                    ("[music]", None),
                    ("先生", 520),
                    ("。", 800),
                    ("また", 1840),
                    ("ね！", 2010),
                ),
            ]
        )
    )
    assert [(i.text, i.start) for i in items] == [("先生。", 1.52), ("またね！", 2.84)]


@pytest.mark.parametrize(
    "data",
    [
        b"not-json",
        b'{"events":[]}',
        json.dumps({"events": [row(400, ("First", None), (" second", 5100))]}).encode(),
        json.dumps({"events": [row(400, ("First", 700), (" second", 10))]}).encode(),
    ],
)
def test_plain_track_when_timed_format_unavailable(monkeypatch, data):
    auto = track("en", Cue("Full text.", 1, 4), auto=True)
    auto._url = "https://www.youtube.com/api/timedtext"
    monkeypatch.setattr(yt.YouTubeTranscriptApi, "list", Mock(return_value=[auto]))
    response = requests.Response()
    response.status_code = 200
    response._content = data
    monkeypatch.setattr(requests.Session, "send", Mock(return_value=response))
    items, _ = fetch_captions(VIDEO_ID)
    auto.fetch.assert_called_once()
    assert items[0].text == "Full text." and items[0].last_word_start is None
