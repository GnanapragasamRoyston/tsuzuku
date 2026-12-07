"""« Dans la même saga » (fiche œuvre, chantier sagas lot 2, ADR 019).

catalog.media_saga est calculée par le pipeline (jobs.sagas_build) ; l'API la lit seulement.
Saga de test : Anime 1 → 2 → 3 (une série de 3 saisons), plus Anime 4 (film de la franchise) et
Manga 1 (le manga source), nommée d'après Anime 1.
"""

import psycopg
import pytest

pytestmark = pytest.mark.db


@pytest.fixture
def saga(pg_url, catalog):
    a = catalog["anime"]
    rows = [
        (a[1], a[1], a[1], 1),
        (a[2], a[1], a[1], 2),
        (a[3], a[1], a[1], 3),
        (a[4], a[1], a[4], 1),
        (catalog["manga"], a[1], catalog["manga"], 1),
    ]
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.cursor().executemany("INSERT INTO catalog.media_saga VALUES (%s, %s, %s, %s)", rows)
    yield a
    with psycopg.connect(pg_url, autocommit=True) as conn:
        conn.execute("DELETE FROM catalog.media_saga")


def _titles(items):
    return [i["title"] for i in items]


def test_a_season_shows_its_series_in_order_and_the_rest_of_the_saga(client, saga):
    body = client.get(f"/media/{saga[2]}/saga").json()
    assert (body["name"], body["total"]) == ("Anime 1", 5)
    assert _titles(body["series"]) == ["Anime 1", "Anime 2", "Anime 3"]
    assert [i["series_order"] for i in body["series"]] == [1, 2, 3]
    # Le reste : du plus ancien au plus récent, année inconnue en dernier.
    assert _titles(body["others"]) == ["Anime 4", "Manga 1"]
    assert body["others_total"] == 2


def test_a_work_alone_in_its_series_lists_no_seasons(client, saga, catalog):
    body = client.get(f"/media/{catalog['manga']}/saga").json()
    assert body["series"] == []
    assert _titles(body["others"]) == ["Anime 1", "Anime 2", "Anime 3", "Anime 4"]


def test_the_rest_of_the_saga_is_capped(make_client, saga):
    body = make_client(saga_max_others=1).get(f"/media/{saga[1]}/saga").json()
    assert _titles(body["others"]) == ["Anime 4"] and body["others_total"] == 2


def test_a_work_without_saga_returns_null(client, saga):
    response = client.get(f"/media/{saga[5]}/saga")
    assert response.status_code == 200 and response.json() is None


def test_unknown_or_invalid_work(client):
    assert client.get("/media/999999/saga").status_code == 404
    assert client.get("/media/0/saga").status_code == 422


# --- Recos : remplacement d'une suite par la 1re saison manquante (lot 4), en base ------------
def test_a_recommended_sequel_is_replaced_by_the_first_missing_season(pg_url, saga):
    """Revue : les tests par l'API dépendent du classement ALS ; ici le chemin en base est vérifié
    sans condition (chaînes lues en base, œuvre de remplacement chargée, series_next)."""
    from sqlalchemy.orm import Session

    from app.db.models import Media
    from app.db.session import make_engine
    from app.services.saga_service import regroup_recos

    engine = make_engine(pg_url)
    try:
        with Session(engine) as session:
            three, four, eight = (session.get(Media, saga[n]) for n in (3, 4, 8))
            items = [
                {"media": three, "score": 0.9, "because": "Anime 5"},
                {"media": four, "score": 0.8, "because": None},  # même saga : écarté
                {"media": eight, "score": 0.7, "because": None},  # sans saga : gardé tel quel
            ]
            out = regroup_recos(session, items, known={saga[1]}, k=10)
    finally:
        engine.dispose()
    # Anime 1 déjà vu : la saison 3 recommandée devient la 2, avec le score et le « parce que »
    # de la 3, et le titre de la suite d'abord proposée.
    assert [(i["media"].title, i["series_next"]) for i in out] == [
        ("Anime 2", "Anime 3"),
        ("Anime 8", None),
    ]
    assert (out[0]["score"], out[0]["because"]) == (0.9, "Anime 5")


def test_a_special_is_never_proposed_instead_of_a_season(pg_url, saga):
    """Vu en prod : le récap « SAO: Extra Edition » (Special) remplaçait SAO II. Seules les vraies
    saisons (TV, film, OAV, ONA, manga) peuvent remplacer une suite."""
    from sqlalchemy.orm import Session

    from app.db.models import Media
    from app.db.session import make_engine
    from app.services.saga_service import regroup_recos

    with psycopg.connect(pg_url, autocommit=True) as conn:
        old = conn.execute("SELECT format FROM catalog.media WHERE id = %s", (saga[2],)).fetchone()[
            0
        ]
        conn.execute("UPDATE catalog.media SET format = 'Special' WHERE id = %s", (saga[2],))
    engine = make_engine(pg_url)
    try:
        with Session(engine) as session:
            three = session.get(Media, saga[3])
            out = regroup_recos(session, [{"media": three, "score": 1.0}], known={saga[1]}, k=5)
    finally:
        engine.dispose()
        with psycopg.connect(pg_url, autocommit=True) as conn:
            conn.execute("UPDATE catalog.media SET format = %s WHERE id = %s", (old, saga[2]))
    # Anime 1 vu, Anime 2 est un spécial : la saison 3 est la bonne reco, sans remplacement.
    assert [(i["media"].title, i["series_next"]) for i in out] == [("Anime 3", None)]
