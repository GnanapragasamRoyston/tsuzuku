"""Tâches d'ingestion appelées par les DAG Airflow (et testables sans Airflow).

Chaque tâche lit et écrit des fichiers bruts datés : data/raw/<source>/<AAAA-MM-JJ>/.
- une tâche peut être relancée seule (Airflow « clear ») sans rappeler les précédentes ;
- relancer la même date réécrit les mêmes fichiers et fait les mêmes upserts : idempotent ;
- la donnée brute reste disponible pour rejouer un chargement ou déboguer.
Le rapport de contrôle de chaque exécution va dans reports/ingestion/.
Exception : mal_synopses n'écrit pas de fichier brut ; chaque anime demandé est noté en base
(catalog.synopsis_fetch), ce qui suffit à reprendre un passage interrompu.
"""

import dataclasses
import datetime as dt
import json
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import yaml
from dotenv import load_dotenv

from tsuzuku_pipeline.config import REPO_ROOT, require_section, resolve_path
from tsuzuku_pipeline.db import loader
from tsuzuku_pipeline.embeddings import queries as embedding_queries
from tsuzuku_pipeline.ingestion import anilist_client, catalog_loader, mal_client, sagas, synopsis
from tsuzuku_pipeline.ingestion.catalog_loader import (
    ANILIST_SOURCE,
    JIKAN_SOURCE,
    upsert_anilist_media,
    upsert_daily_stats,
    upsert_jikan_anime,
)
from tsuzuku_pipeline.ingestion.http import HttpError, PoliteClient
from tsuzuku_pipeline.ingestion.records import StatsRecord

logger = logging.getLogger("tsuzuku_pipeline.ingestion")


class IngestionError(Exception):
    """Exécution invalide : la tâche Airflow doit échouer (et être visible comme telle)."""


# --- Fichiers ----------------------------------------------------------------------------------


def raw_dir(settings: dict[str, Any], source: str, day: dt.date) -> Path:
    path = resolve_path(settings, "raw") / source / day.isoformat()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write(path: Path, doc: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)  # atomique : jamais de fichier à moitié écrit pour la tâche suivante


def _read(path: Path) -> Any:
    if not path.is_file():
        raise IngestionError(f"{path.name} absent : l'étape précédente n'a pas tourné pour ce jour")
    return json.loads(path.read_text(encoding="utf-8"))


def _report(settings: dict[str, Any], name: str, day: dt.date, doc: dict[str, Any]) -> Path:
    sub = require_section(settings, "ingestion")["reports_subdir"]
    path = resolve_path(settings, "reports") / sub / f"{name}_{day.isoformat()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, doc)
    return path


@contextmanager
def _connection(conn=None):
    if conn is not None:
        yield conn
        return
    with loader.connect(loader.database_url()) as c:
        loader.apply_schemas(c)
        yield c


# Public pour la ligne de commande (make covers-report) : même connexion que les tâches.
connection = _connection


def _client(cfg: dict[str, Any], base_url: str, transport: httpx.BaseTransport | None,
            sleep=None) -> PoliteClient:  # fmt: skip
    kwargs = {"sleep": sleep} if sleep else {}
    return PoliteClient(base_url, timeout_s=cfg["timeout_s"], min_interval_s=cfg["min_interval_s"],
                        max_retries=cfg["max_retries"], transport=transport, **kwargs)  # fmt: skip


def watchlist_ids(path: Path | None = None) -> list[int]:
    """Animes suivis en plus de la saison (config/watchlist.yaml), identifiants vérifiés."""
    path = path or REPO_ROOT / "config" / "watchlist.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [int(e["mal_id"]) for e in doc.get("anime") or []]


# --- MyAnimeList : statistiques quotidiennes (ADR 017, remplace Jikan) -------------------------

# Dossier des fichiers bruts. En base, la source garde sa valeur historique JIKAN_SOURCE
# (« données MyAnimeList fraîches ») : la renommer demanderait de migrer des contraintes et des
# lignes existantes pour aucun gain (ADR 017).
MAL_RAW = "mal"


def mal_client_id() -> str:
    """Identifiant d'application MyAnimeList (MAL_CLIENT_ID) : environnement, sinon .env. Jamais
    journalisé ni écrit dans les fichiers bruts."""
    load_dotenv(REPO_ROOT / ".env", override=False)
    client_id = (os.environ.get("MAL_CLIENT_ID") or "").strip()
    if not client_id:
        raise IngestionError(
            "MAL_CLIENT_ID absent : crée un identifiant sur https://myanimelist.net/apiconfig et "
            "mets-le dans .env (en production : secret mal-client-id)"
        )
    return client_id


def _mal(cfg: dict[str, Any], transport: httpx.BaseTransport | None, sleep=None) -> PoliteClient:
    kwargs = {"sleep": sleep} if sleep else {}
    return PoliteClient(cfg["base_url"], timeout_s=cfg["timeout_s"],
                        min_interval_s=cfg["min_interval_s"], max_retries=cfg["max_retries"],
                        transport=transport, headers={"X-MAL-CLIENT-ID": mal_client_id()},
                        follow_redirects=True, **kwargs)  # fmt: skip


def _check_today(day: dt.date, today: dt.date | None, step: str) -> None:
    """L'API ne donne que l'état ACTUEL : collecter « pour hier » rangerait les chiffres
    d'aujourd'hui sous la date d'hier, en écrasant le vrai snapshot. On le refuse. Rejouer
    load ou quality_check pour une date passée reste possible (ils lisent les fichiers bruts)."""
    today = today or dt.datetime.now(dt.UTC).date()
    if day != today:
        raise IngestionError(
            f"{step} pour le {day} refusé (nous sommes le {today}) : MyAnimeList ne fournit que "
            "l'état actuel ; rejoue load/quality_check à la place"
        )


def mal_collect(
    settings: dict[str, Any],
    day: dt.date,
    transport=None,
    sleep=None,
    watchlist: list[int] | None = None,
    today: dt.date | None = None,
) -> int:
    """Saison en cours + watchlist → targets.json (fiches MyAnimeList brutes)."""
    _check_today(day, today, "collect")
    cfg = require_section(settings, "ingestion")["mal"]
    with _mal(cfg, transport, sleep) as client:
        # _in_season : appartenance à la saison, enregistrée avec les stats (filtre de /trending).
        items = [{**i, "_in_season": True} for i in mal_client.season(
            client, day, cfg["season_page_size"], cfg["max_season_pages"])]  # fmt: skip
        seen = {int(i["id"]) for i in items}
        for mal_id in watchlist if watchlist is not None else watchlist_ids():
            if mal_id in seen:
                continue
            try:
                item = mal_client.anime(client, mal_id)
            except HttpError as exc:
                logger.warning("Watchlist : anime %d indisponible (%s)", mal_id, exc)
                continue
            if item and not mal_client.is_adult(item):
                items.append({**item, "_in_season": False})
                seen.add(mal_id)
    if not items:
        raise IngestionError("MyAnimeList : aucune œuvre à suivre (saison vide ?)")
    _write(raw_dir(settings, MAL_RAW, day) / "targets.json", items)
    logger.info("MyAnimeList : %d animes à suivre", len(items))
    return len(items)


def mal_fetch_stats(settings: dict[str, Any], day: dt.date, transport=None, sleep=None,
                    today: dt.date | None = None) -> dict[str, int]:  # fmt: skip
    """Statistiques de chaque anime → stats.json.

    Un échec isolé est noté ; l'anime garde une ligne avec score et membres (lus dans la liste de
    la saison) sans le détail par statut, pour rester dans le snapshot du jour. Dès que les échecs
    dépassent `max_failure_share`, on s'arrête : inutile d'enchaîner des retries si l'API tombe.
    """
    _check_today(day, today, "fetch_stats")
    cfg = require_section(settings, "ingestion")["mal"]
    folder = raw_dir(settings, MAL_RAW, day)
    targets = _read(folder / "targets.json")
    max_failures = cfg["max_failure_share"] * len(targets)
    stats, failures = [], []
    with _mal(cfg, transport, sleep) as client:
        for item in targets:
            try:
                stats.append(dataclasses.asdict(mal_client.statistics(client, item)))
            except (HttpError, KeyError, TypeError, ValueError) as exc:
                failures.append({"mal_id": item.get("id"), "error": str(exc)})
                stats.append(dataclasses.asdict(mal_client.summary_stats(item)))
                if len(failures) > max_failures:
                    break
    _write(folder / "stats.json", {"stats": stats, "failures": failures})
    logger.info("MyAnimeList : %d lignes, %d échecs sur %d animes", len(stats), len(failures),
                len(targets))  # fmt: skip
    if len(failures) > max_failures:
        # Au-delà du seuil, ce n'est plus « un échec isolé » : l'API ou notre code a un problème.
        raise IngestionError(
            f"MyAnimeList : {len(failures)} échecs sur {len(targets)} animes, au-delà du seuil "
            f"de {cfg['max_failure_share']:.0%}"
        )
    return {"stats": len(stats), "failures": len(failures)}


def mal_load(settings: dict[str, Any], day: dt.date, conn=None) -> dict[str, int]:
    folder = raw_dir(settings, MAL_RAW, day)
    targets = _read(folder / "targets.json")
    stats = [StatsRecord(**s) for s in _read(folder / "stats.json")["stats"]]
    with _connection(conn) as c:
        ids = upsert_jikan_anime(c, [mal_client.media_record(i) for i in targets])
        n = upsert_daily_stats(c, day, stats, ids)
    return {"media": len(ids), "stats_rows": n}


def mal_quality(settings: dict[str, Any], day: dt.date, conn=None) -> dict[str, Any]:
    folder = raw_dir(settings, MAL_RAW, day)
    fetched = _read(folder / "stats.json")
    targets = _read(folder / "targets.json")
    with _connection(conn) as c:
        rows, negatives = c.execute(
            "SELECT count(*), count(*) FILTER (WHERE least(watching, completed, on_hold, dropped,"
            " plan_to_watch) < 0) FROM catalog.media_daily_stats"
            " WHERE snapshot_date = %s AND source = %s",
            (day, JIKAN_SOURCE),
        ).fetchone()
    checks = {
        "rows_for_day": rows > 0,
        "all_fetched_stats_loaded": rows >= len(fetched["stats"]),
        "no_negative_counts": negatives == 0,
        # Défense en profondeur : aucune fiche adulte dans ce qui a été chargé.
        "no_adult_content": not any(mal_client.is_adult(i) for i in targets),
    }
    report = {
        "dag": "mal_daily_ingest", "snapshot_date": day.isoformat(),
        "targets": len(targets), "stats_fetched": len(fetched["stats"]),
        "failures": fetched["failures"], "rows_for_day": rows, "checks": checks,
        "ok": all(checks.values()),
    }  # fmt: skip
    _report(settings, "mal", day, report)
    if not report["ok"]:
        raise IngestionError(f"Contrôle qualité MyAnimeList en échec : {checks}")
    return report


# --- AniList : catalogue manga / manhwa / manhua -----------------------------------------------


def anilist_fetch(settings: dict[str, Any], day: dt.date, transport=None,
                  sleep=None) -> dict[str, int]:  # fmt: skip
    """Pages AniList par popularité décroissante → pages.json (titres bruts + rang)."""
    cfg = require_section(settings, "ingestion")["anilist"]
    items, last_page = [], 0
    with _client(cfg, cfg["url"], transport, sleep) as client:
        for page in range(1, cfg["max_pages"] + 1):
            data = anilist_client.fetch_page(client, page, cfg["per_page"])
            for i, item in enumerate(data.get("media") or []):
                items.append({"rank": (page - 1) * cfg["per_page"] + i + 1, "item": item})
            last_page = page
            if not (data.get("pageInfo") or {}).get("hasNextPage"):
                break
    _write(raw_dir(settings, ANILIST_SOURCE, day) / "pages.json",
           {"pages": last_page, "items": items})  # fmt: skip
    logger.info("AniList : %d titres sur %d pages", len(items), last_page)
    return {"pages": last_page, "items": len(items)}


def anilist_load(settings: dict[str, Any], day: dt.date, conn=None) -> dict[str, int]:
    cfg = require_section(settings, "ingestion")["anilist"]
    raw = _read(raw_dir(settings, ANILIST_SOURCE, day) / "pages.json")
    records = [anilist_client.media_record(e["item"], e["rank"], cfg["tag_min_rank"])
               for e in raw["items"]]  # fmt: skip
    kept = [r for r in records if r is not None]
    with _connection(conn) as c:
        counts = upsert_anilist_media(c, kept)
    counts["skipped"] = len(records) - len(kept)  # adultes, romans ou pays non couverts
    _write(raw_dir(settings, ANILIST_SOURCE, day) / "load.json", counts)
    return counts


def anilist_quality(settings: dict[str, Any], day: dt.date, conn=None) -> dict[str, Any]:
    cfg = require_section(settings, "ingestion")["anilist"]
    folder = raw_dir(settings, ANILIST_SOURCE, day)
    raw, load = _read(folder / "pages.json"), _read(folder / "load.json")
    # Attendu : toutes les pages demandées, sauf si AniList a annoncé la fin plus tôt.
    expected = cfg["per_page"] * raw["pages"]
    # Titres gardés (ni adultes, ni romans, ni pays non couverts) : ils doivent TOUS être en base.
    kept_ids = sorted({
        int(e["item"]["id"]) for e in raw["items"]
        if anilist_client.media_record(e["item"], e["rank"], cfg["tag_min_rank"]) is not None
    })  # fmt: skip
    with _connection(conn) as c:
        in_db = c.execute(
            "SELECT count(*) FROM catalog.media WHERE data_source = %s AND anilist_id = ANY(%s)",
            (ANILIST_SOURCE, kept_ids),
        ).fetchone()[0]
        by_kind = dict(c.execute(
            "SELECT kind, count(*) FROM catalog.media WHERE data_source = %s GROUP BY kind",
            (ANILIST_SOURCE,),
        ).fetchall())  # fmt: skip
        adult = c.execute(
            "SELECT count(*) FROM catalog.media m JOIN catalog.media_genre mg ON mg.media_id = m.id"
            " JOIN catalog.genre g ON g.id = mg.genre_id"
            " WHERE m.data_source = %s AND g.name = 'Hentai'", (ANILIST_SOURCE,),
        ).fetchone()[0]  # fmt: skip
        # Informatif (ne fait pas échouer le DAG) : les embeddings se calculent hors Airflow,
        # par `make embeddings` (ADR 013) ; ce compteur rappelle de le lancer.
        without_embedding = embedding_queries.missing_count(c)
    checks = {
        "enough_titles": len(raw["items"]) >= cfg["min_share_of_expected"] * expected,
        "all_kept_titles_in_db": in_db == len(kept_ids) == load["loaded"],
        "no_adult_content": adult == 0,
    }
    report = {
        "dag": "anilist_catalog_sync", "run_date": day.isoformat(), "pages": raw["pages"],
        "fetched": len(raw["items"]), "expected": expected, **{f"load_{k}": v for k, v in
        load.items()}, "catalog_by_kind": by_kind, "without_embedding": without_embedding,
        "checks": checks, "ok": all(checks.values()),
    }  # fmt: skip
    _report(settings, "anilist", day, report)
    if not report["ok"]:
        raise IngestionError(f"Contrôle qualité AniList en échec : {checks}")
    return report


# --- AniList : couvertures des animes (phase 8) ------------------------------------------------


def anilist_covers(settings: dict[str, Any], day: dt.date, transport=None, sleep=None,
                   conn=None, include_small: bool = False) -> dict[str, Any]:  # fmt: skip
    """Jaquettes des animes, par lots d'idMal → catalog.media (cover_url, cover_color).

    Les animes du dataset 2020 n'ont pas d'image, et Jikan (qui en fournit) est en panne depuis
    la phase 6. AniList les connaît par leur idMal. Sont demandées les jaquettes absentes, et avec
    `include_small` les petites images AniList (230 px → 460 px quand elle existe). Relancer ne
    refait rien (idempotent). Les URL reçues sont gardées dans
    covers.json pour rejouer ou auditer.
    """
    cfg = require_section(settings, "ingestion")["anilist"]
    size = int(cfg["covers_batch_size"])
    with _connection(conn) as c:
        targets = catalog_loader.anime_cover_targets(c, include_small)
        found: dict[int, dict[str, str | None]] = {}
        with _client(cfg, cfg["url"], transport, sleep) as client:
            for start in range(0, len(targets), size):
                found.update(anilist_client.fetch_covers(client, targets[start : start + size]))
        _write(raw_dir(settings, ANILIST_SOURCE, day) / "covers.json",
               {str(k): v for k, v in found.items()})  # fmt: skip
        updated = catalog_loader.apply_anime_covers(c, found)
        remaining = catalog_loader.missing_anime_count(c)
    report = {"dag": "anilist_catalog_sync", "task": "covers", "run_date": day.isoformat(),
              "requested": len(targets), "found": len(found), "updated": updated,
              "still_missing": remaining}  # fmt: skip
    _report(settings, "covers", day, report)
    logger.info("Couvertures AniList : %s", report)
    return report


# --- AniList : tags des animes (phase 13) -------------------------------------------------------


def anilist_anime_tags(settings: dict[str, Any], day: dt.date, transport=None, sleep=None,
                       conn=None) -> dict[str, Any]:  # fmt: skip
    """Tags AniList des animes qui ont des données de drop, par lots d'idMal → catalog.media_tag.

    Le dataset MAL 2020 ne connaît pas « Isekai » : sans les tags AniList, la rétention des
    isekai (page 3 de Power BI, SPEC § 11) est impossible à mesurer. Mêmes requêtes polies que les
    jaquettes ; les réponses sont gardées dans anime_tags.json pour rejouer ou auditer. Relancer
    ne redemande rien (un anime rattaché à AniList n'est plus une cible).
    Les tags entrent dans le texte des embeddings (ADR 013) : `make embeddings` ensuite.
    """
    cfg = require_section(settings, "ingestion")["anilist"]
    size, min_rank = int(cfg["covers_batch_size"]), int(cfg["tag_min_rank"])
    raw_path = raw_dir(settings, ANILIST_SOURCE, day) / "anime_tags.json"
    with _connection(conn) as c:
        targets = catalog_loader.anime_tag_targets(c)
        # Lecture terminée : la transaction implicite est fermée AVANT les requêtes AniList
        # (plusieurs minutes), sinon elle garderait un verrou sur le mart et bloquerait son
        # rechargement (revue de la phase 13).
        c.commit()
        found: dict[int, dict[str, Any]] = {}
        tagged = 0
        with _client(cfg, cfg["url"], transport, sleep) as client:
            for start in range(0, len(targets), size):
                batch = anilist_client.fetch_anime_tags(
                    client, targets[start : start + size], min_rank)  # fmt: skip
                # Chaque lot est enregistré dès réception : un échec plus loin ne perd rien, et
                # relancer ne redemande que les animes restants.
                tagged += catalog_loader.apply_anime_tags(c, batch)
                found.update(batch)
                _write(raw_path, {str(k): v for k, v in found.items()})
    # Tâche lancée à la main (make anime-tags), pas par un DAG.
    report = {"dag": None, "task": "anime_tags", "source": "cli", "run_date": day.isoformat(),
              "requested": len(targets), "found": len(found), "tagged": tagged}  # fmt: skip
    _report(settings, "anime_tags", day, report)
    logger.info("Tags AniList des animes : %s", report)
    return report


# --- AniList : relations et sagas (chantier sagas, ADR 019) --------------------------------------

# Tranches de taille du rapport de contrôle : une saga géante (crossover mal filtré) saute aux yeux.
SAGA_SIZE_BUCKETS = ((2, 2, "2"), (3, 5, "3-5"), (6, 10, "6-10"), (11, 25, "11-25"),
                     (26, 50, "26-50"), (51, None, "51+"))  # fmt: skip


def anilist_relations(settings: dict[str, Any], day: dt.date, transport=None, sleep=None,
                      conn=None) -> dict[str, Any]:  # fmt: skip
    """Relations AniList des œuvres du catalogue, par lots → catalog.media_relation.

    Animes par idMal, puis mangas / manhwas / manhuas par id AniList, en série (limite de 30
    requêtes par minute). Seules les œuvres jamais demandées ou demandées il y a plus de
    relations_refresh_days jours le sont. Au plus relations_max_batches requêtes par passage : le
    job Cloud Run a 30 min par tentative, et le calcul des sagas doit tourner après, sur ce qui
    est déjà en base ; le reste (`deferred`) attend le lundi suivant. Chaque lot est enregistré
    dès réception (un échec plus loin ne perd rien) ; les réponses sont gardées dans
    relations.json.
    """
    cfg = require_section(settings, "ingestion")["anilist"]
    size, refresh = int(cfg["relations_batch_size"]), int(cfg["relations_refresh_days"])
    budget = int(cfg["relations_max_batches"])
    raw_path = raw_dir(settings, ANILIST_SOURCE, day) / "relations.json"
    requested: dict[str, int] = {}
    found = written = deferred = 0
    raw: dict[str, dict[str, Any]] = {}
    with _connection(conn) as c:
        targets = {t: catalog_loader.relation_targets(c, t, refresh) for t in ("ANIME", "MANGA")}
        # Lecture terminée : transaction fermée AVANT les minutes d'appels réseau (pas de verrou
        # gardé, même règle que les tags des animes).
        c.commit()
        # La base est à jour lot par lot ; le fichier brut (audit) est écrit à la fin, ou à
        # l'échec : le réécrire après chacun des ~430 lots coûterait des Go d'écriture.
        try:
            with _client(cfg, cfg["url"], transport, sleep) as client:
                for media_type, keys in targets.items():
                    # Lots dans la limite du budget restant ; le reste attend le passage suivant.
                    lots = [keys[i : i + size] for i in range(0, len(keys), size)][: max(budget, 0)]
                    budget -= len(lots)
                    requested[media_type.lower()] = sum(len(lot) for lot in lots)
                    deferred += len(keys) - requested[media_type.lower()]
                    for lot in lots:
                        batch = anilist_client.fetch_relations(client, media_type, lot)
                        written += catalog_loader.apply_relations(c, media_type, lot, batch)
                        found += len(batch)
                        raw.update({f"{media_type}:{k}": v for k, v in batch.items()})
        finally:
            _write(raw_path, raw)
    report = {"dag": "anilist_catalog_sync", "task": "relations", "run_date": day.isoformat(),
              "requested": requested, "deferred": deferred, "found": found,
              "relations": written}  # fmt: skip
    _report(settings, "relations", day, report)
    logger.info("Relations AniList : %s", report)
    return report


def _size_distribution(sizes: list[int]) -> dict[str, int]:
    return {label: sum(1 for s in sizes if s >= low and (high is None or s <= high))
            for low, high, label in SAGA_SIZE_BUCKETS}  # fmt: skip


def sagas_build(settings: dict[str, Any], day: dt.date, conn=None) -> dict[str, Any]:
    """Séries et sagas (ingestion/sagas.py) → catalog.media_saga, et rapport de contrôle.

    Le rapport sert à vérifier le découpage à l'œil : répartition des tailles, plus grandes
    sagas, et sagas des franchises à surveiller (sagas.inspect dans settings.yaml : Fate,
    Gundam, Monogatari…), où un lien trop large fusionnerait des franchises différentes.
    """
    cfg = settings.get("sagas") or {}
    relations = cfg.get("relations") or sagas.SAGA_RELATIONS
    # Une faute de frappe (« SIDE STORY ») réduirait toutes les sagas sans rien dire.
    unknown = sorted(set(relations) - sagas.ANILIST_RELATIONS)
    if unknown:
        raise ValueError(f"sagas.relations : types de relation AniList inconnus {unknown}")
    with _connection(conn) as c:
        work_rows, edges = catalog_loader.saga_inputs(c)
        c.commit()  # lecture terminée : le remplacement ci-dessous est sa propre transaction
        works = {r[0]: sagas.Work(id=r[0], kind=r[1], start_year=r[2], rank=r[3], format=r[4])
                 for r in work_rows}  # fmt: skip
        titles = dict(c.execute("SELECT id, title FROM catalog.media").fetchall())
        # Couverture relue en base : le rapport `relations` d'une relance du même jour (0 œuvre à
        # rafraîchir) écrase celui du vrai passage ; ces chiffres-là restent justes.
        queried, found = c.execute(
            "SELECT count(*), count(*) FILTER (WHERE found) FROM catalog.relation_fetch"
        ).fetchone()
        stored = c.execute("SELECT count(*) FROM catalog.media_relation").fetchone()[0]
        c.commit()
        groups = sagas.build_groups(works, edges, relations)
        catalog_loader.replace_sagas(c, ((m, g.saga_id, g.series_id, g.series_order)
                                         for m, g in groups.items()))  # fmt: skip

    members: dict[int, list[int]] = {}
    for m, g in groups.items():
        members.setdefault(g.saga_id, []).append(m)
    series = {g.series_id for g in groups.values() if g.series_order == 2}

    def describe(saga_id: int) -> dict[str, Any]:
        by_kind: dict[str, int] = {}
        for m in members[saga_id]:
            by_kind[works[m].kind] = by_kind.get(works[m].kind, 0) + 1
        return {"name": titles[saga_id], "size": len(members[saga_id]),
                "by_kind": dict(sorted(by_kind.items()))}  # fmt: skip

    ranked = sorted(members, key=lambda s: (-len(members[s]), s))
    inspect = {}
    for pattern in cfg.get("inspect") or []:
        hits = [s for s in ranked
                if any(pattern.lower() in titles[m].lower() for m in members[s])]  # fmt: skip
        # 10 au plus : « Monogatari » attrape aussi des titres sans rapport (Genji Monogatari…).
        inspect[pattern] = [{"name": titles[s], "size": len(members[s])} for s in hits[:10]]
    report = {
        "dag": "anilist_catalog_sync", "task": "sagas", "run_date": day.isoformat(),
        "coverage": {"works_queried": queried, "works_found": found, "relations_stored": stored},
        "relations_used": sorted(relations), "links": len(edges),
        "sagas": len(members), "works_in_sagas": len(groups), "series": len(series),
        "size_distribution": _size_distribution([len(v) for v in members.values()]),
        "largest": [describe(s) for s in ranked[: int(cfg.get("largest", 10))]],
        "inspect": inspect,
    }  # fmt: skip
    _report(settings, "sagas", day, report)
    logger.info("Sagas : %d sagas, %d œuvres", report["sagas"], report["works_in_sagas"])
    return report


SYNOPSIS_BATCH = 50  # animes enregistrés ensemble : un job interrompu garde ce qui est fait
# Plancher du seuil d'échecs : en fin de file (quelques animes), un seul échec passager ne doit
# pas suffire à arrêter la tâche.
SYNOPSIS_MIN_FAILURES = 3


def _is_permanent(exc: HttpError) -> bool:
    """Erreur client définitive (403, 404…) : la fiche n'est pas lisible, inutile de la
    redemander chaque jour. 429 (quota) et les autres erreurs restent passagères."""
    return exc.status is not None and 400 <= exc.status < 500 and exc.status != 429


def mal_synopses(settings: dict[str, Any], day: dt.date, transport=None, sleep=None,
                 conn=None, clock=time.monotonic) -> dict[str, Any]:  # fmt: skip
    """Synopsis tronqués du dataset 2020 → fiche actuelle MyAnimeList (ADR 020, règles dans
    ingestion.synopsis.repair).

    Un appel par anime (1 par seconde), les plus populaires d'abord, dans deux budgets : au plus
    synopsis_max_per_run animes et synopsis_max_minutes minutes par passage (le job Cloud Run est
    tué à 30 min). Le reste (`deferred`) attend le lendemain. Chaque anime demandé est noté
    (catalog.synopsis_fetch) et n'est plus redemandé, sauf après un échec passager (réseau, 5xx,
    quota), retenté au passage suivant. Trop d'échecs arrêtent la tâche sans la faire échouer :
    c'est un rattrapage, et les statistiques du jour, déjà chargées, ne doivent pas être
    recalculées par une relance du job. Le rapport le signale (`stopped`, `failures`).
    """
    cfg = require_section(settings, "ingestion")["mal"]
    budget = int(cfg["synopsis_max_per_run"])
    deadline = clock() + float(cfg["synopsis_max_minutes"]) * 60
    counts = dict.fromkeys(
        (synopsis.RESTORED, synopsis.REPLACED, synopsis.UNUSABLE, synopsis.MISSING), 0
    )
    failures, requested, stopped = 0, 0, None
    with _connection(conn) as c:
        targets = catalog_loader.synopsis_targets(c)
        c.commit()  # lecture terminée avant les appels réseau (aucun verrou gardé)
        todo = targets[:budget]
        max_failures = max(cfg["max_failure_share"] * len(todo), SYNOPSIS_MIN_FAILURES)
        results: list[tuple[int, str | None, str]] = []
        with _mal(cfg, transport, sleep) as client:
            for media_id, mal_id, old in todo:
                if clock() >= deadline:
                    stopped = "time"
                    break
                requested += 1
                try:
                    full, outcome = synopsis.repair(old, mal_client.synopsis(client, mal_id))
                except HttpError as exc:
                    if not _is_permanent(exc):
                        failures += 1
                        logger.warning("Synopsis : anime %d indisponible (%s)", mal_id, exc)
                        if failures > max_failures:
                            stopped = "failures"
                            break
                        continue
                    full, outcome = None, synopsis.MISSING
                counts[outcome] += 1
                results.append((media_id, full, outcome))
                if len(results) == SYNOPSIS_BATCH:
                    catalog_loader.record_synopses(c, results)
                    results = []
        catalog_loader.record_synopses(c, results)
    recorded = sum(counts.values())
    report = {"dag": "mal_daily_ingest", "task": "synopses", "run_date": day.isoformat(),
              "requested": requested, **counts, "deferred": len(targets) - recorded}  # fmt: skip
    if failures:
        report["failures"] = failures
    if stopped:
        report["stopped"] = stopped
        logger.warning("Synopsis : passage arrêté (%s), reprise au suivant", stopped)
    _report(settings, "synopses", day, report)
    logger.info("Synopsis : %s", report)
    return report
