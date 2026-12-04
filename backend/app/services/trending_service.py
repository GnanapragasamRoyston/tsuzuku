"""Saison en cours, servie depuis la base (ADR 017).

Le DAG mal_daily_ingest écrit chaque jour les animes de la saison dans catalog.media_daily_stats
(API officielle MyAnimeList). L'API sert le DERNIER relevé, quel que soit son âge : il est daté,
et marqué `stale` au-delà de `trending_max_age_days` jours (job en panne), pour que le front le
dise. Aucun appel externe pendant une requête : l'ancien repli en direct sur Jikan est supprimé
(Jikan injoignable depuis la phase 6, et l'API n'a pas à détenir l'identifiant MyAnimeList).
"""

import datetime as dt
import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db.models import Media, MediaDailyStats

logger = logging.getLogger("tsuzuku_api.trending")

# Valeur historique de la source « MyAnimeList fraîche » en base (ADR 017).
DAILY_SOURCE = "jikan"


class TrendingUnavailable(Exception):
    """Aucun relevé de la saison en base (job jamais passé, ou table absente)."""


def trending(session: Session, max_age_days: int, today: dt.date | None = None) -> dict[str, Any]:
    today = today or dt.datetime.now(dt.UTC).date()
    try:
        # Dernier jour qui a des animes DE LA SAISON : un jour avec seulement la watchlist
        # (liste de saison vide au changement de saison) ne masque pas le relevé précédent.
        latest = session.scalar(
            select(func.max(MediaDailyStats.snapshot_date)).where(
                MediaDailyStats.source == DAILY_SOURCE, MediaDailyStats.in_season.is_(True)
            )
        )
        rows = (
            session.execute(
                select(Media, MediaDailyStats)
                .join(MediaDailyStats, MediaDailyStats.media_id == Media.id)
                .where(
                    MediaDailyStats.snapshot_date == latest,
                    MediaDailyStats.source == DAILY_SOURCE,
                    # La saison, pas la watchlist (animes suivis hors saison).
                    MediaDailyStats.in_season.is_(True),
                )
                # Classement : nombre de membres MAL décroissant (l'intérêt du public).
                .order_by(MediaDailyStats.members.desc().nulls_last(), Media.id)
            ).all()
            if latest is not None
            else []
        )
    except DBAPIError as exc:
        # Base injoignable (OperationalError) ou table pas encore créée (ProgrammingError).
        logger.warning("Relevé de la saison illisible (%s)", type(exc.orig).__name__)
        session.rollback()
        raise TrendingUnavailable from None
    if not rows:
        raise TrendingUnavailable
    return {
        "fetched_at": latest.isoformat(),
        "stale": (today - latest).days > max_age_days,
        "items": [
            {
                "mal_id": m.mal_id,
                "title": m.title,
                "cover_url": m.cover_url,
                "score": s.score,
                "members": s.members,
                "episodes": m.episodes,
                "airing_status": m.airing_status,
                "media_id": m.id,
            }
            for m, s in rows
        ],
    }
