from typing import Protocol

from pydantic import SecretStr

from ..config import settings


class Translator(Protocol):
    def translate(
        self, text: str, source: str, target: str, previous: str = "", following: str = ""
    ) -> str: ...


def read_key(secret: SecretStr | None) -> str:
    return secret.get_secret_value().strip() if secret else ""


def providers() -> list[str]:
    available = ["nllb"]
    if read_key(settings.deepl_api_key):
        available.insert(0, "deepl")
    if read_key(settings.openai_api_key):
        available.append("openai")
    return available


def get_translator(provider: str) -> Translator:
    if provider not in providers():
        raise ValueError("Dostawca jest niedostępny. Sprawdź klucz API w .env lub wybierz NLLB.")
    if provider == "deepl":
        from .deepl_tr import DeepLTranslator

        return DeepLTranslator()
    if provider == "openai":
        from .openai_tr import OpenAITranslator

        return OpenAITranslator()
    from .nllb_tr import NllbTranslator

    return NllbTranslator()
