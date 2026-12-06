"""Client LLM de l'assistant (phase 14, ADR 018) : offre gratuite de Groq, modèles open source.

- API compatible OpenAI (POST /chat/completions), appelée avec httpx : pas de SDK de plus.
- Relais : les modèles de `assistant.models` sont essayés dans l'ordre. Une limite atteinte
  (429), une erreur serveur, un délai dépassé ou une réponse vide (budget parti en raisonnement)
  passent au suivant : chaque modèle a son propre quota gratuit. Une clé refusée (401/403)
  arrête tout : les autres modèles la refuseraient aussi.
- Sans clé, l'assistant est désactivé (LlmDisabled) : l'API démarre quand même.
- La clé n'est jamais journalisée ; seuls le modèle et le code d'erreur le sont.
"""

import logging
from dataclasses import dataclass

import httpx

from app.core.config import AssistantRules

logger = logging.getLogger("tsuzuku_api.llm")

RETRY_NEXT = frozenset({408, 409, 429, 500, 502, 503, 504})


class LlmDisabled(Exception):
    """Aucun fournisseur configuré (LLM_PROVIDER=none ou clé absente)."""


class LlmUnavailable(Exception):
    """Tous les modèles gratuits ont échoué (quotas atteints, panne, clé refusée)."""


@dataclass(frozen=True)
class LlmAnswer:
    text: str
    model: str


class LlmClient:
    def __init__(self, rules: AssistantRules, api_key: str | None,
                 transport: httpx.BaseTransport | None = None) -> None:  # fmt: skip
        self._rules = rules
        self.enabled = bool(api_key)
        self._http = httpx.Client(
            base_url=rules.base_url, timeout=rules.timeout_s, transport=transport,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
        )  # fmt: skip

    def close(self) -> None:
        self._http.close()

    def complete(self, system: str, user: str) -> LlmAnswer:
        if not self.enabled:
            raise LlmDisabled
        for model in self._rules.models:
            try:
                resp = self._http.post("/chat/completions", json={
                    "model": model,
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": user}],
                    "max_completion_tokens": self._rules.max_completion_tokens,
                    "reasoning_effort": self._rules.reasoning_effort,
                })  # fmt: skip
            except httpx.TransportError as exc:
                logger.warning("LLM %s : %s, modèle suivant", model, type(exc).__name__)
                continue
            if resp.status_code in (401, 403):
                logger.error("LLM : clé refusée (HTTP %d)", resp.status_code)
                raise LlmUnavailable("clé refusée")
            if not resp.is_success:
                level = logging.WARNING if resp.status_code in RETRY_NEXT else logging.ERROR
                logger.log(level, "LLM %s : HTTP %d, modèle suivant", model, resp.status_code)
                continue
            try:
                text = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            except (ValueError, KeyError, IndexError, TypeError):
                logger.warning("LLM %s : réponse illisible, modèle suivant", model)
                continue
            if not text:
                logger.warning("LLM %s : réponse vide, modèle suivant", model)
                continue
            return LlmAnswer(text=text, model=model)
        raise LlmUnavailable("aucun modèle gratuit disponible")
