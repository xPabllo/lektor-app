import json
import traceback
from unittest.mock import Mock

import deepl
import pytest
from openai import OpenAIError
from pydantic import SecretStr

from app.config import settings
from app.translate import openai_tr
from app.translate.base import get_translator, providers
from app.translate.parts import sentences


@pytest.fixture(autouse=True)
def clear_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "deepl_api_key", None)
    monkeypatch.setattr(settings, "openai_api_key", None)


def test_configured_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "deepl_api_key", SecretStr("  "))
    assert providers() == ["nllb"]
    assert get_translator("nllb").translate("Witaj", "pl", "pl") == "Witaj"
    for provider in ("deepl", "openai", "other"):
        with pytest.raises(ValueError, match="niedostępny"):
            get_translator(provider)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        openai_tr.OpenAITranslator()
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("mock"))
    assert providers() == ["nllb", "openai"]
    monkeypatch.setattr(settings, "deepl_api_key", SecretStr("mock"))
    assert providers() == ["deepl", "nllb", "openai"]


@pytest.fixture
def deepl_client(monkeypatch: pytest.MonkeyPatch) -> Mock:
    monkeypatch.setattr(settings, "deepl_api_key", SecretStr("mock"))
    client = Mock()
    monkeypatch.setattr(deepl, "DeepLClient", Mock(return_value=client), raising=False)
    return client


@pytest.fixture
def openai_client(monkeypatch: pytest.MonkeyPatch) -> Mock:
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("mock"))
    client = Mock()
    client.responses.create.return_value.status = "completed"
    monkeypatch.setattr(openai_tr, "OpenAI", Mock(return_value=client))
    return client


def test_deepl_language_codes_and_context(deepl_client: Mock) -> None:
    deepl_client.translate_text.return_value.text = " Hello! "
    translator = get_translator("deepl")
    assert translator.translate("Cześć!", "pl", "en", "Raz", "Dwa") == "Hello!"
    deepl_client.translate_text.assert_called_once_with(
        "Cześć!", source_lang="PL", target_lang="EN-US", context="Raz\nDwa"
    )
    assert translator.translate("Cześć!", "pl", "pl") == "Cześć!"
    assert deepl_client.translate_text.call_count == 1


def test_openai_translates_current_only_in_full(openai_client: Mock) -> None:
    create = openai_client.responses.create
    create.return_value.output_text = " Cześć! "
    assert get_translator("openai").translate("Hi!", "en", "pl", "Before", "After") == "Cześć!"
    kwargs = create.call_args.kwargs
    assert kwargs["store"] is False
    assert kwargs["model"] == settings.openai_model
    assert "only 'current'" in kwargs["instructions"]
    assert "Preserve every sentence" in kwargs["instructions"]
    assert json.loads(kwargs["input"]) == {
        "previous": "Before",
        "current": "Hi!",
        "following": "After",
    }
    create.return_value.output_text = " "
    with pytest.raises(ValueError, match="pustą"):
        get_translator("openai").translate("Hi!", "en", "pl")


def test_sentence_boundaries_keep_numbers_quotes_and_fragments() -> None:
    assert sentences('Dr. Lee paid 5.25. "Why?"\nOne more thing') == [
        "Dr. Lee paid 5.25.",
        '"Why?"',
        "One more thing",
    ]
    assert sentences("猫です。犬です！") == ["猫です。", "犬です！"]


def test_openai_rejects_missing_or_incomplete_sentences(openai_client: Mock) -> None:
    translator = get_translator("openai")
    response = openai_client.responses.create.return_value
    response.output_text = "Po pierwsze.\nPo drugie."
    assert translator.translate("First. Second.", "en", "pl") == "Po pierwsze. Po drugie."
    assert openai_client.responses.create.call_count == 1
    response.output_text = "Po pierwsze."
    with pytest.raises(ValueError, match="wszystkich zdań"):
        translator.translate("First. Second.", "en", "pl")
    response.status = "incomplete"
    with pytest.raises(ValueError, match="nie ukończyło"):
        translator.translate("First.", "en", "pl")


def test_deepl_preserves_all_sentences_in_one_request(deepl_client: Mock) -> None:
    translator = get_translator("deepl")
    deepl_client.translate_text.return_value = [Mock(text="Jedno."), Mock(text="Dwa.")]
    assert translator.translate("One. Two.", "en", "pl") == "Jedno. Dwa."
    deepl_client.translate_text.assert_called_once_with(
        ["One.", "Two."], source_lang="EN", target_lang="PL", context=None
    )
    deepl_client.translate_text.return_value = [Mock(text="Jedno.")]
    with pytest.raises(ValueError, match="wszystkich zdań"):
        translator.translate("One. Two.", "en", "pl")


def test_external_errors_are_redacted(deepl_client: Mock, openai_client: Mock) -> None:
    deepl_client.translate_text.side_effect = deepl.DeepLException("private diagnostic")
    openai_client.responses.create.side_effect = OpenAIError("private diagnostic")
    for provider in ("openai", "deepl"):
        with pytest.raises(ValueError, match="klucz API") as error:
            get_translator(provider).translate("Hello", "en", "pl")
        assert "private diagnostic" not in "".join(traceback.format_exception(error.value))
