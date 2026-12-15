import deepl

from ..config import settings
from .base import read_key
from .parts import combine, sentences


class DeepLTranslator:
    def __init__(self) -> None:
        # DeepLClient replaced Translator in newer versions of the SDK.
        client = getattr(deepl, "DeepLClient", deepl.Translator)
        try:
            self.client = client(read_key(settings.deepl_api_key))
        except (deepl.DeepLException, OSError, ValueError):
            raise ValueError(
                "Nie udało się uruchomić DeepL. Sprawdź DEEPL_API_KEY w .env."
            ) from None

    def translate(
        self, text: str, source: str, target: str, previous: str = "", following: str = ""
    ) -> str:
        if source == target or not text.strip():
            return text.strip()
        target_code = {"en": "EN-US", "pt": "PT-PT"}.get(target, target.upper())
        parts = sentences(text)
        translated = []
        try:
            # One request for ordinary segments, with a separate result per sentence.
            for offset in range(0, len(parts), 50):
                group = parts[offset : offset + 50]
                result = self.client.translate_text(
                    group[0] if len(group) == 1 else group,
                    source_lang=source.upper() if source and source != "auto" else None,
                    target_lang=target_code,
                    context="\n".join(filter(None, (previous, following))) or None,
                )
                translated.extend(item.text for item in ([result] if len(group) == 1 else result))
        except (deepl.DeepLException, OSError, ValueError):
            raise ValueError(
                "DeepL nie przetłumaczył segmentu. Sprawdź połączenie, klucz API i limit znaków."
            ) from None
        return combine(translated, len(parts), target)
