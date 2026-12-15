from pathlib import Path
from typing import Protocol


class TTSEngine(Protocol):
    def synthesize(self, text: str, voice: str, output: Path) -> None: ...


# A static allowlist keeps the picker usable offline and protects model paths.
EDGE_VOICES = {
    "pl": {"pl-PL-ZofiaNeural": "Zofia", "pl-PL-MarekNeural": "Marek"},
    "en": {"en-US-JennyNeural": "Jenny", "en-US-GuyNeural": "Guy"},
    "de": {"de-DE-TanjaNeural": "Tanja", "de-DE-ChristophNeural": "Christoph"},
    "es": {"es-ES-ElviraNeural": "Elvira", "es-ES-AlvaroNeural": "Álvaro"},
    "fr": {"fr-FR-YvetteNeural": "Yvette", "fr-FR-YvesNeural": "Yves"},
    "it": {"it-IT-IsabellaNeural": "Isabella", "it-IT-DiegoNeural": "Diego"},
    "uk": {"uk-UA-PolinaNeural": "Polina", "uk-UA-OstapNeural": "Ostap"},
    "cs": {"cs-CZ-VlastaNeural": "Vlasta", "cs-CZ-AntoninNeural": "Antonín"},
    "ru": {"ru-RU-SvetlanaNeural": "Swietłana", "ru-RU-DmitryNeural": "Dmitrij"},
    "ja": {"ja-JP-NanamiNeural": "Nanami", "ja-JP-KeitaNeural": "Keita"},
}
MATCHA_VOICES = {"pl": {"male_voxcpm_2": "Głos męski", "female_voxcpm_2": "Głos żeński"}}
PIPER_VOICES = {
    "pl": {"pl_PL-gosia-medium": "Gosia", "pl_PL-darkman-medium": "Darkman"},
    "en": {"en_US-amy-medium": "Amy", "en_US-ryan-medium": "Ryan"},
    "de": {"de_DE-kerstin-medium": "Kerstin", "de_DE-thorsten-medium": "Thorsten"},
    "es": {"es_ES-davefx-medium": "Dave"},
    "fr": {"fr_FR-siwis-medium": "Siwis", "fr_FR-tom-medium": "Tom"},
    "it": {"it_IT-paola-medium": "Paola", "it_IT-serena-medium": "Serena"},
    "uk": {"uk_UA-lada-medium": "Lada"},
    "cs": {"cs_CZ-kasandra-medium": "Kasandra", "cs_CZ-jirka-medium": "Jirka"},
    "ru": {"ru_RU-irina-medium": "Irina", "ru_RU-dmitri-medium": "Dmitrij"},
}


def voices(engine: str, lang: str) -> dict[str, str]:
    if engine == "matcha":
        return MATCHA_VOICES.get(lang, {}).copy()
    if engine == "edge-tts":
        return EDGE_VOICES.get(lang, {}).copy()
    if engine == "piper":
        return PIPER_VOICES.get(lang, {}).copy()
    raise ValueError("Nieznany silnik syntezy mowy.")


def get_engine(engine: str) -> TTSEngine:
    if engine == "matcha":
        from .matcha_engine import MatchaEngine

        return MatchaEngine()
    if engine == "edge-tts":
        from .edge_tts_engine import EdgeTTSEngine

        return EdgeTTSEngine()
    if engine == "piper":
        from .piper_engine import PiperEngine

        return PiperEngine()
    raise ValueError("Nieznany silnik syntezy mowy.")
