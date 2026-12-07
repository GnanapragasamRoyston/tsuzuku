"""Relations AniList et sagas en base (chantier sagas, lot 1, ADR 019).

Animes demandés par leur idMal (ce que le catalogue connaît), mangas / manhwas / manhuas par leur
identifiant AniList. Les relations brutes vont dans catalog.media_relation, le calcul des séries
et des sagas dans catalog.media_saga, avec un rapport de contrôle.
"""

import datetime as dt
import json

import httpx
import pytest

from tsuzuku_pipeline.ingestion import jobs
from tsuzuku_pipeline.ingestion.http import HttpError

pytestmark = pytest.mark.db

DAY = dt.date(2026, 12, 7)


@pytest.fixture
def rel_settings(settings, tmp_path):
    settings["paths"] = {"raw": str(tmp_path / "raw"), "reports": str(tmp_path / "reports")}
    settings["ingestion"] = {
        "reports_subdir": "ingestion",
        "anilist": {"url": "https://anilist.test", "min_interval_s": 0, "timeout_s": 1,
                    "max_retries": 0, "relations_batch_size": 2, "relations_refresh_days": 28,
                    "relations_max_batches": 100},
    }  # fmt: skip
    settings["sagas"] = {"inspect": ["Monogatari"], "largest": 5}
    return settings


def _node(anilist_id, mal_id, media_type, relation):
    return {
        "relationType": relation,
        "node": {"id": anilist_id, "idMal": mal_id, "type": media_type},
    }


class FakeRelations:
    """Répond aux requêtes idMal_in (animes) et id_in (mangas) avec les relations connues."""

    def __init__(self, anime=None, manga=None):
        self.anime = anime or {}  # idMal → (id AniList, [arêtes])
        self.manga = manga or {}  # id AniList → [arêtes]
        self.calls = []

    def __call__(self, request):
        body = json.loads(request.content)
        ids = body["variables"]["ids"]
        if "idMal_in" in body["query"]:
            self.calls.append(("ANIME", ids))
            media = [{"id": self.anime[m][0], "idMal": m, "relations": {"edges": self.anime[m][1]}}
                     for m in ids if m in self.anime]  # fmt: skip
        else:
            self.calls.append(("MANGA", ids))
            media = [{"id": i, "idMal": None, "relations": {"edges": self.manga[i]}}
                     for i in ids if i in self.manga]  # fmt: skip
        return httpx.Response(200, json={"data": {"Page": {"media": media}}})


def _media(pg, kind, title, year, mal_id=None, anilist_id=None):
    return pg.execute(
        "INSERT INTO catalog.media (kind, mal_id, anilist_id, title, start_year, data_source)"
        " VALUES (%s, %s, %s, %s, %s, 'test') RETURNING id",
        (kind, mal_id, anilist_id, title, year),
    ).fetchone()[0]


def _fetch(settings, fake, pg):
    return jobs.anilist_relations(settings, DAY, transport=httpx.MockTransport(fake), conn=pg)


@pytest.fixture
def franchise(pg):
    """Monogatari en miniature : deux saisons d'anime, le roman source, et un anime inconnu."""
    ids = {
        "s1": _media(pg, "anime", "Bakemonogatari", 2009, mal_id=5081),
        "s2": _media(pg, "anime", "Nisemonogatari", 2012, mal_id=11597),
        "novel": _media(pg, "manga", "Bakemonogatari (roman)", 2006, anilist_id=50),
        "lost": _media(pg, "anime", "Inconnu d'AniList", 2015, mal_id=99999),
    }
    fake = FakeRelations(
        anime={
            5081: (5081 + 1000, [_node(11597 + 1000, 11597, "ANIME", "SEQUEL"),
                                 _node(50, 777, "MANGA", "SOURCE"),
                                 _node(42, 42, "ANIME", "CHARACTER")]),
            11597: (11597 + 1000, [_node(5081 + 1000, 5081, "ANIME", "PREQUEL")]),
        },
        manga={50: [_node(5081 + 1000, 5081, "ANIME", "ADAPTATION")]},
    )  # fmt: skip
    return ids, fake


def test_relations_are_stored_and_animes_gain_their_anilist_id(rel_settings, pg, franchise):
    ids, fake = franchise
    report = _fetch(rel_settings, fake, pg)
    assert report["requested"] == {"anime": 3, "manga": 1}
    assert report["found"] == 3 and report["relations"] == 5
    # Lots de relations_batch_size, animes puis mangas (jamais en parallèle : limite de débit).
    assert [t for t, _ in fake.calls] == ["ANIME", "ANIME", "MANGA"]
    rows = pg.execute(
        "SELECT media_id, related_anilist_id, related_type, relation_type"
        " FROM catalog.media_relation ORDER BY 1, 2"
    ).fetchall()
    assert (ids["s1"], 50, "MANGA", "SOURCE") in rows and len(rows) == 5
    anilist = dict(pg.execute("SELECT mal_id, anilist_id FROM catalog.media WHERE kind = 'anime'"))
    assert anilist == {5081: 6081, 11597: 12597, 99999: None}
    # L'anime inconnu est noté « cherché, pas trouvé » : il n'est pas redemandé à chaque lundi.
    fetched = dict(pg.execute("SELECT media_id, found FROM catalog.relation_fetch"))
    assert fetched == {ids["s1"]: True, ids["s2"]: True, ids["novel"]: True, ids["lost"]: False}


def test_rerun_asks_nothing_until_the_refresh_delay(rel_settings, pg, franchise):
    ids, fake = franchise
    _fetch(rel_settings, fake, pg)
    again = _fetch(rel_settings, fake, pg)
    assert again["requested"] == {"anime": 0, "manga": 0}

    # Passé le délai, l'œuvre est redemandée et ses relations sont remplacées (pas cumulées).
    pg.execute("UPDATE catalog.relation_fetch SET fetched_at = now() - interval '29 days'"
               " WHERE media_id = %s", (ids["s2"],))  # fmt: skip
    fake.anime[11597] = (12597, [])
    later = _fetch(rel_settings, fake, pg)
    assert later["requested"] == {"anime": 1, "manga": 0}
    assert pg.execute("SELECT count(*) FROM catalog.media_relation WHERE media_id = %s",
                      (ids["s2"],)).fetchone()[0] == 0  # fmt: skip


def test_a_run_stops_at_its_batch_budget_and_the_next_one_continues(rel_settings, pg, franchise):
    """Budget par passage (job Cloud Run limité à 30 min) : au-delà de relations_max_batches,
    rien n'est demandé ; le reste attend le passage suivant, et le calcul des sagas tourne quand
    même sur ce qui est déjà en base."""
    ids, fake = franchise
    rel_settings["ingestion"]["anilist"]["relations_max_batches"] = 1
    first = _fetch(rel_settings, fake, pg)
    assert first["requested"] == {"anime": 2, "manga": 0} and first["deferred"] == 2
    second = _fetch(rel_settings, fake, pg)
    assert second["requested"] == {"anime": 1, "manga": 0} and second["deferred"] == 1
    third = _fetch(rel_settings, fake, pg)
    assert third["requested"] == {"anime": 0, "manga": 1} and third["deferred"] == 0


def test_a_failure_keeps_the_batches_already_stored(rel_settings, pg, franchise):
    """Panne au 2e lot : le 1er reste en base, et le passage suivant ne redemande que le reste
    (c'est ce qui permet au job de reprendre après une tentative interrompue)."""
    ids, fake = franchise
    calls = []

    def failing(request):
        calls.append(request)
        return httpx.Response(500) if len(calls) == 2 else fake(request)

    with pytest.raises(HttpError):
        jobs.anilist_relations(rel_settings, DAY, transport=httpx.MockTransport(failing), conn=pg)
    assert pg.execute("SELECT count(*) FROM catalog.relation_fetch").fetchone()[0] == 2
    retry = _fetch(rel_settings, fake, pg)
    assert retry["requested"] == {"anime": 1, "manga": 1}


def test_an_unknown_relation_type_in_the_settings_is_refused(rel_settings, pg):
    """Une faute de frappe (« SIDE STORY ») réduirait toutes les sagas sans rien dire."""
    rel_settings["sagas"]["relations"] = ["SEQUEL", "SIDE STORY"]
    with pytest.raises(ValueError, match="SIDE STORY"):
        jobs.sagas_build(rel_settings, DAY, conn=pg)


def test_sagas_are_built_with_series_order_and_a_control_report(rel_settings, pg, franchise):
    ids, fake = franchise
    _fetch(rel_settings, fake, pg)
    report = jobs.sagas_build(rel_settings, DAY, conn=pg)

    groups = {r[0]: r[1:] for r in pg.execute(
        "SELECT media_id, saga_id, series_id, series_order FROM catalog.media_saga")}  # fmt: skip
    # Le roman (2006) est sorti en premier : il nomme la saga. Le caméo (CHARACTER) n'y entre pas.
    assert groups == {
        ids["s1"]: (ids["novel"], ids["s1"], 1),
        ids["s2"]: (ids["novel"], ids["s1"], 2),
        ids["novel"]: (ids["novel"], ids["novel"], 1),
    }
    assert (report["sagas"], report["works_in_sagas"], report["series"]) == (1, 3, 1)
    assert report["size_distribution"] == {"2": 0, "3-5": 1, "6-10": 0, "11-25": 0, "26-50": 0,
                                           "51+": 0}  # fmt: skip
    assert report["largest"] == [
        {"name": "Bakemonogatari (roman)", "size": 3, "by_kind": {"anime": 2, "manga": 1}}
    ]
    assert report["inspect"] == {"Monogatari": [{"name": "Bakemonogatari (roman)", "size": 3}]}
    # Couverture des relations, relue en base : survit à une relance du jour (rapport écrasé).
    assert report["coverage"] == {"works_queried": 4, "works_found": 3, "relations_stored": 5}
    saved = rel_settings["paths"]["reports"] + "/ingestion/sagas_2026-12-07.json"
    assert json.loads(open(saved, encoding="utf-8").read())["sagas"] == 1


def test_rebuilding_replaces_previous_groups(rel_settings, pg, franchise):
    """Une relation retirée chez AniList défait le groupe au calcul suivant (rien de périmé)."""
    ids, fake = franchise
    _fetch(rel_settings, fake, pg)
    jobs.sagas_build(rel_settings, DAY, conn=pg)
    pg.execute("DELETE FROM catalog.media_relation")
    report = jobs.sagas_build(rel_settings, DAY, conn=pg)
    assert report["sagas"] == 0
    assert pg.execute("SELECT count(*) FROM catalog.media_saga").fetchone()[0] == 0
