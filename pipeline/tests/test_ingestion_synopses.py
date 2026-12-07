"""Réparation des synopsis tronqués par l'API officielle MyAnimeList (ADR 020), en base."""

import datetime as dt
import json

import httpx
import pytest

from tsuzuku_pipeline.ingestion import jobs

pytestmark = pytest.mark.db

DAY = dt.date(2026, 12, 7)
FULL = "With the promise of granting any wish, the omnipotent Holy Grail triggered three wars."


@pytest.fixture
def syn_settings(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("MAL_CLIENT_ID", "id-de-test")
    settings["paths"] = {"raw": str(tmp_path / "raw"), "reports": str(tmp_path / "reports")}
    settings["ingestion"] = {
        "reports_subdir": "ingestion",
        "mal": {"base_url": "https://mal.test/v2", "min_interval_s": 0, "timeout_s": 1,
                "max_retries": 0, "max_failure_share": 0.5, "synopsis_max_per_run": 100,
                "synopsis_max_minutes": 10},
    }  # fmt: skip
    return settings


class FakeMal:
    """Synopsis par mal_id ; un entier = code HTTP renvoyé. Chaque appel avance l'horloge."""

    def __init__(self, synopses, seconds_per_call=1.0):
        self.synopses, self.calls = synopses, []
        self.now, self.seconds_per_call = 0.0, seconds_per_call

    def clock(self):
        return self.now

    def __call__(self, request):
        mal_id = int(request.url.path.rsplit("/", 1)[-1])
        self.calls.append(mal_id)
        self.now += self.seconds_per_call
        assert request.url.params["fields"] == "synopsis"
        answer = self.synopses.get(mal_id, 404)
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": "x"})
        return httpx.Response(200, json={"id": mal_id, "synopsis": answer})


def _anime(pg, mal_id, synopsis, popularity):
    return pg.execute(
        "INSERT INTO catalog.media (kind, mal_id, title, synopsis, popularity, data_source)"
        " VALUES ('anime', %s, %s, %s, %s, 'test') RETURNING id",
        (mal_id, f"Anime {mal_id}", synopsis, popularity),
    ).fetchone()[0]


@pytest.fixture
def catalog_rows(pg):
    return {
        "cut": _anime(pg, 10087, "h the promise of granting any wish, the omnipotent", 3),
        "intact": _anime(pg, 1, "Enter a world in the distant future.", 1),
        "rewritten": _anime(pg, 2, "ere is an old text.", 2),
        "gone": _anime(pg, 3, "ost on MyAnimeList.", 4),
        "empty": _anime(pg, 4, "othing comes back.", 5),
    }


def _run(settings, fake, pg):
    return jobs.mal_synopses(
        settings,
        DAY,
        transport=httpx.MockTransport(fake),
        sleep=lambda s: None,
        conn=pg,
        clock=fake.clock,
    )


def test_truncated_synopses_are_restored_from_myanimelist(syn_settings, pg, catalog_rows):
    fake = FakeMal({10087: FULL, 2: "A rewritten synopsis.", 1: "never asked", 4: ""})
    report = _run(syn_settings, fake, pg)
    # Les plus populaires d'abord ; un synopsis intact n'est jamais demandé.
    assert fake.calls == [2, 10087, 3, 4]
    assert report == {"dag": "mal_daily_ingest", "task": "synopses", "run_date": "2026-12-07",
                      "requested": 4, "restored": 1, "replaced": 1, "unusable": 1, "missing": 1,
                      "deferred": 0}  # fmt: skip
    synopsis = dict(pg.execute("SELECT mal_id, synopsis FROM catalog.media"))
    assert synopsis[10087] == FULL
    assert synopsis[2] == "A rewritten synopsis."  # réécrit chez MAL : la version actuelle
    assert synopsis[3] == "ost on MyAnimeList." and synopsis[4] == "othing comes back."
    # Chaque anime demandé est noté : rien n'est redemandé au passage suivant.
    assert _run(syn_settings, fake, pg)["requested"] == 0
    saved = syn_settings["paths"]["reports"] + "/ingestion/synopses_2026-12-07.json"
    assert json.loads(open(saved, encoding="utf-8").read())["requested"] == 0


def test_a_run_stops_at_its_budget(syn_settings, pg, catalog_rows):
    syn_settings["ingestion"]["mal"]["synopsis_max_per_run"] = 2
    fake = FakeMal({10087: FULL})
    first = _run(syn_settings, fake, pg)
    assert (first["requested"], first["deferred"]) == (2, 2)
    assert _run(syn_settings, fake, pg)["requested"] == 2


def test_a_run_stops_at_its_time_budget(syn_settings, pg, catalog_rows):
    # Le job Cloud Run est tué à 30 min : la tâche s'arrête d'elle-même avant.
    syn_settings["ingestion"]["mal"]["synopsis_max_minutes"] = 1
    fake = FakeMal({10087: FULL}, seconds_per_call=40)
    report = _run(syn_settings, fake, pg)
    assert fake.calls == [2, 10087]
    assert (report["requested"], report["deferred"], report["stopped"]) == (2, 2, "time")


def test_a_transient_error_is_retried_next_run_and_a_client_error_is_not(
    syn_settings, pg, catalog_rows
):
    fake = FakeMal({10087: FULL, 2: 503, 3: 403, 4: "Fine."})
    report = _run(syn_settings, fake, pg)
    # 503 : passager, non noté ; 403 : définitif, noté comme absent (pas redemandé chaque jour).
    assert (report["failures"], report["missing"], report["deferred"]) == (1, 1, 1)
    fake.synopses[2] = "A rewritten synopsis."
    fake.calls.clear()
    assert _run(syn_settings, fake, pg)["replaced"] == 1
    assert fake.calls == [2]


def test_repeated_failures_stop_the_run_without_failing_the_job(
    syn_settings, pg, catalog_rows, monkeypatch
):
    """Tâche de rattrapage : une panne de MAL ne doit pas faire échouer (et relancer) tout le job
    quotidien, dont les statistiques sont déjà chargées. Les lots finis restent enregistrés."""
    monkeypatch.setattr(jobs, "SYNOPSIS_MIN_FAILURES", 1)
    syn_settings["ingestion"]["mal"]["max_failure_share"] = 0
    fake = FakeMal({2: "A rewritten synopsis.", 10087: 503, 3: 503, 4: 503})
    report = _run(syn_settings, fake, pg)
    assert fake.calls == [2, 10087, 3]
    assert (report["replaced"], report["failures"], report["stopped"]) == (1, 2, "failures")
    assert report["deferred"] == 3
    assert pg.execute("SELECT count(*) FROM catalog.synopsis_fetch").fetchone()[0] == 1
