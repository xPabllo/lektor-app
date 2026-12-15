from unittest.mock import Mock

import pytest

from app.translate import nllb_tr
from app.translate.nllb_tr import NllbTranslator


def test_skip_identity_and_blank_segments() -> None:
    translator = NllbTranslator()
    assert translator.translate("Cześć!", "pl", "pl") == "Cześć!"
    assert translator.translate("  ", "en", "pl") == ""


def test_unsupported_language() -> None:
    with pytest.raises(ValueError, match="NLLB"):
        NllbTranslator().translate("Hello", "xx", "pl")


@pytest.fixture
def fake_nllb(monkeypatch: pytest.MonkeyPatch) -> Mock:
    # Echo one token per character to expose lost text or changed ordering.
    class Inputs(dict):
        def __init__(self, value: str):
            super().__init__(input_ids=value)
            self.input_ids = Mock(shape=(1, len(value)))

    tokenizer = Mock(eos_token_id=2)
    tokenizer.side_effect = lambda text, **kwargs: Inputs(text)
    tokenizer.decode.side_effect = lambda ids, **kwargs: ids[1]
    model = Mock()
    model.generate.side_effect = lambda **kwargs: [[2, kwargs["input_ids"], 2]]
    monkeypatch.setattr(nllb_tr, "_load", lambda: (tokenizer, model))
    return model


def test_repeated_sentences_are_translated_once_and_kept_in_order(fake_nllb: Mock) -> None:
    text = "Please wait! One more minute. Please wait!"
    assert NllbTranslator().translate(text, "en", "pl") == text
    assert [call.kwargs["input_ids"] for call in fake_nllb.generate.call_args_list] == [
        "Please wait!",
        "One more minute.",
    ]


@pytest.mark.parametrize("text", [" ".join(f"word{i}" for i in range(250)), "漢字" * 550])
def test_long_input_is_split_without_losing_text(fake_nllb: Mock, text: str) -> None:
    assert NllbTranslator().translate(text, "en", "pl") == text
    calls = fake_nllb.generate.call_args_list
    assert len(calls) > 1
    assert all(len(call.kwargs["input_ids"]) <= nllb_tr._INPUT_LIMIT for call in calls)


@pytest.mark.parametrize("partial", [[2, "partial", 1], [2, "partial", 3, 4, 2]])
def test_truncated_output_retries_the_entire_input_in_parts(
    monkeypatch: pytest.MonkeyPatch, fake_nllb: Mock, partial: list
) -> None:
    monkeypatch.setattr(nllb_tr, "_OUTPUT_LIMIT", 4)
    fake_nllb.generate.side_effect = [[partial], [[2, "Dzień", 2]], [[2, "dobry!", 2]]]
    assert NllbTranslator().translate("Good morning!", "en", "pl") == "Dzień dobry!"
    assert [call.kwargs["input_ids"] for call in fake_nllb.generate.call_args_list] == [
        "Good morning!",
        "Good",
        "morning!",
    ]


def test_repeated_incomplete_generation_fails_explicitly(fake_nllb: Mock) -> None:
    fake_nllb.generate.side_effect = lambda **kwargs: [[2, "partial", 1]]
    with pytest.raises(ValueError, match="nie ukończył"):
        NllbTranslator().translate("Hello", "en", "pl")
    fake_nllb.generate.assert_called_once()


def test_standalone_numbers_are_preserved_verbatim(fake_nllb: Mock) -> None:
    text = "12.5%, 10:30, 42!"
    assert NllbTranslator().translate(text, "en", "pl") == text
    fake_nllb.generate.assert_not_called()


@pytest.mark.integration
def test_nllb_english_to_polish() -> None:
    translator = NllbTranslator()
    result = translator.translate("In the morning, the city is still asleep.", "en", "pl")
    assert "miasto" in result.lower()
    # The unsegmented NLLB call dropped the entire second sentence in this example.
    text = "You can choose a blue cup, a green cup, or a red cup. The fourth cup is yellow."
    result = translator.translate(text, "en", "pl").lower()
    assert "niebiesk" in result and "żółt" in result
