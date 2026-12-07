"""POST /me/assistant (phase 14, ADR 018) : questions sur le projet (RAG) et explication des
recos. Le LLM est simulé (aucun appel à Groq) ; la doc indexée est la vraie doc du dépôt."""

import json

import httpx
import pytest

from tests.conftest import register

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("clean_users")]


class FakeLlm:
    """Transport simulé de l'API de Groq : garde les prompts reçus."""

    def __init__(self, status=200, text="Réponse simulée [1]."):
        self.status, self.text, self.prompts = status, text, []

    def __call__(self, request):
        body = json.loads(request.content)
        self.prompts.append({m["role"]: m["content"] for m in body["messages"]})
        if self.status != 200:
            return httpx.Response(self.status)
        return httpx.Response(200, json={"choices": [{"message": {"content": self.text}}]})


@pytest.fixture
def llm():
    return FakeLlm()


@pytest.fixture
def assistant_client(make_client, catalog, llm):
    client = make_client(
        onboarding_min_choices=5, llm_transport=httpx.MockTransport(llm), groq_api_key="gsk_test"
    )
    assert register(client).status_code == 201
    return client


def _ask(client, question):
    return client.post("/me/assistant", json={"type": "ask", "question": question})


# --- Questions sur le projet (RAG) ---------------------------------------------------------------
def test_question_is_answered_from_the_documentation_with_sources(assistant_client, llm):
    r = _ask(assistant_client, "Pourquoi Power BI est-il en mode Import ?")
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Réponse simulée [1]." and body["model"]
    assert body["sources"][0]["path"] == "docs/decisions/016-power-bi.md"
    prompt = llm.prompts[0]
    assert "[1]" in prompt["user"] and "Pourquoi Power BI" in prompt["user"]
    assert "uniquement" in prompt["system"]  # bornée aux passages fournis


def test_question_without_matching_passage_does_not_call_the_model(assistant_client, llm):
    body = _ask(assistant_client, "recette de la pizza margherita").json()
    assert body["sources"] == [] and "ne trouve pas" in body["answer"]
    assert llm.prompts == []  # quota gratuit préservé


def test_too_long_question_is_rejected(assistant_client):
    assert _ask(assistant_client, "x" * 501).status_code == 422


def test_assistant_requires_a_session(make_client):
    assert _ask(make_client(), "Pourquoi Power BI ?").status_code == 401


def test_without_key_the_assistant_is_disabled(make_client, catalog):
    client = make_client()
    register(client)
    r = _ask(client, "Pourquoi Power BI ?")
    assert r.status_code == 503 and "désactivé" in r.json()["detail"]


def test_when_every_free_model_fails_the_answer_is_a_clear_503(make_client, catalog):
    client = make_client(
        llm_transport=httpx.MockTransport(FakeLlm(status=429)), groq_api_key="gsk_test"
    )
    register(client)
    r = _ask(client, "Pourquoi Power BI est-il en mode Import ?")
    assert r.status_code == 503 and "indisponible" in r.json()["detail"]


def test_daily_limit_per_account(make_client, catalog, llm):
    from app.core.config import REPO_ROOT, load_rules

    rules = load_rules(REPO_ROOT / "config" / "settings.yaml")
    rules = rules.model_copy(
        update={"assistant": rules.assistant.model_copy(update={"per_user_per_day": 2})}
    )
    client = make_client(
        rules=rules, llm_transport=httpx.MockTransport(llm), groq_api_key="gsk_test"
    )
    register(client)
    statuses = [_ask(client, "Pourquoi Power BI en mode Import ?").status_code for _ in range(3)]
    assert statuses == [200, 200, 429]


def test_a_failed_answer_does_not_use_up_the_daily_limit(make_client, catalog):
    """Revue : pendant une panne de Groq, chaque essai en 503 consommait le plafond du jour."""
    from app.core.config import REPO_ROOT, load_rules

    rules = load_rules(REPO_ROOT / "config" / "settings.yaml")
    rules = rules.model_copy(
        update={"assistant": rules.assistant.model_copy(update={"per_user_per_day": 1})}
    )
    down = FakeLlm(status=429)
    client = make_client(rules=rules, llm_transport=httpx.MockTransport(down), groq_api_key="k")
    register(client)
    assert _ask(client, "Pourquoi Power BI en mode Import ?").status_code == 503
    down.status = 200  # Groq revient : la question du jour est encore disponible
    assert _ask(client, "Pourquoi Power BI en mode Import ?").status_code == 200


# --- Explication d'une reco ----------------------------------------------------------------------
def _onboard(client, catalog, mals):
    client.post("/me/onboarding", json={"media_ids": [catalog["anime"][m] for m in mals]})


def test_a_reco_is_explained_from_facts_computed_by_tsuzuku(assistant_client, catalog, llm):
    _onboard(assistant_client, catalog, [5, 6, 7, 1, 2])
    reco = assistant_client.get("/me/recommendations", params={"k": 3}).json()["items"][0]
    r = assistant_client.post(
        "/me/assistant", json={"type": "explain", "media_id": reco["media"]["id"]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Réponse simulée [1]."
    facts = body["facts"]
    assert facts["title"] == reco["media"]["title"] and facts["because"] == reco["because"]
    assert "shared_genres" in facts and "drop_risk" in facts
    # Le modèle reçoit les faits, et la consigne de ne rien inventer.
    assert reco["because"] in llm.prompts[0]["user"]
    assert "invente" in llm.prompts[0]["system"]


def test_explaining_a_media_outside_the_recos_is_404(assistant_client, catalog):
    _onboard(assistant_client, catalog, [5, 6, 7, 1, 2])
    r = assistant_client.post(
        "/me/assistant", json={"type": "explain", "media_id": catalog["anime"][5]}
    )
    assert r.status_code == 404


def test_a_first_season_shown_instead_of_a_sequel_can_be_explained(
    assistant_client, catalog, llm, recos_saga
):
    """Chantier sagas (ADR 019) : la carte « Anime 8 » peut remplacer sa suite. L'explication
    refait le même calcul que « Pour toi » : la carte affichée est expliquable (pas de 404)."""
    _onboard(assistant_client, catalog, [1, 2, 3, 5, 6])
    items = assistant_client.get("/me/recommendations", params={"k": 3}).json()["items"]
    card = next(i for i in items if i["media"]["title"] == "Anime 8")
    r = assistant_client.post(
        "/me/assistant", json={"type": "explain", "media_id": card["media"]["id"]}
    )
    assert r.status_code == 200
    assert r.json()["facts"]["series_next"] == card["series_next"]


def test_the_prompt_says_the_card_replaces_a_sequel():
    """La ligne du prompt, sans dépendre du classement ALS (revue)."""
    from app.services.assistant_service import explain_prompt

    facts = {"title": "Anime 8", "kind": "anime", "start_year": 2010, "genres": [],
             "strategy": "als", "because": None, "series_next": "Anime 7",
             "shared_genres": [], "drop_risk": None}  # fmt: skip
    assert "la suite Anime 7" in explain_prompt(facts)
    assert "suite" not in explain_prompt({**facts, "series_next": None})
