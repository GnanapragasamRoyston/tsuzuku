"""Client de l'API officielle MyAnimeList v2 : conversion des réponses (sans réseau).

Les réponses simulées reprennent la forme des vraies réponses observées le 2026-12-04 (ADR 017) :
comptes par statut en texte, durée en secondes, codes en minuscules (« tv », « pg_13 »).
"""

import datetime as dt

import httpx
import pytest

from tsuzuku_pipeline.ingestion import mal_client
from tsuzuku_pipeline.ingestion.http import HttpError, PoliteClient

MAL_ITEM = {
    "id": 52991, "title": "Sousou no Frieren",
    "alternative_titles": {"en": "Frieren: Beyond Journey's End", "ja": "葬送のフリーレン"},
    "main_picture": {"medium": "m.jpg", "large": "l.jpg"},
    "synopsis": "Elfe &amp; mage.<br>Fin.", "mean": 9.3, "popularity": 120,
    "num_list_users": 1200000, "media_type": "tv", "status": "finished_airing",
    "num_episodes": 28, "start_season": {"year": 2023, "season": "fall"},
    "source": "manga", "average_episode_duration": 1440, "rating": "pg_13",
    "studios": [{"id": 11, "name": "Madhouse"}],
    "genres": [{"id": 2, "name": "Adventure"}, {"id": 10, "name": "Fantasy"},
               {"id": 27, "name": "Shounen"}],
}  # fmt: skip


def _client(handler):
    return PoliteClient("https://mal.test/v2", timeout_s=1, min_interval_s=0, max_retries=0,
                        transport=httpx.MockTransport(handler), sleep=lambda s: None,
                        headers={"X-MAL-CLIENT-ID": "id-de-test"})  # fmt: skip


def test_media_record_uses_the_same_labels_as_the_2020_dataset():
    """Mêmes libellés que le dataset 2020 et que l'ancien client Jikan : « TV », « PG-13 - Teens
    13 or older », « Finished Airing ». Sinon le catalogue mélangerait deux vocabulaires."""
    r = mal_client.media_record(MAL_ITEM)
    assert (r.kind, r.mal_id, r.format, r.episodes, r.start_year) == (
        "anime",
        52991,
        "TV",
        28,
        2023,
    )
    assert r.airing_status == "Finished Airing"
    assert r.age_rating == "PG-13 - Teens 13 or older"
    assert r.source == "Manga"
    assert r.duration_min == 24  # 1 440 s
    assert r.creators == ("Madhouse",) and r.popularity == 120
    assert r.genres == ("Adventure", "Fantasy", "Shounen")
    assert r.cover_url == "l.jpg" and r.cover_source == "jikan"  # valeur historique : MAL
    assert r.synopsis == "Elfe & mage.\nFin."


def test_media_record_shows_the_english_title_first():
    r = mal_client.media_record(MAL_ITEM)
    assert (r.title, r.title_alt) == ("Frieren: Beyond Journey's End", "Sousou no Frieren")


@pytest.mark.parametrize(("field", "value", "attr", "expected"), [
    ("num_episodes", 0, "episodes", None),  # 0 = inconnu chez MAL (série en cours)
    ("average_episode_duration", 0, "duration_min", None),
    ("media_type", "unknown", "format", None),
    ("media_type", "tv_special", "format", "TV Special"),
    ("source", "light_novel", "source", "Light novel"),
    ("source", "4_koma_manga", "source", "4-koma manga"),
    ("rating", "rx", "age_rating", "Rx - Hentai"),
    ("status", "not_yet_aired", "airing_status", "Not yet aired"),
])  # fmt: skip
def test_media_record_edge_values(field, value, attr, expected):
    assert getattr(mal_client.media_record({**MAL_ITEM, field: value}), attr) == expected


def test_start_year_falls_back_to_start_date():
    item = {**MAL_ITEM, "start_season": None, "start_date": "2019-04-06"}
    assert mal_client.media_record(item).start_year == 2019


@pytest.mark.parametrize("item", [{"rating": "rx"}, {"genres": [{"name": "Hentai"}]}])
def test_adult_rule(item):
    assert mal_client.is_adult(item)  # même règle que le pipeline (ADR 002)


@pytest.mark.parametrize(("day", "season"), [
    (dt.date(2026, 1, 5), (2026, "winter")), (dt.date(2026, 4, 1), (2026, "spring")),
    (dt.date(2026, 9, 30), (2026, "summer")), (dt.date(2026, 12, 4), (2026, "fall")),
])  # fmt: skip
def test_current_season(day, season):
    assert mal_client.season_of(day) == season


def test_season_paginates_dedups_filters_adult_and_sends_the_client_id():
    pages = {
        "0": {"data": [{"node": {"id": 1, "rating": "pg_13"}}, {"node": {"id": 2, "rating": "rx"}}],
              "paging": {"next": "https://mal.test/v2/anime/season/2026/fall?offset=2&limit=2"}},
        "2": {"data": [{"node": {"id": 1, "rating": "pg_13"}}, {"node": {"id": 3}}], "paging": {}},
    }  # fmt: skip

    def handler(request):
        assert request.url.path == "/v2/anime/season/2026/fall"
        assert request.headers["X-MAL-CLIENT-ID"] == "id-de-test"
        assert request.url.params["nsfw"] == "false" and "fields" in request.url.params
        return httpx.Response(200, json=pages[request.url.params.get("offset", "0")])

    items = mal_client.season(_client(handler), dt.date(2026, 12, 4), page_size=2, max_pages=5)
    assert sorted(i["id"] for i in items) == [1, 3]


def test_season_stops_at_max_pages():
    calls = []

    def handler(request):
        calls.append(request.url.params.get("offset", "0"))
        return httpx.Response(200, json={"data": [{"node": {"id": len(calls)}}],
                                         "paging": {"next": "suite"}})  # fmt: skip

    mal_client.season(_client(handler), dt.date(2026, 12, 4), page_size=1, max_pages=2)
    assert calls == ["0", "1"]


def test_statistics_parses_counts_sent_as_text():
    def handler(request):
        assert request.url.path == "/v2/anime/52991"
        assert "statistics" in request.url.params["fields"]
        return httpx.Response(200, json={"id": 52991, "mean": 9.31, "num_list_users": 1200500,
                                         "statistics": {"num_list_users": 1200500, "status": {
                                             "watching": "192980", "completed": "1220642",
                                             "on_hold": "118549", "dropped": "50803",
                                             "plan_to_watch": "517533"}}})  # fmt: skip

    s = mal_client.statistics(_client(handler), {**MAL_ITEM, "_in_season": False})
    assert (s.mal_id, s.score, s.members) == (52991, 9.31, 1200500)
    assert (s.watching, s.completed, s.on_hold, s.dropped, s.plan_to_watch) == (
        192980, 1220642, 118549, 50803, 517533)  # fmt: skip
    assert s.in_season is False


def test_summary_stats_without_the_detail_by_status():
    s = mal_client.summary_stats(MAL_ITEM)
    assert (s.score, s.members, s.dropped) == (9.3, 1200000, None)


def test_statistics_follow_a_redirect():
    """MyAnimeList répond 307 pour certaines fiches (5 sur 213 le 2026-12-04, 1re exécution
    réelle) : la redirection est suivie au lieu de compter un échec."""

    def handler(request):
        if request.url.path == "/v2/anime/62039":
            return httpx.Response(307, headers={"Location": "https://mal.test/v2/anime/62040"})
        assert request.headers["X-MAL-CLIENT-ID"] == "id-de-test"  # en-tête gardé
        return httpx.Response(200, json={"id": 62040, "mean": 7.0, "num_list_users": 5,
                                         "statistics": {"status": {"dropped": "1"}}})  # fmt: skip

    client = PoliteClient(
        "https://mal.test/v2", timeout_s=1, min_interval_s=0, max_retries=0,
        transport=httpx.MockTransport(handler), sleep=lambda s: None,
        headers={"X-MAL-CLIENT-ID": "id-de-test"}, follow_redirects=True,
    )  # fmt: skip
    s = mal_client.statistics(client, {"id": 62039})
    assert (s.mal_id, s.members, s.dropped) == (62039, 5, 1)  # rangé sous l'identifiant demandé


def _redirecting_client(handler):
    return PoliteClient(
        "https://mal.test/v2", timeout_s=1, min_interval_s=0, max_retries=0,
        transport=httpx.MockTransport(handler), sleep=lambda s: None,
        headers={"X-MAL-CLIENT-ID": "id-de-test"}, follow_redirects=True,
    )  # fmt: skip


def test_redirect_keeps_the_query_and_counts_each_hop():
    """Revue : chaque saut passe par la limite de débit et compte comme un appel ; les champs
    demandés suivent si l'adresse de redirection ne porte pas de paramètres."""
    seen = []

    def handler(request):
        seen.append((request.url.path, request.url.params.get("fields")))
        if request.url.path == "/v2/anime/1":
            return httpx.Response(307, headers={"Location": "/v2/anime/2"})
        return httpx.Response(200, json={"id": 2})

    client = _redirecting_client(handler)
    client.get_json("/anime/1", params={"fields": "statistics"})
    assert seen == [("/v2/anime/1", "statistics"), ("/v2/anime/2", "statistics")]
    assert client.calls == 2


def test_redirect_to_another_host_is_refused_without_sending_the_client_id():
    """Revue : httpx ne retire que l'en-tête Authorization lors d'une redirection vers un autre
    hôte ; l'identifiant d'application partirait chez un tiers. On refuse la redirection."""
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        return httpx.Response(307, headers={"Location": "https://ailleurs.example/x"})

    with pytest.raises(HttpError, match="autre hôte"):
        _redirecting_client(handler).get_json("/anime/1")
    assert hosts == ["mal.test"]


def test_anime_details_by_id():
    def handler(request):
        assert request.url.path == "/v2/anime/777"
        return httpx.Response(200, json={"id": 777, "title": "Suivi"})

    assert mal_client.anime(_client(handler), 777)["title"] == "Suivi"
