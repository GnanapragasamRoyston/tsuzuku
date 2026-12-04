"""/trending : saison en cours, servie UNIQUEMENT depuis la base (ADR 017).

Le DAG mal_daily_ingest écrit chaque jour les animes de la saison dans catalog.media_daily_stats.
L'ancien repli en direct sur Jikan est supprimé : l'API n'appelle plus aucun service externe
pendant une requête, et n'a pas besoin de l'identifiant MyAnimeList.
"""

import datetime as dt

import psycopg
import pytest

pytestmark = pytest.mark.db


@pytest.fixture
def snapshot(pg_url, catalog):
    """Snapshot quotidien en base (comme l'écrit le DAG mal_daily_ingest)."""

    def write(day):
        with psycopg.connect(pg_url, autocommit=True) as conn:
            conn.execute("DELETE FROM catalog.media_daily_stats")
            # Anime 4 : dans le snapshot mais via la watchlist (hors saison) → pas dans /trending.
            for mal, members, in_season in ((2, 500, True), (3, 900, True), (4, 9999, False)):
                conn.execute(
                    "INSERT INTO catalog.media_daily_stats (snapshot_date, media_id, score,"
                    " members, source, in_season) VALUES (%s, %s, 8.0, %s, 'jikan', %s)",
                    (day, catalog["anime"][mal], members, in_season),
                )

    yield write
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute("DELETE FROM catalog.media_daily_stats")


def test_recent_snapshot_is_served_sorted_by_members(client, snapshot):
    today = dt.datetime.now(dt.UTC).date()
    snapshot(today)
    body = client.get("/trending").json()
    assert body["source"] == "MyAnimeList"
    assert body["fetched_at"] == today.isoformat() and body["stale"] is False
    assert [i["title"] for i in body["items"]] == ["Anime 3", "Anime 2"]  # membres décroissants
    assert all(i["media_id"] is not None for i in body["items"])


def test_old_snapshot_is_still_served_and_marked_stale(client, snapshot):
    """Mieux vaut le dernier relevé connu, daté, qu'une section vide : le front affiche sa date."""
    old = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=10)
    snapshot(old)
    body = client.get("/trending").json()
    assert body["fetched_at"] == old.isoformat() and body["stale"] is True
    assert len(body["items"]) == 2


def test_a_day_with_only_watchlist_rows_does_not_hide_the_last_season(client, snapshot, catalog,
                                                                      pg_url):  # fmt: skip
    """Revue : si un jour ne contient que des animes de la watchlist (liste de saison vide au
    changement de saison), le dernier relevé DE LA SAISON reste servi, pas une 503."""
    yesterday = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=1)
    snapshot(yesterday)
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO catalog.media_daily_stats (snapshot_date, media_id, members, source,"
            " in_season) VALUES (%s, %s, 1, 'jikan', false)",
            (yesterday + dt.timedelta(days=1), catalog["anime"][4]),
        )
    body = client.get("/trending").json()
    assert body["fetched_at"] == yesterday.isoformat() and len(body["items"]) == 2


def test_no_snapshot_is_a_clear_503(client):
    resp = client.get("/trending")
    assert resp.status_code == 503
    assert "aucun relevé" in resp.json()["detail"]


def test_missing_table_is_a_clear_503_not_a_500(make_client, pg_url):
    # Base où ni make spark ni le DAG n'ont tourné : la table n'existe pas (ProgrammingError).
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute("ALTER TABLE catalog.media_daily_stats RENAME TO media_daily_stats_off")
    try:
        assert make_client().get("/trending").status_code == 503
    finally:
        with psycopg.connect(pg_url, autocommit=True) as conn:
            conn.execute("ALTER TABLE catalog.media_daily_stats_off RENAME TO media_daily_stats")
