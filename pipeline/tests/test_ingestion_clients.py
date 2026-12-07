"""Conversion des réponses AniList en enregistrements (sans réseau).

Client MyAnimeList : test_ingestion_mal.py."""

import httpx
import pytest

from tsuzuku_pipeline.ingestion import anilist_client
from tsuzuku_pipeline.ingestion.http import HttpError, PoliteClient
from tsuzuku_pipeline.ingestion.records import clean_text


def _client(handler):
    return PoliteClient("https://api.test", timeout_s=1, min_interval_s=0, max_retries=0,
                        transport=httpx.MockTransport(handler), sleep=lambda s: None)  # fmt: skip


ANILIST_ITEM = {
    "id": 30013, "idMal": 13, "countryOfOrigin": "JP", "format": "MANGA", "status": "RELEASING",
    "chapters": None, "isAdult": False, "title": {"romaji": "One Piece", "english": "One Piece"},
    "startDate": {"year": 1997}, "genres": ["Action", "Adventure"],
    "tags": [{"name": "Pirates", "rank": 95, "isAdult": False},
             {"name": "Ensemble Cast", "rank": 40, "isAdult": False},
             {"name": "Nudity", "rank": 70, "isAdult": True}],
    "description": "Gol D. Roger<br><br><i>Le trésor</i>", "coverImage": {"large": "c.jpg"},
    "source": "ORIGINAL",
    "staff": {"edges": [{"role": "Story & Art", "node": {"name": {"full": "Eiichiro Oda"}}},
                        {"role": "Editing", "node": {"name": {"full": "Editeur"}}}]},
}  # fmt: skip


@pytest.mark.parametrize(("country", "kind"), [("JP", "manga"), ("KR", "manhwa"), ("CN", "manhua"),
                                               ("TW", "manhua")])  # fmt: skip
def test_anilist_kind_from_country(country, kind):
    assert (
        anilist_client.media_record({**ANILIST_ITEM, "countryOfOrigin": country}, 1, 60).kind
        == kind
    )


def test_anilist_record_fields():
    r = anilist_client.media_record(ANILIST_ITEM, rank=3, tag_min_rank=60)
    assert (r.anilist_id, r.mal_id, r.title, r.popularity) == (30013, 13, "One Piece", 3)
    assert r.creators == ("Eiichiro Oda",)  # l'éditeur n'est pas un créateur
    assert r.tags == (("Pirates", 95),)  # sous le rang minimal et tags adultes exclus
    assert r.synopsis == "Gol D. Roger\n\nLe trésor"


@pytest.mark.parametrize("change", [{"isAdult": True}, {"genres": ["Hentai"]},
                                    {"countryOfOrigin": "FR"}])  # fmt: skip
def test_anilist_adult_or_uncovered_country_is_skipped(change):
    assert anilist_client.media_record({**ANILIST_ITEM, **change}, 1, 60) is None


def test_anilist_graphql_errors_are_failures():
    client = _client(lambda r: httpx.Response(200, json={"errors": [{"message": "Too Many"}]}))
    with pytest.raises(HttpError, match="Too Many"):
        anilist_client.fetch_page(client, 1, 50)


def test_clean_text_handles_empty():
    assert clean_text("") is None and clean_text(None) is None


def test_clean_text_drops_the_mal_rewrite_credit():
    # Absente du dataset 2020 : sinon seules les fiches réparées (ADR 020) l'afficheraient.
    assert clean_text("A story.\n\n[Written by MAL Rewrite]") == "A story."
    assert clean_text("A story. [Written by MAL Rewrite]  ") == "A story."
    assert clean_text("[Written by MAL Rewrite]") is None


CDN = "https://s4.anilist.co/file/anilistcdn/media/manga/cover"


# --- Titres et jaquettes (lot « qualité des jaquettes ») -----------------------------------------
@pytest.mark.parametrize(("titles", "title", "alt"), [
    ({"romaji": "Na Honjaman Level Up", "english": "Solo Leveling"}, "Solo Leveling",
     "Na Honjaman Level Up"),
    ({"romaji": "One Piece", "english": "One Piece"}, "One Piece", None),
    ({"romaji": "Oshi no Ko", "english": None}, "Oshi no Ko", None),
    # Ne diffèrent que par la ponctuation ou les espaces : l'original, mieux écrit, est gardé.
    ({"romaji": "Fullmetal Alchemist: Brotherhood", "english": "Fullmetal Alchemist:Brotherhood"},
     "Fullmetal Alchemist: Brotherhood", None),
])  # fmt: skip
def test_anilist_shows_the_english_title_first(titles, title, alt):
    # Le titre que tout le monde connaît (Solo Leveling) ; le romaji reste cherchable en titre_alt.
    r = anilist_client.media_record({**ANILIST_ITEM, "title": titles}, 1, 60)
    assert (r.title, r.title_alt) == (title, alt)


@pytest.mark.parametrize(("cover", "url", "color"), [
    # extraLarge (460 px de large, mesuré le 2026-11-22) plutôt que large (230 px).
    ({"extraLarge": f"{CDN}/large/b.jpg", "large": f"{CDN}/medium/b.jpg", "color": "#E4A15D"},
     f"{CDN}/large/b.jpg", "#e4a15d"),
    ({"large": f"{CDN}/medium/b.jpg", "color": None}, f"{CDN}/medium/b.jpg", None),
    # Image par défaut d'AniList : ce n'est pas une jaquette.
    ({"extraLarge": f"{CDN}/large/default.jpg", "color": "#fff"}, None, None),
    ({"extraLarge": f"{CDN}/large/c.jpg", "color": "rouge"}, f"{CDN}/large/c.jpg", None),
])  # fmt: skip
def test_anilist_best_cover_and_color(cover, url, color):
    r = anilist_client.media_record({**ANILIST_ITEM, "coverImage": cover}, 1, 60)
    assert (r.cover_url, r.cover_color) == (url, color)
    assert r.cover_source == ("anilist" if url else None)
