import logging
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from transformers import NllbTokenizerFast, PreTrainedModel

logger = logging.getLogger("uvicorn.error")
MODEL = "facebook/nllb-200-distilled-600M"
FILES = (
    "config.json",
    "generation_config.json",
    "pytorch_model.bin",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)

# Whisper language codes mapped to FLORES language and script identifiers.
LANGUAGES = {
    "pl": "pol_Latn",
    "en": "eng_Latn",
    "de": "deu_Latn",
    "es": "spa_Latn",
    "fr": "fra_Latn",
    "it": "ita_Latn",
    "uk": "ukr_Cyrl",
    "cs": "ces_Latn",
    "ru": "rus_Cyrl",
    "ja": "jpn_Jpan",
    "zh": "zho_Hans",
    "yue": "yue_Hant",
    "ko": "kor_Hang",
    "pt": "por_Latn",
    "tr": "tur_Latn",
    "nl": "nld_Latn",
    "ar": "arb_Arab",
    "sv": "swe_Latn",
    "id": "ind_Latn",
    "hi": "hin_Deva",
    "fi": "fin_Latn",
    "vi": "vie_Latn",
    "he": "heb_Hebr",
    "el": "ell_Grek",
    "ro": "ron_Latn",
    "da": "dan_Latn",
    "hu": "hun_Latn",
    "ta": "tam_Taml",
    "no": "nob_Latn",
    "nn": "nno_Latn",
    "th": "tha_Thai",
    "ur": "urd_Arab",
    "hr": "hrv_Latn",
    "bg": "bul_Cyrl",
    "lt": "lit_Latn",
    "lv": "lvs_Latn",
    "fa": "pes_Arab",
    "sk": "slk_Latn",
    "sl": "slv_Latn",
    "sr": "srp_Cyrl",
    "et": "est_Latn",
    "be": "bel_Cyrl",
    "ca": "cat_Latn",
    "bs": "bos_Latn",
    "is": "isl_Latn",
    "ga": "gle_Latn",
    "cy": "cym_Latn",
    "eu": "eus_Latn",
    "ms": "zsm_Latn",
    "bn": "ben_Beng",
    "sw": "swh_Latn",
    "tl": "tgl_Latn",
    "hy": "hye_Armn",
    "ka": "kat_Geor",
    "az": "azj_Latn",
    "kk": "kaz_Cyrl",
    "gl": "glg_Latn",
    "mk": "mkd_Cyrl",
    "sq": "als_Latn",
    "mt": "mlt_Latn",
}
_lock = Lock()


def _snapshot() -> Path:
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        cache = Path(snapshot_download(MODEL, local_files_only=True))
        if all((cache / name).is_file() for name in FILES):
            return cache
    except LocalEntryNotFoundError:
        pass
    logger.info("Pobieranie modelu NLLB…")
    return Path(snapshot_download(MODEL, allow_patterns=list(FILES)))


@lru_cache(maxsize=1)
def _load() -> tuple["NllbTokenizerFast", "PreTrainedModel"]:
    from transformers import AutoModelForSeq2SeqLM, NllbTokenizerFast

    path = _snapshot()
    tokenizer = NllbTokenizerFast.from_pretrained(path, local_files_only=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(path, local_files_only=True)
    model.eval()
    return tokenizer, model


class NllbTranslator:
    def translate(
        self, text: str, source: str, target: str, previous: str = "", following: str = ""
    ) -> str:
        if source == target or not text.strip():
            return text.strip()
        if source not in LANGUAGES or target not in LANGUAGES:
            raise ValueError("NLLB nie obsługuje tej pary języków. Zmień język lub dostawcę.")

        import torch

        # The cached tokenizer's source-language prefix is mutable.
        with _lock, torch.inference_mode():
            tokenizer, model = _load()
            tokenizer.src_lang = LANGUAGES[source]
            inputs = tokenizer(text, return_tensors="pt")
            if inputs.input_ids.shape[1] > 512:
                raise ValueError("Segment jest za długi dla NLLB. Skróć tekst i spróbuj ponownie.")
            outputs = model.generate(
                **inputs,
                forced_bos_token_id=tokenizer.convert_tokens_to_ids(LANGUAGES[target]),
                max_new_tokens=512,
                num_beams=3,
            )
            return tokenizer.decode(outputs[0], skip_special_tokens=True).strip()
