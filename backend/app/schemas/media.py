"""Schémas des routes /media."""

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class MediaSummary(BaseModel):
    """Ce qu'il faut pour afficher une carte d'œuvre."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    title_alt: str | None = None
    format: str | None = None
    episodes: int | None = None
    chapters: int | None = None
    start_year: int | None = None
    cover_url: str | None = None
    # Couleur dominante (#rrggbb) : le front la ramène à un ton de DESIGN.md pour la jaquette de
    # secours ; jamais affichée brute.
    cover_color: str | None = None
    popularity: int | None = None


class DropCurvePoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    episode: int
    nb_drops: int
    cumulative_share: float


class CriticalEpisodeOut(BaseModel):
    """Indicateurs de drop de l'œuvre (définitions : README § Définitions, ADR 003)."""

    model_config = ConfigDict(from_attributes=True)

    critical_episode: int
    critical_drop_share: float
    initial_drop_risk: float | None = None
    point_of_no_return: int | None = None
    drop_rate: float
    nb_drops: int
    nb_completed: int


class DailyStatsOut(BaseModel):
    """Dernier relevé MyAnimeList de l'œuvre (DAG mal_daily_ingest, ADR 017)."""

    model_config = ConfigDict(from_attributes=True)

    snapshot_date: dt.date
    score: float | None
    members: int | None


class MediaDetail(MediaSummary):
    synopsis: str | None = None
    airing_status: str | None = None
    duration_min: float | None = None
    creators: list[str] = []
    source: str | None = None
    age_rating: str | None = None
    genres: list[str] = []
    # Absents si l'œuvre n'a pas assez de drops pour un indicateur fiable (seuils du pipeline).
    critical: CriticalEpisodeOut | None = None
    drop_curve: list[DropCurvePoint] = []
    # None tant qu'aucun relevé MyAnimeList n'existe pour cette œuvre (hors saison et watchlist).
    latest_stats: DailyStatsOut | None = None


class CoverSuggestionIn(BaseModel):
    """Corps de POST /media/{id}/cover-suggestions. Borne large ici ; la vraie validation (hôtes,
    longueur de settings.yaml) est faite par cover_service.check_url."""

    model_config = ConfigDict(extra="forbid", strict=True)

    url: str = Field(min_length=1, max_length=2000)


class SearchResponse(BaseModel):
    query: str
    items: list[MediaSummary]


class PopularResponse(BaseModel):
    items: list[MediaSummary]


class SeriesEntry(MediaSummary):
    series_order: int  # position dans l'ordre de visionnage, à partir de 1


class SagaResponse(BaseModel):
    """« Dans la même saga » (fiche, ADR 019)."""

    name: str | None  # titre de la première œuvre sortie de la saga
    total: int  # nombre d'œuvres de la saga, celle de la fiche comprise
    series: list[SeriesEntry]  # saisons de la série de l'œuvre, vide si elle est seule
    others: list[MediaSummary]  # le reste, du plus ancien au plus récent (tronqué)
    others_total: int
