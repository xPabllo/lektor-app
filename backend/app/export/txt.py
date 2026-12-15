from app.models import Segment


def render_txt(segments: list[Segment]) -> str:
    """Keep the original transcript readable, with one segment per line."""
    lines = (" ".join(segment.text.split()) for segment in segments)
    return "".join(f"{line}\n" for line in lines if line)
