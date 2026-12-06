"""POST /me/assistant : assistant IA (phase 14, ADR 018). Comptes connectés seulement, plafonds
quotidiens par compte et global (quota gratuit de Groq)."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_rules
from app.core.config import ApiRules
from app.db.session import get_session
from app.schemas.assistant import AskRequest, AssistantRequest, AssistantResponse
from app.services import assistant_service
from app.services.llm_service import LlmDisabled, LlmUnavailable

router = APIRouter(prefix="/me", tags=["assistant"])


def get_assistant(request: Request) -> assistant_service.AssistantState:
    state = request.app.state.assistant
    if not state.llm.enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant désactivé")
    return state


def _limit_reached(wait: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Plafond quotidien de l'assistant atteint, réessaie demain",
        headers={"Retry-After": str(wait)},
    )


def _call(state: assistant_service.AssistantState, user_id: int, system: str, prompt: str):
    wait = state.acquire(user_id)
    if wait:
        raise _limit_reached(wait)
    try:
        return state.llm.complete(system, prompt)
    except (LlmDisabled, LlmUnavailable):
        # Aucune réponse : la question est rendue (revue), une panne de Groq n'use pas le plafond.
        state.release(user_id)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Assistant indisponible pour le moment (quota gratuit atteint ou "
            "panne du fournisseur), réessaie plus tard",
        ) from None


@router.post("/assistant", response_model=AssistantResponse)
def assistant(
    body: Annotated[AssistantRequest, Body()],
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    rules: Annotated[ApiRules, Depends(get_rules)],
    state: Annotated[assistant_service.AssistantState, Depends(get_assistant)],
    request: Request,
) -> AssistantResponse:
    if isinstance(body, AskRequest):
        question = body.question.strip()
        if len(question) > rules.assistant.question_max_length:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Question trop longue ({rules.assistant.question_max_length} caractères au plus)",
            )
        found = assistant_service.passages(state, question, rules.assistant)
        if not found:
            return AssistantResponse(type="ask", answer=assistant_service.NOT_FOUND)
        answer = _call(
            state,
            user.id,
            assistant_service.ASK_SYSTEM,
            assistant_service.ask_prompt(question, found),
        )
        return AssistantResponse(type="ask", answer=answer.text, model=answer.model, sources=found)
    # Plafond vérifié AVANT de recalculer les recos (revue) : au-delà, aucun calcul pour rien.
    wait = state.retry_after(user.id)
    if wait:
        raise _limit_reached(wait)
    try:
        facts = assistant_service.explain_facts(
            session, user.id, body.media_id, rules, request.app.state.reco, request.app.state.drop
        )
    except assistant_service.NotRecommended:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Cette œuvre ne fait pas partie de tes recommandations"
        ) from None
    except assistant_service.ModelMissing:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Recommandations indisponibles pour le moment"
        ) from None
    answer = _call(
        state, user.id, assistant_service.EXPLAIN_SYSTEM, assistant_service.explain_prompt(facts)
    )
    return AssistantResponse(type="explain", answer=answer.text, model=answer.model, facts=facts)
