"""test_gemini_fallback.py - Checks the model fallback logic with a fake Gemini. No internet needed."""
import pytest

from src.script.gemini_provider import GeminiScriptProvider


class FakeApiError(Exception):
    """Pretends to be Google's error, which carries an HTTP code."""
    def __init__(self, code):
        super().__init__(f"error {code}")
        self.code = code

class ReadError(Exception):
    """Pretends to be the HTTP library's 'connection dropped' error (it has no HTTP code)."""


def test_dropped_connection_moves_to_the_next_model():
    drop = ReadError("connection aborted")
    drop.__cause__ = ConnectionAbortedError(10053, "aborted")
    provider, calls = make_provider({"m1": drop, "m2": "answer"})
    assert provider._call_model("prompt") == "answer"
    assert calls == ["m1", "m2"]


def test_next_call_starts_with_the_model_that_worked():
    provider, calls = make_provider({"m1": FakeApiError(503), "m2": "answer"})
    provider._call_model("one")
    provider._call_model("two")
    assert calls == ["m1", "m2", "m2"]


def test_api_errors_with_a_code_are_never_mistaken_for_network_errors():
    from src.script.gemini_provider import _is_network_error
    assert not _is_network_error(FakeApiError(400))

def make_provider(outcomes):
    """A provider whose models answer (or fail) as listed in `outcomes`."""
    provider = GeminiScriptProvider.__new__(GeminiScriptProvider)  # skip the real setup
    provider._models = list(outcomes)
    provider._attempts = 1
    provider._retry_delay = 0
    calls = []

    def fake_call(model, prompt):
        calls.append(model)
        result = outcomes[model]
        if isinstance(result, Exception):
            raise result
        return result

    provider._call_one_model = fake_call
    return provider, calls


def test_moves_to_next_model_when_first_is_busy():
    provider, calls = make_provider({"m1": FakeApiError(503), "m2": "answer"})
    assert provider._call_model("prompt") == "answer"
    assert calls == ["m1", "m2"]


def test_moves_to_next_model_when_first_is_missing():
    provider, calls = make_provider({"m1": FakeApiError(404), "m2": "answer"})
    assert provider._call_model("prompt") == "answer"


def test_bad_key_stops_at_once():
    provider, calls = make_provider({"m1": FakeApiError(400), "m2": "answer"})
    with pytest.raises(FakeApiError):
        provider._call_model("prompt")
    assert calls == ["m1"]  # the second model was never tried


def test_all_models_failing_gives_clear_error():
    provider, _ = make_provider({"m1": FakeApiError(503), "m2": FakeApiError(503)})
    with pytest.raises(RuntimeError, match="All Gemini models failed"):
        provider._call_model("prompt")

def test_a_second_round_is_tried_when_every_model_is_busy():
    provider, calls = make_provider({"m1": FakeApiError(503), "m2": FakeApiError(503)})
    provider._rounds, provider._round_wait = 2, 0
    with pytest.raises(RuntimeError, match="All Gemini models failed"):
        provider._call_model("prompt")
    assert calls == ["m1", "m2", "m1", "m2"]


def test_a_busy_model_recovers_in_a_later_round():
    provider, calls = make_provider({"m1": FakeApiError(503), "m2": FakeApiError(503)})
    provider._rounds, provider._round_wait = 2, 0
    original = provider._call_one_model
    state = {"count": 0}

    def flaky(model, prompt):
        state["count"] += 1
        return "answer" if state["count"] > 2 else original(model, prompt)

    provider._call_one_model = flaky
    assert provider._call_model("prompt") == "answer"