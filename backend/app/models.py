from typing import Literal

from pydantic import BaseModel, Field

WhisperModel = Literal["tiny", "base", "small", "medium", "large-v3"]
Stage = Literal[
    "uploaded",
    "captions",
    "transcribing",
    "transcribed",
    "translating",
    "translated",
    "synthesizing",
    "done",
    "error",
]
BUSY = {"uploaded", "captions", "transcribing", "translating", "synthesizing"}


class Segment(BaseModel):
    id: int = Field(gt=0)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    last_word_start: float | None = Field(default=None, ge=0)
    text: str
    translated_text: str = ""
    target_lang: str | None = None
    tts_file: str | None = None
    tts_duration: float = 0
    tempo: float = 1
    edited: bool = False
    overflow: bool = False
    playback_start: float | None = None
    speaker: int | None = None


class Job(BaseModel):
    job_id: str
    root_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    parent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    version: int = Field(default=1, ge=1)
    filename: str
    video_id: str | None = None
    automatic: bool = False
    whisper_model: WhisperModel
    source_lang: str | None = None
    target_lang: str | None = None
    stage: Stage = "uploaded"
    progress: int = Field(default=0, ge=0, le=100)
    message: str = "Plik czeka na transkrypcję."
    error: str | None = None
    duration: float = 0
    provider: str | None = None
    engine: str | None = None
    voice: str | None = None
    max_tempo: float = 1.15
    speaker_voices: dict[int, str] = Field(default_factory=dict)


class JobStatus(Job):
    title: str | None = None


class HistoryEntry(JobStatus):
    created_at: str
    updated_at: str
    has_audio: bool


class HistoryPage(BaseModel):
    items: list[HistoryEntry]
    total: int


class RenameRequest(BaseModel):
    title: str | None = Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1F\x7F]+$")
    model_config = {"str_strip_whitespace": True}


LANGUAGES = {
    "pl": "Polski",
    "en": "Angielski",
    "de": "Niemiecki",
    "es": "Hiszpański",
    "fr": "Francuski",
    "it": "Włoski",
    "uk": "Ukraiński",
    "cs": "Czeski",
    "ru": "Rosyjski",
    "ja": "Japoński",
}


class YouTubeRequest(BaseModel):
    video_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{11}$")
    source_lang: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    voice: str = "male_voxcpm_2"
    parent_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


class Edit(BaseModel):
    id: int = Field(gt=0)
    text: str | None = Field(default=None, max_length=5000)
    translated_text: str | None = Field(default=None, max_length=5000)
    start: float | None = None
    end: float | None = None


class TranslationRequest(BaseModel):
    target_lang: str = "pl"
    provider: str | None = None


class SpeechRequest(BaseModel):
    engine: Literal["edge-tts", "piper", "xtts", "matcha"] | None = None
    speaker_voices: dict[int, str] | None = None
    voice: str | None = None
    max_tempo: float | None = Field(default=None, ge=1.0, le=4.0)


class RegenerateRequest(SpeechRequest):
    edits: list[Edit] | None = None


class DraftResult(BaseModel):
    job: JobStatus
    items: list[Segment]
