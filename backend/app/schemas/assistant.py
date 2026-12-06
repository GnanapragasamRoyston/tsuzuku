"""Schémas de POST /me/assistant (phase 14, ADR 018)."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, PositiveInt


class AskRequest(BaseModel):
    type: Literal["ask"]
    # Bornée aussi par assistant.question_max_length (settings.yaml), vérifiée dans la route.
    question: str = Field(min_length=3, max_length=2000)


class ExplainRequest(BaseModel):
    type: Literal["explain"]
    media_id: PositiveInt


AssistantRequest = Annotated[AskRequest | ExplainRequest, Field(discriminator="type")]


class Source(BaseModel):
    n: int
    path: str
    heading: str


class AssistantResponse(BaseModel):
    type: Literal["ask", "explain"]
    answer: str
    # Modèle open source qui a répondu (None : réponse sans appel au modèle).
    model: str | None = None
    sources: list[Source] = Field(default_factory=list)
    # Explication d'une reco : les faits transmis au modèle, affichables tels quels.
    facts: dict[str, Any] | None = None
