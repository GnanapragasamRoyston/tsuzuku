"""Schémas de /trending (saison en cours, source MyAnimeList, ADR 017)."""

from pydantic import BaseModel


class TrendingItem(BaseModel):
    mal_id: int
    title: str
    cover_url: str | None = None
    score: float | None = None
    members: int | None = None
    episodes: int | None = None
    airing_status: str | None = None
    # Lien vers la fiche Tsuzuku (toujours présent : le job ajoute l'anime au catalogue).
    media_id: int | None = None


class TrendingResponse(BaseModel):
    source: str = "MyAnimeList"
    # Date du relevé quotidien servi (AAAA-MM-JJ).
    fetched_at: str
    # Vrai si ce relevé a plus de `trending_max_age_days` jours (job d'ingestion en panne).
    stale: bool = False
    items: list[TrendingItem]
