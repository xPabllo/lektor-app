"""Polish Matcha v2 inference from fixed ONNX weights, without remote Python code."""

import json
import re
import string
import textwrap
import wave
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np

from ..audio.ffmpeg_utils import encode_voice
from .base import MATCHA_VOICES

MODEL = "machinekind/Matcha-TTS-PL-Edge-v2"
REVISION = "8ac4956ca61f91732e99965a8645215f0a8bd383"
RATE = 22050
_lock = Lock()

# Model vocabulary in training order (Machinekind Matcha-TTS-PL-Edge-v2, frontend/text.py).
_SYMBOLS = (
    '_;:,.!?¡¿—…"«»“” '
    + string.ascii_uppercase
    + string.ascii_lowercase
    + "ɑɐɒæɓʙβɔɕçɗɖðʤəɘɚɛɜɝɞɟʄɡɠɢʛɦɧħɥʜɨɪʝɭɬɫɮʟɱɯɰŋɳɲɴøɵɸθœɶʘɹɺɾɻʀʁɽʂʃʈʧʉʊʋⱱʌɣɤʍχʎʏʑʐʒʔʡʕʢǀǁǂǃˈˌːˑʼʴʰʱʲʷˠˤ˞↓↑→↗↘'̩'ᵻ\u0303"
)
_TOKENS = {ch: pos for pos, ch in enumerate(_SYMBOLS)}


@lru_cache(maxsize=1)
def _phonemizer():
    from piper_tts.phonemize_espeak import EspeakPhonemizer

    return EspeakPhonemizer()


def _spoken_form(text: str) -> str:
    # Polish eSpeak reads a dot between digits as a space. Keep the written transcript intact.
    text = re.sub(r"\b([A-Za-z]+)[- ]?(\d+)\.(\d+)\b", r"\1 \2 kropka \3", text)
    text = re.sub(r"(?<=\d)\.(?=\d{1,2}\b)", ",", text)
    for token, reading in (("ChatGPT", "czat GPT"), ("OpenAI", "open ej aj"), ("AI", "ej aj")):
        text = re.sub(rf"\b{token}\b", reading, text)
    return text


def _phrases(text: str):
    from piper_tts.phonemize_espeak import ESPEAK_LOCK

    # Limit graph size with word-boundary splits, including for unpunctuated transcripts.
    for part in textwrap.wrap(
        _spoken_form(" ".join(text.split())), width=245, break_on_hyphens=False
    ):
        with ESPEAK_LOCK:
            sentences = _phonemizer().phonemize("pl", part)
        phones = " ".join("".join(words) for words in sentences).strip()
        sounds = [_TOKENS[c] for c in phones if c in _TOKENS]
        if not sounds:
            raise ValueError("Nie udało się odczytać tekstu. Sprawdź zapis wypowiedzi.")
        ids = np.zeros((1, len(sounds) * 2 + 1), dtype=np.int64)
        ids[0, 1::2] = sounds
        yield ids


@lru_cache(maxsize=2)
def _load(voice: str):
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    def file(name: str) -> str:
        filename = f"{voice}/{name}"
        try:
            return hf_hub_download(MODEL, filename, revision=REVISION, local_files_only=True)
        except LocalEntryNotFoundError:
            return hf_hub_download(MODEL, filename, revision=REVISION, token=False)

    config = json.loads(Path(file("voices.json")).read_text(encoding="utf-8"))
    defaults = config["defaults"]
    speaker = np.array([config["speakers"]["0"]["emb"]], dtype=np.float32)
    speaker += np.array(config["styles"][str(defaults["style"])]["emb"], dtype=np.float32)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    graphs = [
        ort.InferenceSession(file(name), options, providers=["CPUExecutionProvider"])
        for name in ("encoder_sdp.onnx", "decoder_t4.onnx", "vocoder.onnx")
    ]
    return (*graphs, speaker, defaults)


def _samples(ids, models, rng):
    encoder, decoder, vocoder, speaker, defaults = models
    # Leave more room for Polish word endings before tempo fitting.
    scales = np.array(
        [defaults["temperature"], defaults["length_scale"] * 1.07, 0.5], dtype=np.float32
    )
    mean, lengths = encoder.run(
        None,
        {
            "x": ids,
            "x_lengths": np.array([ids.shape[1]], dtype=np.int64),
            "spk_emb": speaker,
            "scales": scales,
            "z_dur": rng.standard_normal((1, 1, ids.shape[1]), dtype=np.float32),
        },
    )
    frames = int(lengths[0])
    # Match the U-Net downsampling stride. The mask excludes padding frames.
    padded = ((frames + 3) // 4) * 4
    latent = np.zeros((1, 80, padded), dtype=np.float32)
    latent[:, :, :frames] = mean[:, :, :frames]
    mask = np.zeros((1, 1, padded), dtype=np.float32)
    mask[:, :, :frames] = 1
    (mel,) = decoder.run(
        None,
        {
            "mu": latent,
            "mask": mask,
            "z": rng.standard_normal(latent.shape, dtype=np.float32),
            "spk_emb": speaker,
            "temperature": scales[:1].reshape(()),
        },
    )
    (wav,) = vocoder.run(None, {"mel": np.ascontiguousarray(mel[:, :, :frames])})
    if not wav.size or not np.isfinite(wav).all():
        raise ValueError("Matcha nie zwróciła nagrania. Wybierz inny głos.")
    return (np.clip(wav.reshape(-1), -1, 1) * 32767).astype("<i2").tobytes()


class MatchaEngine:
    def synthesize_wav(self, text: str, voice: str, output: Path) -> None:
        if voice not in MATCHA_VOICES["pl"] or not text.strip():
            raise ValueError("Wpisz tekst i wybierz dostępny polski głos Matcha.")
        output.parent.mkdir(parents=True, exist_ok=True)
        with _lock:
            try:
                models = _load(voice)
            except Exception as exc:
                raise ValueError(
                    "Nie można wczytać głosu Matcha. Przy pierwszym użyciu potrzebny jest internet. Możesz też wybrać Piper."
                ) from exc
            rng = np.random.default_rng()
            with wave.open(str(output), "wb") as stream:
                stream.setparams((1, 2, RATE, 0, "NONE", ""))
                for i, ids in enumerate(_phrases(text)):
                    if i:
                        stream.writeframesraw(bytes(2 * int(RATE * 0.1)))
                    stream.writeframesraw(_samples(ids, models, rng))
                stream.writeframesraw(bytes(2 * int(RATE * 0.08)))

    def synthesize(self, text: str, voice: str, output: Path) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            raw = Path(temp) / "preview.wav"
            self.synthesize_wav(text, voice, raw)
            encode_voice(raw, output)
