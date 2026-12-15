from decimal import ROUND_HALF_UP, Decimal

from app.models import Segment


def _milliseconds(seconds: float) -> int:
    # Round once before splitting units so 59.9995 becomes the next full minute.
    return int((Decimal(str(seconds)) * 1000).to_integral_value(rounding=ROUND_HALF_UP))


def _timestamp(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, fraction = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{fraction:03}"


def format_srt_time(seconds: float) -> str:
    return _timestamp(_milliseconds(seconds))


def render_srt(segments: list[Segment], translated: bool = False) -> str:
    cues = []
    for segment in segments:
        text = segment.translated_text if translated else segment.text
        # A blank line ends an SRT cue, including in manually edited text.
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            continue
        start = _milliseconds(segment.start)
        end = max(_milliseconds(segment.end), start + 1)
        timing = f"{_timestamp(start)} --> {_timestamp(end)}"
        cues.append("\n".join([str(len(cues) + 1), timing, *lines, "", ""]))
    return "".join(cues)
