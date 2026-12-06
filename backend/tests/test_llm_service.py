"""Client LLM de l'assistant (ADR 018) : offre gratuite de Groq, relais entre modèles, sans réseau.

Les réponses simulées reprennent la forme des vraies réponses de Groq (API compatible OpenAI),
observées le 2026-12-06.
"""

import json

import httpx
import pytest

from app.core.config import REPO_ROOT, load_rules
from app.services import llm_service

RULES = load_rules(REPO_ROOT / "config" / "settings.yaml").assistant


def _ok(text, model="openai/gpt-oss-120b"):
    return httpx.Response(200, json={"model": model, "choices": [
        {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 50, "completion_tokens": 20}})  # fmt: skip


class Fake:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _client(fake, key="gsk_test"):
    return llm_service.LlmClient(RULES, api_key=key, transport=httpx.MockTransport(fake))


def test_sends_the_key_the_first_model_and_the_reasoning_settings():
    fake = Fake(_ok("Bonjour."))
    answer = _client(fake).complete("système", "question")
    assert answer.text == "Bonjour." and answer.model == RULES.models[0]
    req = fake.requests[0]
    assert req.url == f"{RULES.base_url}/chat/completions"
    assert req.headers["Authorization"] == "Bearer gsk_test"
    body = json.loads(req.content)
    assert body["model"] == RULES.models[0]
    assert body["messages"] == [{"role": "system", "content": "système"},
                                {"role": "user", "content": "question"}]  # fmt: skip
    assert body["max_completion_tokens"] == RULES.max_completion_tokens
    assert body["reasoning_effort"] == RULES.reasoning_effort


@pytest.mark.parametrize("failure", [
    httpx.Response(429, json={"error": {"message": "Rate limit reached"}}),
    httpx.Response(503),
    httpx.ReadTimeout("trop long"),
    _ok(""),  # tout le budget parti en raisonnement : réponse vide
])  # fmt: skip
def test_a_failing_model_hands_over_to_the_next_free_one(failure):
    fake = Fake(failure, _ok("Réponse du relais.", RULES.models[1]))
    answer = _client(fake).complete("s", "q")
    assert answer.text == "Réponse du relais." and answer.model == RULES.models[1]
    assert [json.loads(r.content)["model"] for r in fake.requests] == RULES.models[:2]


def test_unavailable_when_every_model_fails():
    fake = Fake(*[httpx.Response(429)] * len(RULES.models))
    with pytest.raises(llm_service.LlmUnavailable):
        _client(fake).complete("s", "q")
    assert len(fake.requests) == len(RULES.models)


def test_a_bad_key_is_not_retried_on_every_model():
    """401 : la clé est refusée, les autres modèles le seraient aussi."""
    fake = Fake(httpx.Response(401, json={"error": {"message": "Invalid API Key"}}))
    with pytest.raises(llm_service.LlmUnavailable):
        _client(fake).complete("s", "q")
    assert len(fake.requests) == 1


def test_disabled_without_key():
    client = llm_service.LlmClient(RULES, api_key=None)
    assert not client.enabled
    with pytest.raises(llm_service.LlmDisabled):
        client.complete("s", "q")
