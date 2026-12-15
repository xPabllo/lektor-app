import pytest

from app.translate.nllb_tr import NllbTranslator


def test_skip_identity_and_blank_segments() -> None:
    translator = NllbTranslator()
    assert translator.translate("Cześć!", "pl", "pl") == "Cześć!"
    assert translator.translate("  ", "en", "pl") == ""


def test_unsupported_language() -> None:
    with pytest.raises(ValueError, match="NLLB"):
        NllbTranslator().translate("Hello", "xx", "pl")


@pytest.mark.integration
def test_nllb_english_to_polish() -> None:
    translator = NllbTranslator()
    result = translator.translate("In the morning, the city is still asleep.", "en", "pl")
    assert "miasto" in result.lower()
