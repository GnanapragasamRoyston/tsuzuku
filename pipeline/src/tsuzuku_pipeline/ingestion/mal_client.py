"""API officielle MyAnimeList v2 : saison en cours, fiche d'un anime, statistiques (ADR 017).

Remplace Jikan, injoignable depuis la phase 6. Même source que le dataset d'entraînement
(MyAnimeList) : mêmes identifiants, même rang de popularité, mêmes comptes par statut.

- Authentification : en-tête X-MAL-CLIENT-ID (identifiant d'application, MAL_CLIENT_ID dans
  .env) ; aucun compte MyAnimeList n'est connecté, on ne lit que des données publiques.
- Endpoints : GET /anime/season/{année}/{saison} (liste, sans les statistiques) et
  GET /anime/{id}?fields=... (fiche, AVEC les statistiques) : un appel par anime, comme Jikan.
- Formats observés le 2026-12-04 : comptes par statut en TEXTE, durée en secondes, codes en
  minuscules (« tv », « pg_13 »). Ils sont convertis vers les libellés du dataset 2020, pour que le
  catalogue garde un seul vocabulaire.
- Contenus adultes écartés : paramètre nsfw=false, puis la même règle que le pipeline (ADR 002 :
  classification « Rx » ou genre Hentai).
"""

import datetime as dt
from typing import Any

from tsuzuku_pipeline.ingestion.http import PoliteClient
from tsuzuku_pipeline.ingestion.records import (
    MediaRecord,
    StatsRecord,
    as_float,
    as_int,
    clean_text,
    display_titles,
)

# Champs demandés pour une fiche (liste de la saison et watchlist).
FIELDS = (
    "id,title,main_picture,alternative_titles,start_date,synopsis,mean,popularity,"
    "num_list_users,media_type,status,num_episodes,start_season,source,"
    "average_episode_duration,rating,studios,genres"
)
STATS_FIELDS = "mean,num_list_users,statistics"

# Libellés du dataset 2020 (et de l'ancien client Jikan) pour les codes de l'API.
FORMATS = {"tv": "TV", "movie": "Movie", "ova": "OVA", "ona": "ONA", "special": "Special",
           "tv_special": "TV Special", "music": "Music", "cm": "CM", "pv": "PV"}  # fmt: skip
STATUSES = {"finished_airing": "Finished Airing", "currently_airing": "Currently Airing",
            "not_yet_aired": "Not yet aired"}  # fmt: skip
RATINGS = {"g": "G - All Ages", "pg": "PG - Children", "pg_13": "PG-13 - Teens 13 or older",
           "r": "R - 17+ (violence & profanity)", "r+": "R+ - Mild Nudity",
           "rx": "Rx - Hentai"}  # fmt: skip
SEASONS = ("winter", "winter", "winter", "spring", "spring", "spring",
           "summer", "summer", "summer", "fall", "fall", "fall")  # fmt: skip


def _names(item: dict[str, Any], key: str) -> list[str]:
    return [e["name"] for e in item.get(key) or [] if isinstance(e, dict) and e.get("name")]


def _count(value: object) -> int | None:
    """Les comptes par statut arrivent en texte (« "50803" »)."""
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return as_int(value)


def _positive(value: object) -> int | None:
    """MyAnimeList met 0 quand il ne sait pas (épisodes d'une série en cours, durée)."""
    n = as_int(value)
    return n if n else None


def is_adult(item: dict[str, Any]) -> bool:
    return item.get("rating") == "rx" or "Hentai" in _names(item, "genres")


def source_label(code: str | None) -> str | None:
    """« light_novel » → « Light novel », « 4_koma_manga » → « 4-koma manga » (libellés MAL)."""
    if not code:
        return None
    text = code.replace("4_koma", "4-koma").replace("_", " ")
    return text[:1].upper() + text[1:]


def media_record(item: dict[str, Any]) -> MediaRecord:
    """Fiche MyAnimeList (élément de la saison ou fiche par identifiant) → MediaRecord."""
    picture = item.get("main_picture") or {}
    alt = item.get("alternative_titles") or {}
    year = (item.get("start_season") or {}).get("year")
    if year is None and (item.get("start_date") or "")[:4].isdigit():
        year = int(item["start_date"][:4])
    seconds = _positive(item.get("average_episode_duration"))
    title, title_alt = display_titles(item.get("title"), alt.get("en"))
    cover_url = picture.get("large") or picture.get("medium")
    return MediaRecord(
        kind="anime",
        mal_id=int(item["id"]),
        title=title,
        title_alt=title_alt,
        synopsis=clean_text(item.get("synopsis")),
        episodes=_positive(item.get("num_episodes")),
        airing_status=STATUSES.get(item.get("status") or ""),
        format=FORMATS.get(item.get("media_type") or ""),
        duration_min=round(seconds / 60, 2) if seconds else None,
        start_year=as_int(year),
        creators=tuple(_names(item, "studios")),
        source=source_label(item.get("source")),
        age_rating=RATINGS.get(item.get("rating") or ""),
        cover_url=cover_url,
        # Valeur historique « jikan » = image du CDN MyAnimeList (contrainte du schéma catalog,
        # inchangée pour ne pas migrer les lignes existantes ; ADR 017).
        cover_source="jikan" if cover_url else None,
        # Rang de popularité MAL (1 = le plus populaire) : même sémantique que le dataset 2020.
        popularity=as_int(item.get("popularity")),
        # MAL renvoie genres, thèmes et démographie dans une seule liste, comme la colonne
        # Genres du dataset.
        genres=tuple(_names(item, "genres")),
    )


def season_of(day: dt.date) -> tuple[int, str]:
    return day.year, SEASONS[day.month - 1]


def season(client: PoliteClient, day: dt.date, page_size: int, max_pages: int
           ) -> list[dict[str, Any]]:  # fmt: skip
    """Animes de la saison de `day` (séries en cours incluses), hors adultes, dédoublonnés."""
    year, name = season_of(day)
    items: list[dict[str, Any]] = []
    for page in range(max_pages):
        params = {"limit": page_size, "fields": FIELDS, "nsfw": "false"}
        if page:
            params["offset"] = page * page_size
        body = client.get_json(f"/anime/season/{year}/{name}", params=params)
        items.extend(
            e["node"] for e in body.get("data") or []
            if isinstance(e, dict) and isinstance(e.get("node"), dict) and "id" in e["node"]
        )  # fmt: skip
        if not (body.get("paging") or {}).get("next"):
            break
    unique = {int(i["id"]): i for i in items}
    return [i for i in unique.values() if not is_adult(i)]


def anime(client: PoliteClient, mal_id: int) -> dict[str, Any]:
    return client.get_json(f"/anime/{int(mal_id)}", params={"fields": FIELDS})


def statistics(client: PoliteClient, item: dict[str, Any]) -> StatsRecord:
    """Statistiques MAL du jour (fiche par identifiant : la liste de la saison ne les a pas)."""
    data = client.get_json(f"/anime/{int(item['id'])}", params={"fields": STATS_FIELDS})
    status = (data.get("statistics") or {}).get("status") or {}
    return StatsRecord(
        mal_id=int(item["id"]),
        score=as_float(data.get("mean")),
        members=as_int(data.get("num_list_users")),
        watching=_count(status.get("watching")),
        completed=_count(status.get("completed")),
        on_hold=_count(status.get("on_hold")),
        dropped=_count(status.get("dropped")),
        plan_to_watch=_count(status.get("plan_to_watch")),
        in_season=bool(item.get("_in_season", True)),
    )


def summary_stats(item: dict[str, Any]) -> StatsRecord:
    """Repli quand la fiche du jour échoue : score et membres lus dans la liste de la saison,
    sans le détail par statut. L'anime reste ainsi dans le snapshot du jour (et dans /trending)."""
    return StatsRecord(
        mal_id=int(item["id"]), score=as_float(item.get("mean")),
        members=as_int(item.get("num_list_users")), watching=None, completed=None, on_hold=None,
        dropped=None, plan_to_watch=None, in_season=bool(item.get("_in_season", True)),
    )  # fmt: skip


def synopsis(client: PoliteClient, mal_id: int) -> str | None:
    """Synopsis complet d'un anime (réparation des synopsis tronqués du dataset, ADR 020)."""
    return client.get_json(f"/anime/{int(mal_id)}", params={"fields": "synopsis"}).get("synopsis")
