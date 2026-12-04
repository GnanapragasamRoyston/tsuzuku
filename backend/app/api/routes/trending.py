from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_rules
from app.core.config import ApiRules
from app.db.session import get_session
from app.schemas.trending import TrendingResponse
from app.services import trending_service

router = APIRouter(tags=["tendances"])


@router.get("/trending", response_model=TrendingResponse)
def get_trending(
    session: Annotated[Session, Depends(get_session)],
    rules: Annotated[ApiRules, Depends(get_rules)],
) -> TrendingResponse:
    try:
        return TrendingResponse(**trending_service.trending(session, rules.trending_max_age_days))
    except trending_service.TrendingUnavailable:
        detail = "Saison en cours indisponible : aucun relevé MyAnimeList en base pour l'instant"
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail) from None
