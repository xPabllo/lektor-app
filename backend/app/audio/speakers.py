"""Group utterances by voice, using the existing Whisper timestamps."""

import wave
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ..models import Segment

if TYPE_CHECKING:
    from onnxruntime import InferenceSession

MODEL = "Wespeaker/wespeaker-voxceleb-resnet34"
REVISION = "ff1ac5bca8ef11e90662b879aa923979e0bd277b"
RATE = 16_000
MAX_SPEAKERS = 8
MIN_SIMILARITY = 0.38


@lru_cache(maxsize=1)
def _session() -> "InferenceSession":
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    def fetch(offline: bool) -> str:
        return hf_hub_download(
            MODEL, "voxceleb_resnet34.onnx", revision=REVISION, local_files_only=offline
        )

    try:
        try:
            path = fetch(True)
        except LocalEntryNotFoundError:
            path = fetch(False)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])
    except Exception as exc:
        raise ValueError(
            "Nie udało się wczytać modelu WeSpeaker. Przy pierwszym użyciu potrzebny jest internet."
        ) from exc


@lru_cache(maxsize=1)
def _filters() -> np.ndarray:
    # 80 triangular filters spaced uniformly on the mel scale between 20 Hz and Nyquist.
    mel = np.log1p(np.fft.rfftfreq(512, 1 / RATE)[:, None] / 700)
    edges = np.linspace(np.log1p(20 / 700), np.log1p(8000 / 700), 82)
    weights = 1 - np.abs(mel - edges[1:-1]) / (edges[1] - edges[0])
    return np.maximum(weights, 0).astype(np.float32)


def _features(samples: np.ndarray) -> np.ndarray:
    # WeSpeaker expects mean-normalized Kaldi filterbanks, 25 ms frames, 10 ms hop.
    frames = np.lib.stride_tricks.sliding_window_view(samples, 400)[::160]
    frames = frames - frames.mean(axis=1, keepdims=True)
    frames[:, 1:] -= 0.97 * frames[:, :-1]
    frames[:, 0] *= 0.03
    spectrum = np.fft.rfft(frames * np.hamming(400), n=512)
    power = (np.abs(spectrum) ** 2).astype(np.float32)
    bands = np.log(np.maximum(power @ _filters(), np.finfo(np.float32).eps))
    return (bands - bands.mean(axis=0))[None, :, :]


def _unit(vector: np.ndarray) -> np.ndarray:
    return vector / max(np.linalg.norm(vector), 1e-10)


def _cluster(embeddings: list[np.ndarray | None], durations: list[float]) -> list[int]:
    # Enroll longer, more stable samples first. Short interjections can match an
    # existing centroid but should not create a new speaker on their own.
    centers: list[np.ndarray] = []
    labels = [0] * len(embeddings)
    for i in sorted(range(len(labels)), key=durations.__getitem__, reverse=True):
        vector = embeddings[i]
        if vector is None:
            continue
        scores = [float(_unit(center) @ vector) for center in centers]
        can_enroll = durations[i] >= 0.9 and len(centers) < MAX_SPEAKERS
        if not scores or (can_enroll and max(scores) < MIN_SIMILARITY):
            centers.append(vector.copy())
            labels[i] = len(centers)
        else:
            best = int(np.argmax(scores))
            labels[i] = best + 1
            if scores[best] >= MIN_SIMILARITY:
                centers[best] += vector

    # Very short or silent cues inherit the previous speaker, or the first audible one.
    current = next((label for label in labels if label), 1)
    ordered: dict[int, int] = {}
    for i, label in enumerate(labels):
        current = label or current
        labels[i] = ordered.setdefault(current, len(ordered) + 1)
    return labels


def diarize(path: Path, items: list[Segment], progress: Callable[[int], None]) -> list[int]:
    if len(items) < 2:
        progress(100)
        return [1] * len(items)

    embeddings: list[np.ndarray | None] = []
    durations = []
    with wave.open(str(path), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("Do rozróżnienia mówców potrzebne jest nagranie WAV 16 kHz mono.")
        for i, item in enumerate(items):
            start = min(wav.getnframes(), round(item.start * RATE))
            wav.setpos(start)
            length = min(10 * RATE, max(0, round(item.end * RATE) - start))
            pcm = np.frombuffer(wav.readframes(length), dtype="<i2").astype(np.float32)
            durations.append(len(pcm) / RATE)
            embedding = None
            if len(pcm) >= RATE * 0.35 and np.any(pcm):
                result = _session().run(["embs"], {"feats": _features(pcm)})
                embedding = _unit(result[0][0])
            embeddings.append(embedding)
            progress(int(98 * (i + 1) / len(items)))
    labels = _cluster(embeddings, durations)
    progress(100)
    return labels
