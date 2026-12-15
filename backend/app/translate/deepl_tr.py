import deepl

from ..config import settings
from .base import read_key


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
        try:
            translated = self.client.translate_text(
                text,
                source_lang=source.upper() if source and source != "auto" else None,
                target_lang=target_code,
                context="\n".join(filter(None, (previous, following))) or None,
            ).text.strip()
        except (deepl.DeepLException, OSError, ValueError):
            raise ValueError(
                "DeepL nie przetłumaczył segmentu. Sprawdź połączenie, klucz API i limit znaków."
            ) from None
        if not translated:
            raise ValueError("DeepL zwrócił pustą odpowiedź. Ponów tłumaczenie.")
        return translated
